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
NEGATIVO = ("texto, marca de agua, subtítulos, logos, borroso, deformado, manos deformes, "
            "colores saturados, sobreexpuesto, estático, baja calidad, artefactos")


def generar(prompt: str, salida: Path, ancho: int = 480, alto: int = 832, cuadros: int = 49,
            pasos: int = 30, guia: float = 5.0, semilla: int = 7, fps: int = 24) -> dict:
    import torch
    from diffusers import AutoencoderKLWan, WanPipeline
    from diffusers.utils import export_to_video
    from transformers import UMT5EncoderModel, AutoTokenizer

    disp = "mps" if torch.backends.mps.is_available() else "cpu"
    tiempos, t0 = {}, time.perf_counter()

    # 1) texto → embeddings, y se libera el codificador
    tok = AutoTokenizer.from_pretrained(MODELO, subfolder="tokenizer")
    enc = UMT5EncoderModel.from_pretrained(MODELO, subfolder="text_encoder", torch_dtype=torch.bfloat16).to(disp)

    def codificar(texto):
        x = tok([texto], padding="max_length", max_length=512, truncation=True, return_tensors="pt")
        with torch.no_grad():
            e = enc(x.input_ids.to(disp), x.attention_mask.to(disp)).last_hidden_state
        n = int(x.attention_mask.sum())
        e[:, n:] = 0  # igual que el pipeline: lo que sobra va en cero
        return e
    pos, neg = codificar(prompt), codificar(NEGATIVO)
    del enc
    gc.collect()
    torch.mps.empty_cache() if disp == "mps" else None
    tiempos["texto"] = time.perf_counter() - t0

    # 2) difusión
    t1 = time.perf_counter()
    vae = AutoencoderKLWan.from_pretrained(MODELO, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanPipeline.from_pretrained(MODELO, vae=vae, text_encoder=None, tokenizer=None,
                                       torch_dtype=torch.bfloat16).to(disp)
    pipe.vae.enable_tiling() if hasattr(pipe.vae, "enable_tiling") else None
    gen = torch.Generator("cpu").manual_seed(semilla)
    cuadros_v = pipe(prompt_embeds=pos, negative_prompt_embeds=neg, height=alto, width=ancho,
                     num_frames=cuadros, num_inference_steps=pasos, guidance_scale=guia, generator=gen).frames[0]
    tiempos["video"] = time.perf_counter() - t1
    salida.parent.mkdir(parents=True, exist_ok=True)
    export_to_video(cuadros_v, str(salida), fps=fps)
    tiempos["total"] = time.perf_counter() - t0
    info = {"prompt": prompt, "ancho": ancho, "alto": alto, "cuadros": cuadros, "pasos": pasos,
            "fps": fps, "dispositivo": disp, "tiempos_s": {k: round(v, 1) for k, v in tiempos.items()}}
    salida.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt")
    p.add_argument("-o", required=True)
    p.add_argument("--ancho", type=int, default=480)
    p.add_argument("--alto", type=int, default=832)
    p.add_argument("--cuadros", type=int, default=49, help="4k+1 (49 = 2 s a 24 fps)")
    p.add_argument("--pasos", type=int, default=30)
    p.add_argument("--semilla", type=int, default=7)
    a = p.parse_args()
    print(json.dumps(generar(a.prompt, Path(a.o), a.ancho, a.alto, a.cuadros, a.pasos, semilla=a.semilla),
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
