"""Escribir y leer LUT 3D en formato .cube (compatible con DaVinci, Premiere, ffmpeg)."""
from pathlib import Path

import numpy as np

from .look import Look, transformar


def rejilla(n: int) -> np.ndarray:
    """Puntos de la rejilla en orden .cube (rojo varía más rápido)."""
    eje = np.linspace(0, 1, n)
    b, g, r = np.meshgrid(eje, eje, eje, indexing="ij")
    return np.stack([r, g, b], axis=-1).reshape(-1, 3)


def escribir_cube(ruta: Path, valores: np.ndarray, n: int, titulo: str):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8") as f:
        f.write(f'TITLE "{" ".join(titulo.replace(chr(34), " ").split())}"\nLUT_3D_SIZE {n}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        np.savetxt(f, np.clip(valores, 0, 1), fmt="%.6f")
    return ruta


def leer_cube(ruta: Path):
    n, filas = None, []
    for linea in Path(ruta).read_text(encoding="utf-8", errors="replace").splitlines():
        p = linea.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "LUT_3D_SIZE":
            n = int(p[1])
        elif p[0][0].isdigit() or p[0][0] in "-.":
            filas.append([float(x) for x in p[:3]])
    return n, np.array(filas)


def construir_lut(entrada: str, look: Look, ruta: Path, n: int = 65) -> Path:
    valores = transformar(rejilla(n), entrada, look)
    return escribir_cube(ruta, valores, n, f"{entrada} -> {look.nombre}")
