"""Encuadre vertical 9:16: sigue la cara y alterna zooms entre cortes, con movimiento suave.

Cada tramo recibe un recorte 9:16 a tamaño completo que puede seguir a la persona si se mueve.
Encima va el zoom, animado dentro del tramo (filtro perspective, con precisión de subpíxel):
  - al empezar, pasa del zoom con que terminó el tramo anterior al suyo en TRANSICION segundos,
    con curva suave (arranca y frena despacio, smoothstep), así no hay saltos de zoom;
  - durante el tramo se acerca lento y continuo (EMPUJE), también con curva suave.
Los tramos alternan entre zoom 1 y `punch`.
"""
from dataclasses import dataclass, asdict

import numpy as np

SALIDA = (1080, 1920)
TRANSICION = 0.6   # segundos del cambio de zoom entre tramos
EMPUJE = 0.035     # acercamiento lento a lo largo de cada tramo (3,5 %)


@dataclass
class Encuadre:
    ancho: int          # tamaño del recorte en píxeles del video original
    alto: int
    x: list             # [(t_relativo, x)] posición horizontal (esquina izquierda)
    y: list             # [(t_relativo, y)]
    zoom: float                 # zoom de destino del tramo
    zoom_inicio: float = 1.0    # zoom con que empieza (el final del tramo anterior)
    foco: tuple = (0.5, 0.4)    # cara dentro del recorte (0-1): centro del zoom
    duracion: float = 0.0
    fps: float = 30.0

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
                        punch: float = 1.15, altura_ojos: float = 0.40, seguir_umbral: float = 0.10,
                        fps: float = 30.0) -> list[dict]:
    """Un encuadre por tramo. ancho/alto: tamaño del video original (ya rotado)."""
    if ancho / alto > 9 / 16:
        cw0, ch0 = alto * 9 / 16, alto
    else:
        cw0, ch0 = ancho, ancho * 16 / 9
    ultimo = (0.5, 0.4)
    resultado = []
    z_prev = None
    cw, ch = _par(cw0), _par(ch0)
    for k, t in enumerate(tramos):
        z = 1.0 if k % 2 == 0 else punch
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
        # dónde queda la cara dentro del recorte: el zoom se centra ahí
        cx, cy = float(np.median(xs)), float(np.median(ys))
        fx = (cx - px[0][1]) / cw if len(px) == 1 else (cx - float(np.median([q[1] for q in px]))) / cw
        fy = (cy - (py[0][1] if len(py) == 1 else float(np.median([q[1] for q in py])))) / ch
        foco = (round(float(np.clip(fx, 0, 1)), 4), round(float(np.clip(fy, 0, 1)), 4))
        z0 = z if z_prev is None else z_prev
        resultado.append(Encuadre(cw, ch, px, py, z, round(z0, 4), foco, round(dur, 3), fps).dict())
        z_prev = z + EMPUJE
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


def _suave(u: str) -> str:
    """smoothstep de u recortado a 0-1: arranca y frena despacio."""
    c = f"clip({u}\\,0\\,1)"
    return f"({c}*{c}*(3-2*{c}))"


def expresion_zoom(e: dict, altura_ojos: float = 0.40) -> dict:
    """Esquinas del rectángulo a ampliar (en el cuadro 1080x1920), como expresiones por fotograma."""
    fps = e.get("fps", 30.0)
    z1 = e["zoom"]
    z0 = e.get("zoom_inicio", z1)
    dur = max(e.get("duracion", 0.0), 1e-3)
    t = f"(in/{fps})"
    trans = min(TRANSICION, dur)
    z = f"({z0}+({z1 - z0:.4f})*{_suave(f'{t}/{trans:.3f}')}+{EMPUJE}*{_suave(f'{t}/{dur:.3f}')})"
    fx, fy = e.get("foco", (0.5, 0.4))
    w, h = f"(W/{z})", f"(H/{z})"
    izq = f"clip({fx}*W-{w}/2\\,0\\,W-{w})"
    arr = f"clip({fy}*H-{altura_ojos}*{h}\\,0\\,H-{h})"
    return {"x0": izq, "y0": arr, "x1": f"{izq}+{w}", "y1": arr,
            "x2": izq, "y2": f"{arr}+{h}", "x3": f"{izq}+{w}", "y3": f"{arr}+{h}"}


def filtro_encuadre(e: dict) -> str:
    base = (f"crop=w={e['ancho']}:h={e['alto']}:x='{expresion(e['x'])}':y='{expresion(e['y'])}',"
            f"scale={SALIDA[0]}:{SALIDA[1]}:flags=lanczos,setsar=1")
    if "zoom_inicio" not in e or (e["zoom"] == e["zoom_inicio"] == 1.0 and not EMPUJE):
        return base
    esq = expresion_zoom(e)
    persp = ":".join(f"{k}='{v}'" for k, v in esq.items())
    return f"{base},perspective={persp}:interpolation=cubic:eval=frame"
