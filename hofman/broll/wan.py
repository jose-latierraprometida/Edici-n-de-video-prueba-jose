"""B-roll generado en el Mac con Wan 2.2 TI2V-5B (texto o imagen → video), Apache-2.0.

Corre en su propio entorno (~/.cache/hofman/wan-venv) para no cargar el de Hofman:

    ~/.cache/hofman/wan-venv/bin/python -m hofman.broll.wan "niebla entre montañas al amanecer" -o clip.mp4

Memoria (18 GB): el codificador de texto (UMT5, ~11 GB) se usa y se libera antes de cargar el
transformador (5B en bf16, ~10 GB); el VAE decodifica por mosaicos.
"""
import argparse
import gc
import json
import time
from pathlib import Path

MODELO = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
LIVIANO = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"  # 1.3B: cabe holgado en 18 GB
# El codificador de texto (UMT5-XXL) es el mismo en los dos: se usa siempre el del 2.2, que viene en bf16
# (11 GB) en vez del de 2.1 (23 GB en fp32). Así del 2.1 solo se baja el transformador y el VAE.
TEXTO = MODELO
NEGATIVO = ("texto, marca de agua, subtítulos, logos, borroso, deformado, manos deformes, "
            "colores saturados, sobreexpuesto, estático, baja calidad, artefactos")


def generar(prompt: str, salida: Path, ancho: int = 480, alto: int = 832, cuadros: int = 49,
            pasos: int = 30, guia: float = 5.0, semilla: int = 7, fps: int = 24, modelo: str = MODELO) -> dict:
    import torch
    from diffusers import AutoencoderKLWan, WanPipeline
    from diffusers.utils import export_to_video
    from transformers import UMT5EncoderModel, AutoTokenizer

    disp = "mps" if torch.backends.mps.is_available() else "cpu"
    tiempos, t0 = {}, time.perf_counter()

    # 1) texto → embeddings, y se libera el codificador
    tok = AutoTokenizer.from_pretrained(TEXTO, subfolder="tokenizer")
    enc = UMT5EncoderModel.from_pretrained(TEXTO, subfolder="text_encoder", torch_dtype=torch.bfloat16).to(disp)

    def codificar(texto):
        x = tok([texto], padding="max_length", max_length=512, truncation=True, return_tensors="pt")
        with torch.no_grad():
            e = enc(x.input_ids.to(disp), x.attention_mask.to(disp)).last_hidden_state
        n = int(x.attention_mask.sum())
        e[:, n:] = 0  # igual que el pipeline: lo que sobra va en cero
        return e
    pos, neg = codificar(prompt), codificar(NEGATIVO)
    # OJO: la función codificar también guarda el codificador; hay que borrar los dos o los 11 GB
    # se quedan ocupados toda la generación (eso hacía que el Mac usara memoria de intercambio)
    del enc, codificar
    gc.collect()
    torch.mps.empty_cache() if disp == "mps" else None
    tiempos["texto"] = time.perf_counter() - t0

    # 2) difusión
    t1 = time.perf_counter()
    vae = AutoencoderKLWan.from_pretrained(modelo, subfolder="vae", torch_dtype=torch.float32, local_files_only=True)
    # solo lo que hay en el disco: sin esto diffusers baja también el codificador de texto del modelo (23 GB)
    pipe = WanPipeline.from_pretrained(modelo, vae=vae, text_encoder=None, tokenizer=None,
                                       torch_dtype=torch.bfloat16, local_files_only=True).to(disp)
    pipe.vae.enable_tiling() if hasattr(pipe.vae, "enable_tiling") else None
    gen = torch.Generator("cpu").manual_seed(semilla)
    latentes = pipe(prompt_embeds=pos, negative_prompt_embeds=neg, height=alto, width=ancho,
                    num_frames=cuadros, num_inference_steps=pasos, guidance_scale=guia, generator=gen,
                    output_type="latent").frames
    tiempos["difusion"] = time.perf_counter() - t1
    # 3) el transformador se libera ANTES de decodificar: con los dos en memoria no cabe en 18 GB
    #    (la primera prueba del 5B murió aquí tras 49 min)
    t2 = time.perf_counter()
    salida.parent.mkdir(parents=True, exist_ok=True)
    torch.save(latentes.cpu(), salida.with_suffix(".latentes.pt"))  # si decodificar falla, no se pierde la difusión
    del pipe, latentes, vae
    torch.mps.empty_cache() if disp == "mps" else None
    gc.collect()
    import subprocess
    import sys
    subprocess.run([sys.executable, "-m", "hofman.broll.wan", "--decodificar", str(salida.with_suffix(".latentes.pt")),
                    "-o", str(salida), "--fps", str(fps)] + (["--liviano"] if modelo == LIVIANO else []), check=True)
    tiempos["decodificar"] = time.perf_counter() - t2
    tiempos["total"] = time.perf_counter() - t0
    info = {"modelo": modelo, "prompt": prompt, "ancho": ancho, "alto": alto, "cuadros": cuadros, "pasos": pasos,
            "fps": fps, "dispositivo": disp, "tiempos_s": {k: round(v, 1) for k, v in tiempos.items()}}
    salida.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def decodificar(latentes: Path, salida: Path, modelo: str = MODELO, fps: int = 24) -> Path:
    """Latentes guardados → video, en un proceso que solo carga el VAE.
    Va en la CPU: en la GPU del Mac (MPS) el VAE de Wan pide más de 20 GB y falla incluso solo."""
    import torch
    from diffusers import AutoencoderKLWan
    from diffusers.utils import export_to_video
    from diffusers.video_processor import VideoProcessor
    disp = "cpu"
    vae = AutoencoderKLWan.from_pretrained(modelo, subfolder="vae", torch_dtype=torch.float32,
                                           local_files_only=True).to(disp)
    vae.enable_tiling() if hasattr(vae, "enable_tiling") else None
    with torch.no_grad():
        z = torch.load(latentes).to(disp, torch.float32)
        media = torch.tensor(vae.config.latents_mean).view(1, vae.config.z_dim, 1, 1, 1).to(z.device, z.dtype)
        escala = 1.0 / torch.tensor(vae.config.latents_std).view(1, vae.config.z_dim, 1, 1, 1).to(z.device, z.dtype)
        video = vae.decode(z / escala + media, return_dict=False)[0]
    escala_vae = 2 ** len(vae.temperal_downsample) if hasattr(vae, "temperal_downsample") else 8
    cuadros = VideoProcessor(vae_scale_factor=escala_vae).postprocess_video(video.cpu(), output_type="np")[0]
    export_to_video(cuadros, str(salida), fps=fps)
    return salida


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="?")
    p.add_argument("--decodificar", help="solo pasar a video unos latentes guardados (.latentes.pt)")
    p.add_argument("-o", required=True)
    p.add_argument("--ancho", type=int, default=480)
    p.add_argument("--alto", type=int, default=832)
    p.add_argument("--cuadros", type=int, default=49, help="4k+1 (49 = 2 s a 24 fps)")
    p.add_argument("--pasos", type=int, default=30)
    p.add_argument("--semilla", type=int, default=7)
    p.add_argument("--liviano", action="store_true", help="Wan 2.1 1.3B en vez de Wan 2.2 5B")
    p.add_argument("--fps", type=int, default=None, help="24 para 2.2, 16 para 2.1")
    a = p.parse_args()
    modelo = LIVIANO if a.liviano else MODELO
    fps = a.fps or (16 if a.liviano else 24)
    if a.decodificar:
        print(decodificar(Path(a.decodificar), Path(a.o), modelo, fps))
        return
    print(json.dumps(generar(a.prompt, Path(a.o), a.ancho, a.alto, a.cuadros, a.pasos, semilla=a.semilla,
                             fps=fps, modelo=modelo),
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
