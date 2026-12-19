"""B-roll con Wan 2.2 TI2V-5B comprimido (GGUF) a través de ComfyUI local.

ComfyUI vive aparte en ~/.cache/hofman/comfyui con su propio entorno. Este módulo
arranca su servidor en 127.0.0.1, le manda la receta (workflow) y junta los cuadros
en un .mp4 con ffmpeg.

Uso:
    python -m hofman.broll.comfy "niebla sobre montañas al amanecer" salida.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

COMFY = Path.home() / ".cache/hofman/comfyui"
PUERTO = 8188
URL = f"http://127.0.0.1:{PUERTO}"

GENERADOR = "Wan2.2-TI2V-5B-Q8_0.gguf"
LECTOR = "umt5-xxl-encoder-Q5_K_M.gguf"
REVELADOR = "wan2.2_vae.safetensors"
TURBO = "Wan22_TI2V_5B_Turbo_lora_rank_64_fp16.safetensors"  # 4 pasos, sin CFG

# Negativo estándar de Wan (en chino en el original; esta es la versión en inglés).
NEGATIVO = (
    "vivid colors, overexposed, static, blurry details, subtitles, style, artwork, painting, "
    "still image, overall gray, worst quality, low quality, JPEG artifacts, ugly, deformed, "
    "extra fingers, poorly drawn hands, poorly drawn face, disfigured, malformed limbs, "
    "fused fingers, cluttered background, three legs, many people in background, walking backwards"
)


def receta(texto: str, ancho: int, alto: int, cuadros: int, pasos: int, semilla: int,
           prefijo: str, cfg: float = 5.0, turbo: bool = False) -> dict:
    flujo = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": GENERADOR}},
        "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["11", 0] if turbo else ["1", 0], "shift": 8.0}},
        "3": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": LECTOR, "type": "wan"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": REVELADOR}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": texto}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": NEGATIVO}},
        "7": {"class_type": "Wan22ImageToVideoLatent",
              "inputs": {"vae": ["4", 0], "width": ancho, "height": alto,
                         "length": cuadros, "batch_size": 1}},
        "8": {"class_type": "KSampler",
              "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["6", 0],
                         "latent_image": ["7", 0], "seed": semilla, "steps": pasos, "cfg": cfg,
                         "sampler_name": "euler" if turbo else "uni_pc", "scheduler": "simple", "denoise": 1.0}},
        # Revelado por pedazos para no pedir toda la memoria de golpe.
        "9": {"class_type": "VAEDecodeTiled",
              "inputs": {"samples": ["8", 0], "vae": ["4", 0], "tile_size": 256,
                         "overlap": 64, "temporal_size": 32, "temporal_overlap": 8}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": prefijo}},
    }
    if turbo:
        flujo["11"] = {"class_type": "LoraLoaderModelOnly",
                       "inputs": {"model": ["1", 0], "lora_name": TURBO, "strength_model": 1.0}}
    return flujo


def _vivo() -> bool:
    try:
        urllib.request.urlopen(URL + "/system_stats", timeout=2)
        return True
    except Exception:
        return False


def arrancar(registro: Path) -> subprocess.Popen | None:
    if _vivo():
        return None
    py = COMFY / ".venv/bin/python"
    proc = subprocess.Popen(
        [str(py), "main.py", "--listen", "127.0.0.1", "--port", str(PUERTO),
         "--disable-auto-launch", "--force-fp16"],
        cwd=COMFY, stdout=open(registro, "w"), stderr=subprocess.STDOUT)
    for _ in range(180):
        if _vivo():
            return proc
        if proc.poll() is not None:
            sys.exit(f"ComfyUI no arrancó; ver {registro}")
        time.sleep(1)
    sys.exit("ComfyUI tardó demasiado en arrancar")


def pedir(flujo: dict) -> str:
    datos = json.dumps({"prompt": flujo}).encode()
    req = urllib.request.Request(URL + "/prompt", datos, {"Content-Type": "application/json"})
    resp = json.load(urllib.request.urlopen(req))
    if resp.get("node_errors"):
        sys.exit(f"Receta con errores: {resp['node_errors']}")
    return resp["prompt_id"]


def esperar(pid: str) -> dict:
    while True:
        hist = json.load(urllib.request.urlopen(f"{URL}/history/{pid}"))
        if pid in hist:
            h = hist[pid]
            st = h.get("status", {})
            if st.get("status_str") == "error":
                sys.exit(f"Falló la generación: {json.dumps(st.get('messages'))[:2000]}")
            if st.get("completed"):
                return h
        time.sleep(3)


def generar(texto: str, salida: Path, ancho=480, alto=832, cuadros=49, pasos=20,
            semilla=42, fps=24, turbo=False) -> Path:
    salida = Path(salida).resolve()
    prefijo = f"hofman/{salida.stem}"
    proc = arrancar(salida.with_suffix(".comfy.log"))
    try:
        t0 = time.time()
        cfg = 1.0 if turbo else 5.0
        h = esperar(pedir(receta(texto, ancho, alto, cuadros, pasos, semilla, prefijo, cfg, turbo)))
        imgs = h["outputs"]["10"]["images"]
        carpeta = COMFY / "output" / imgs[0]["subfolder"]
        base = imgs[0]["filename"].rsplit("_", 2)[0]
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
             "-pattern_type", "glob", "-i", str(carpeta / f"{base}_*.png"),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(salida)],
            check=True)
        print(f"Listo en {time.time() - t0:.0f} s: {salida}")
        return salida
    finally:
        if proc:
            proc.terminate()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("texto")
    ap.add_argument("salida")
    ap.add_argument("--ancho", type=int, default=480)
    ap.add_argument("--alto", type=int, default=832)
    ap.add_argument("--cuadros", type=int, default=49)
    ap.add_argument("--pasos", type=int, default=20)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--turbo", action="store_true", help="versión acelerada: 4 pasos, sin CFG")
    a = ap.parse_args()
    pasos = 4 if a.turbo and a.pasos == 20 else a.pasos
    generar(a.texto, Path(a.salida), a.ancho, a.alto, a.cuadros, pasos, a.semilla, turbo=a.turbo)


if __name__ == "__main__":
    main()
