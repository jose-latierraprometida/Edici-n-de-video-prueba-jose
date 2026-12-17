"""Encuadre vertical 9:16: sigue la cara y alterna zooms entre cortes (punch-in).

Cada tramo del plan recibe un recorte fijo de tamaño (zoom) y una posición que puede
seguir suavemente a la persona si se mueve.
"""
from dataclasses import dataclass, asdict

import numpy as np

SALIDA = (1080, 1920)


@dataclass
class Encuadre:
    ancho: int          # tamaño del recorte en píxeles del video original
    alto: int
    x: list             # [(t_relativo, x)] posición horizontal (esquina izquierda)
    y: list             # [(t_relativo, y)]
    zoom: float

    def dict(self):
        return asdict(self)


def _par(n: float) -> int:
    return int(n) // 2 * 2


def _cara_principal(muestras, a, b):
    """Muestras de la cara más grande dentro de [a, b]: lista de (t, x, y, h)."""
    out = []
    for m in muestras:
        if a - 0.25 <= m["t"] <= b + 0.25 and m["caras"]:
            c = m["caras"][0]
            out.append((m["t"], c["x"], c["y"], c["h"]))
    return out


def planificar_encuadre(tramos: list[dict], muestras: list[dict], ancho: int, alto: int, *,
                        punch: float = 1.15, altura_ojos: float = 0.40, seguir_umbral: float = 0.10) -> list[dict]:
    """Un encuadre por tramo. ancho/alto: tamaño del video original (ya rotado)."""
    if ancho / alto > 9 / 16:
        cw0, ch0 = alto * 9 / 16, alto
    else:
        cw0, ch0 = ancho, ancho * 16 / 9
    ultimo = (0.5, 0.4)
    resultado = []
    for k, t in enumerate(tramos):
        z = 1.0 if k % 2 == 0 else punch
        cw, ch = _par(cw0 / z), _par(ch0 / z)
        caras = _cara_principal(muestras, t["inicio"], t["fin"])
        if caras:
            xs = np.array([c[1] for c in caras]) * ancho
            ys = np.array([c[2] for c in caras]) * alto
            ts = np.array([c[0] for c in caras]) - t["inicio"]
            ultimo = (float(np.median(xs)) / ancho, float(np.median(ys)) / alto)
        else:
            xs = np.array([ultimo[0] * ancho]); ys = np.array([ultimo[1] * alto]); ts = np.array([0.0])

        def ajustar(cx, cy):
            return (float(np.clip(cx - cw / 2, 0, ancho - cw)), float(np.clip(cy - altura_ojos * ch, 0, alto - ch)))

        dur = t["fin"] - t["inicio"]
        if len(xs) >= 3 and (np.ptp(xs) > seguir_umbral * cw) and dur > 1.5:
            # seguir: puntos cada ~1 s, suavizados
            nodos = np.arange(0, dur + 1e-6, 1.0)
            if nodos[-1] < dur:
                nodos = np.append(nodos, dur)
            sx = np.interp(nodos, ts, xs)
            sy = np.interp(nodos, ts, ys)
            sx = np.convolve(np.pad(sx, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
            sy = np.convolve(np.pad(sy, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
            pos = [ajustar(a, b) for a, b in zip(sx, sy)]
            px = [(round(float(n), 3), round(p[0])) for n, p in zip(nodos, pos)]
            py = [(round(float(n), 3), round(p[1])) for n, p in zip(nodos, pos)]
        else:
            p = ajustar(float(np.median(xs)), float(np.median(ys)))
            px, py = [(0.0, round(p[0]))], [(0.0, round(p[1]))]
        resultado.append(Encuadre(cw, ch, px, py, z).dict())
    return resultado


def expresion(puntos: list) -> str:
    """Interpolación lineal por tramos en función de t, como expresión de ffmpeg."""
    if len(puntos) == 1:
        return str(puntos[0][1])
    expr = str(puntos[-1][1])
    for (t0, v0), (t1, v1) in reversed(list(zip(puntos, puntos[1:]))):
        tramo = f"({v0}+({v1}-{v0})*(t-{t0})/{max(t1 - t0, 1e-3)})"
        expr = f"if(lt(t\\,{t1})\\,{tramo}\\,{expr})"
    return expr


def filtro_encuadre(e: dict) -> str:
    return (f"crop=w={e['ancho']}:h={e['alto']}:x='{expresion(e['x'])}':y='{expresion(e['y'])}',"
            f"scale={SALIDA[0]}:{SALIDA[1]}:flags=lanczos,setsar=1")
