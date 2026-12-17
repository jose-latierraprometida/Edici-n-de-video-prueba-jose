"""Leer el audio de un archivo como arreglo numpy."""
import subprocess
from pathlib import Path

import numpy as np

from ..medios import requiere


def leer_audio(ruta: Path, sr: int = 16000, canales: int | None = None, desde: float | None = None,
               duracion: float | None = None) -> np.ndarray:
    """Devuelve (muestras, canales) en float32. canales=None conserva los originales."""
    requiere("ffmpeg")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if desde is not None:
        cmd += ["-ss", f"{max(desde, 0):.4f}"]
    cmd += ["-i", str(ruta)]
    if duracion is not None:
        cmd += ["-t", f"{duracion:.4f}"]
    cmd += ["-map", "0:a:0", "-ar", str(sr)]
    if canales:
        cmd += ["-ac", str(canales)]
    cmd += ["-f", "f32le", "-acodec", "pcm_f32le", "-"]
    datos = subprocess.run(cmd, capture_output=True, check=True).stdout
    x = np.frombuffer(datos, dtype=np.float32)
    if canales:
        return x.reshape(-1, canales)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                            "-of", "csv=p=0", str(ruta)], capture_output=True, text=True).stdout.strip() or 1)
    return x.reshape(-1, n)
