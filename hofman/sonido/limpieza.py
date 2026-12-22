"""Ruido de fondo parejo: si una toma suena con más aire que las demás, se limpia solo esa, y desde su primer instante."""
import subprocess
from pathlib import Path

import numpy as np

SOBRA = 4.0     # dB por encima de las demás tomas para que se note el cambio de fondo


def piso(video: Path, inicio: float, dur: float) -> float:
    """Nivel (dB) del fondo cuando nadie habla, entre 300 y 7000 Hz: lo que el oído nota en un celular."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{inicio:.3f}", "-t", f"{dur:.3f}", "-i", str(video), "-vn",
                        "-af", "highpass=f=300,highpass=f=300,lowpass=f=7000", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.float32)
    n = len(x) // 800
    if n < 4:
        return float("nan")
    return float(np.percentile(20 * np.log10(np.sqrt((x[:n * 800].reshape(n, 800) ** 2).mean(1)) + 1e-7), 8))


def aislada(video: Path, segundos: int = 150) -> bool:
    """¿La voz ya viene aislada? Sus pausas quedan en silencio casi total (bajo -80 dB); una grabación normal no baja de -70.
    Volver a limpiarla se come las sílabas suaves («empecé a buscar» desaparecía de la mezcla)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-t", str(segundos), "-i", str(video), "-vn", "-af", "highpass=f=300,lowpass=f=7000",
                        "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True)
    x = np.frombuffer(r.stdout[:len(r.stdout) // 4 * 4], np.float32)
    n = len(x) // 800
    if n < 40:
        return False
    return float(np.percentile(20 * np.log10(np.sqrt((x[:n * 800].reshape(n, 800) ** 2).mean(1)) + 1e-7), 2)) < -80


def emparejar(pisos: list[float]) -> list[str]:
    """Filtro de ffmpeg para cada toma ("" si ya está pareja). El objetivo es la mitad más limpia."""
    buenos = [p for p in pisos if np.isfinite(p)]
    if len(buenos) < 2:
        return [""] * len(pisos)
    meta = float(np.median(buenos))
    return [f"afftdn=nr={min(p - meta + 3, 20):.1f}:nf={np.clip(p + 12, -80, -20):.1f}"
            if np.isfinite(p) and p - meta >= SOBRA else "" for p in pisos]
