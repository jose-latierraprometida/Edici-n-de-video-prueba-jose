"""Leer el audio de un archivo como arreglo numpy."""
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from ..medios import requiere


def leer_audio(ruta: Path, sr: int = 16000, canales: int | None = None, desde: float | None = None,
               duracion: float | None = None) -> np.ndarray:
    """Devuelve (muestras, canales) en float32. canales=None conserva los originales.
    La muestra 0 es el comienzo del ARCHIVO: si el sonido entra después que la imagen, adelante va silencio."""
    requiere("ffmpeg")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if desde is not None:
        cmd += ["-ss", f"{max(desde, 0):.4f}"]
    cmd += ["-i", str(ruta)]
    if duracion is not None:
        cmd += ["-t", f"{duracion:.4f}"]
    cmd += ["-map", "0:a:0", "-af", "aresample=first_pts=0", "-ar", str(sr)]
    if canales:
        cmd += ["-ac", str(canales)]
    cmd += ["-f", "f32le", "-acodec", "pcm_f32le", "-"]
    if duracion is None:         # entero puede ser de varios gigas: va a disco y solo ocupa memoria lo que se usa
        with tempfile.TemporaryFile() as f:
            r = subprocess.run(cmd, stdout=f, stderr=subprocess.PIPE)
            r.check_returncode()
            n = f.seek(0, 2) // 4
            x = np.asarray(np.memmap(f, np.float32, "c", shape=n)) if n else np.zeros(0, np.float32)
    else:
        x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)
    if canales:
        return x.reshape(-1, canales)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                            "-of", "csv=p=0", str(ruta)], capture_output=True, text=True).stdout.strip() or 1)
    return x.reshape(-1, n)
