"""Igualar el color de las cámaras del podcast antes del look.

Se buscan las zonas casi neutras de cada cámara (pared, sofá, ropa clara), se mide su tinte en
luz lineal y se calcula la temperatura y el tinte que llevan a todas al mismo blanco, apenas cálido.
También se acerca el brillo, con un tope pequeño para no quemar ventanas.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from ..color import transfer as tf
from ..color.look import LUMA, Look

OBJETIVO = (1.07, 0.84)   # rojo/verde y azul/verde del blanco común (apenas cálido)
MUESTRAS = 9
ANCHO, ALTO = 320, 180
EXPO_MAX = 0.25           # pasos


def _cuadro(video: Path, t: float) -> np.ndarray | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={ANCHO}:{ALTO}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if len(r.stdout) != ANCHO * ALTO * 3:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, 3) / 255.0


def neutro(v: np.ndarray) -> np.ndarray | None:
    """Color lineal (RGB) de las zonas casi neutras; None si casi no hay."""
    y = v @ LUMA
    mx, mn = v.max(axis=1), v.min(axis=1)
    m = ((mx - mn) / (mx + 1e-6) < 0.3) & (y > 0.35) & (y < 0.88) & (mx < 0.95)
    if m.mean() < 0.05:
        return None
    return np.median(tf.rec709_a_lineal(v[m]), axis=0)


def ajuste(n: np.ndarray, objetivo=OBJETIVO) -> tuple[float, float]:
    """Temperatura y tinte de Look que llevan el neutro `n` al objetivo."""
    rg, bg = objetivo[0] / (n[0] / n[1]), objetivo[1] / (n[2] / n[1])
    x = (rg + bg - 2) / (1 + rg + bg)            # 0,06 * tinte
    return (rg - bg) * (1 - x) / 0.2, x / 0.06


def igualar(videos: list[Path], look: Look) -> list[Look]:
    """El mismo look para todas, cada una con su corrección previa."""
    from .multicam import _duracion
    neutros = []
    for v in videos:
        d = _duracion(Path(v))
        ns = [neutro(c) for t in np.linspace(0.08, 0.92, MUESTRAS) * d
              if (c := _cuadro(Path(v), t)) is not None]
        ns = [x for x in ns if x is not None]
        neutros.append(np.median(ns, axis=0) if ns else None)
    brillos = [np.log2(n @ LUMA) for n in neutros if n is not None]
    out = []
    for i, n in enumerate(neutros):
        if n is None:
            print(f"  ⚠ {Path(videos[i]).name}: sin zonas neutras, no se iguala")
            out.append(look)
            continue
        t, m = ajuste(n)
        e = float(np.clip(np.mean(brillos) - np.log2(n @ LUMA), -EXPO_MAX, EXPO_MAX))
        out.append(look.con(nombre=f"{look.nombre}-cam{i}", exposicion=look.exposicion + e,
                            temperatura=look.temperatura + t, tinte=look.tinte + m))
    return out
