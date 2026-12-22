"""Revelado final: cada plano recibe el mismo acabado de película, medido en la cara que se ve en ESE plano.

Sección [final] de un look:  croma, tono = color de la piel (Lab) · pelicula = fuerza del LUT de cine (0-1)
Se puede poner al dibujar los planos o encima de un plano ya terminado (así no hacen falta los originales)."""
from __future__ import annotations

import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ..color import piel as pl
from ..color.lut import escribir_cube, rejilla
from ..color.pelicula import pelicula

TIPICA = (51.0, 31.0, 50.5)          # rostro ya colorizado, si en el plano no se ve ninguno: claridad, color, tono


def medir(video: str | Path, dur: float, desde: float = 0.0, n: int = 4, luts=()) -> tuple[float, float, float] | None:
    """(claridad, color, tono) de los rostros del plano; None si no hay."""
    from ..color.lut import leer_cube
    from . import vista
    tablas = [leer_cube(Path(l)) for l in luts]
    out = []
    for im, cs in vista.caras_en(str(video), desde + np.linspace(.08, .9, n) * dur, con_imagen=True):
        for c in cs:
            if (m := pl.muestra(im / 255., c)) is not None:
                for k, tabla in tablas:
                    i = np.clip(np.round(m * (k - 1)).astype(int), 0, k - 1)
                    m = tabla[i[2] * k * k + i[1] * k + i[0]]
                L, a, b = pl.a_lab(m)
                if L > 32:                   # una cara a contraluz no dice de qué color es la piel
                    out.append((L, np.hypot(a, b), np.degrees(np.arctan2(b, a))))
    return tuple(float(x) for x in np.median(out, axis=0)) if out else None


def suavizar(medidas: list, ancho: int = 1) -> list[tuple]:
    """El color no salta entre planos vecinos de la misma cámara: mediana de cada uno con los de al lado."""
    ok = [(i, m) for i, m in enumerate(medidas) if m]
    if not ok:
        return [TIPICA] * len(medidas)
    out = []
    for i in range(len(medidas)):
        k = min(range(len(ok)), key=lambda j: abs(ok[j][0] - i))
        out.append(tuple(np.median([m for _, m in ok[max(k - ancho, 0): k + ancho + 1]], axis=0)))
    return out


def lut(medida: tuple | None, ajustes: dict, carpeta: Path) -> Path:
    L, c, h = medida or TIPICA
    c, h = round(float(np.clip(c, 22, 42)) * 2) / 2, round(float(np.clip(h, 38, 62)) * 2) / 2
    k = repr((c, h, sorted(ajustes.items())))
    ruta = Path(carpeta) / f"final_{hashlib.md5(k.encode()).hexdigest()[:12]}.cube"
    if not ruta.exists():
        rad = np.radians(h)
        cara = pl.de_lab(np.array([51.0, c * np.cos(rad), c * np.sin(rad)]))
        v = pl.revelar(rejilla(33), cara, ajustes.get("croma", 30.5), ajustes.get("tono", 49.0))
        escribir_cube(ruta, pelicula(v, ajustes.get("pelicula", .6)), 33, "final")
    return ruta


def filtro(cubo: Path, suave: float = .45) -> str:
    return "format=gbrp16le," + (f"gblur=sigma={suave}," if suave else "") + f"lut3d=file='{cubo}':interp=tetrahedral"


def lut_remotion(carpeta: Path) -> Path:
    """Remotion pierde un poco de rojo y de azul al leer y guardar (las paredes salen verdosas). Medido con un cuadro
    exacto antes y después: aquí se le suma lo que va a perder."""
    ruta = Path(carpeta) / "remotion_1.cube"
    if not ruta.exists():
        v = rejilla(33)
        escribir_cube(ruta, np.clip(v + (np.array([4.2, 2.1, 2.9]) + np.array([-5.5, -1.5, 3.0]) * v) / 255, 0, 1), 33, "remotion")
    return ruta


def pasar(trabajos: list[tuple[Path, Path, Path]], hilos: int = 3, suave: float = .45) -> list[Path]:
    """[(plano terminado, salida, LUT)]. Mismos cuadros, misma cadencia; conserva la transparencia de los .mov."""
    def uno(z):
        ent, sal, cubo = z
        if sal.exists():
            return sal
        med = sal.with_name(sal.stem + ".tmp" + sal.suffix)
        if sal.suffix == ".mov":
            flt = (f"[0:v]format=yuva444p10le,split[a][b];[a]alphaextract[m];[b]format=yuv444p10le,{filtro(cubo, suave)},"
                   "scale=out_color_matrix=bt709:out_range=tv,format=yuv444p10le[v];[v][m]alphamerge,format=yuva444p10le[o]")
            cod = ["-c:v", "prores_ks", "-profile:v", "4444"]
        else:
            flt = f"[0:v]{filtro(cubo, suave)},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le[o]"
            cod = ["-c:v", "hevc_videotoolbox", "-bf", "0", "-q:v", "76", "-profile:v", "main10", "-tag:v", "hvc1"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ent), "-filter_complex", flt, "-map", "[o]", "-an", *cod,
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-fps_mode", "passthrough", str(med)], check=True)
        med.replace(sal)
        return sal
    with ThreadPoolExecutor(hilos) as ex:
        return list(ex.map(uno, trabajos))
