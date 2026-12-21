"""La piel como referencia: lleva el rostro de cada cámara al mismo brillo y al mismo tono."""
from __future__ import annotations

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])
M = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]])
MI = np.linalg.inv(M)
BLANCO = np.array([.9505, 1.0, 1.089])

# Piel de referencia ANTES del look (Lab): brillo del rostro, cuánto color y hacia dónde (0 = rosado, 90 = amarillo)
CLARIDAD, CROMA, TONO = 52.0, 23.0, 50.0
PARED = (70.0, 1.0, 5.0)        # gris común de paredes y telas claras (Lab)


def a_lab(v):
    v = np.clip(np.asarray(v, float), 0, 1)
    lin = np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
    x = lin @ M.T / BLANCO
    f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def de_lab(q):
    fy = (q[..., 0] + 16) / 116
    f = np.stack([fy + q[..., 1] / 500, fy, fy - q[..., 2] / 200], -1)
    x = np.where(f > .206893, f ** 3, (f - 16 / 116) / 7.787) * BLANCO
    lin = np.clip(x @ MI.T, 0, 1)
    return np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)


def objetivo(suyo=None) -> tuple[float, float, float]:
    """(claridad, croma, tono) a los que va un rostro, según el color natural de esa persona (Lab).

    Cerca de la referencia todos quedan en ella (así un mismo rostro no salta entre cámaras). Lejos, manda la
    persona: una piel oscura sigue oscura y una muy clara sigue clara, con apenas una ayuda de luz."""
    if suyo is None:
        return CLARIDAD, CROMA, TONO
    lejos = lambda x, ref, libre: ref + np.sign(x - ref) * max(abs(x - ref) - libre, 0)
    c, h = float(np.hypot(*suyo[1:])), float(np.degrees(np.arctan2(suyo[2], suyo[1])))
    return (float(np.clip(lejos(float(suyo[0]), CLARIDAD, 8), 12, 86)), float(np.clip(lejos(c, CROMA, 10), 5, 38)),
            float(np.clip(lejos(h, TONO, 9), 25, 78)))


def muestra(im: np.ndarray, cara: tuple[float, float, float]) -> np.ndarray | None:
    """Color típico de la piel de una cara (x, y, tamaño en fracciones) en una imagen RGB 0-1. None si no se ve."""
    H, W = im.shape[:2]
    x, y, r = cara[0] * W, cara[1] * H, max(cara[2] * W * 0.24, 3)
    p = im[int(max(y - r, 0)):int(y + r), int(max(x - r, 0)):int(x + r)].reshape(-1, 3)
    p = p[(p[:, 0] > p[:, 1] * 1.03) & (p[:, 1] > p[:, 2] * 0.85)]      # fuera gafas, pelo y pared
    if len(p) < 20:
        return None
    l = p @ LUMA
    a, b = np.percentile(l, [35, 85])
    return np.median(p[(l >= a) & (l <= b)], axis=0)


def _curva(x, px, py):
    """Curva suave que pasa por los puntos y nunca se devuelve (cúbica monótona de Fritsch-Carlson)."""
    px, py = np.array(px, float), np.array(py, float)
    h, d = np.diff(px), np.diff(py) / np.diff(px)
    m = np.concatenate([[d[0]], np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / (d[:-1] + d[1:] + 1e-12), 0), [d[-1]]])
    k = np.clip(np.searchsorted(px, x, side="right") - 1, 0, len(h) - 1)
    t = (x - px[k]) / h[k]
    return ((2 * t**3 - 3 * t**2 + 1) * py[k] + (t**3 - 2 * t**2 + t) * h[k] * m[k]
            + (-2 * t**3 + 3 * t**2) * py[k + 1] + (t**3 - t**2) * h[k] * m[k + 1])


def brillo(v, piel, pared=None, claridad: float = CLARIDAD, claridad_pared: float = PARED[0]):
    """Negro en negro, blanco en blanco, el rostro en su brillo y la pared en el suyo."""
    lp = float(np.clip(a_lab(piel)[0], 8, 92))
    px, py = [0, lp], [0, float(np.clip(claridad, lp * .7, lp * 1.7))]
    if pared is not None:
        lw = float(a_lab(pared)[0])
        if lp + 8 < lw < 94 and py[1] + 8 < claridad_pared:
            px.append(lw)
            py.append(claridad_pared)
    q = a_lab(v)
    l = np.clip(q[..., :1], 1e-4, 100)
    n = _curva(l, px + [100], py + [100])
    # el color acompaña al brillo solo en parte: al aclarar no se vuelve chillón
    return de_lab(np.concatenate([n, q[..., 1:] * np.clip(n / l, .6, 1.7) ** 0.6], -1))


def limpiar_grises(v, fuerza: float = 0.65):
    """Paredes, sofá y blancos sin manchas verdes ni rosadas: se acercan todos al mismo gris apenas cálido."""
    q = a_lab(v)
    d = q[..., 1:] - np.array(PARED[1:])
    w = fuerza * np.exp(-((np.hypot(d[..., 0], d[..., 1]) / 10) ** 2)) * np.clip((q[..., 0] - 25) / 25, 0, 1)
    q[..., 1:] -= w[..., None] * d
    return de_lab(q)


def tono(v, piel, croma: float = CROMA, hacia: float = TONO, ancho: float = 32.0):
    """Lleva el color de la piel (y los tonos vecinos, como la madera) al de referencia. Lo demás no se toca."""
    _, a, b = a_lab(piel)
    h0, c0 = np.degrees(np.arctan2(b, a)), np.hypot(a, b)
    q = a_lab(v)
    c = np.hypot(q[..., 1], q[..., 2])
    h = np.degrees(np.arctan2(q[..., 2], q[..., 1]))
    d = (h - h0 + 180) % 360 - 180
    w = np.exp(-0.5 * (d / ancho) ** 2) * np.clip(c / 8, 0, 1)
    h2 = np.radians(h + w * np.clip(hacia - h0, -35, 35))
    c2 = c * (1 + w * (np.clip(croma / max(c0, 1), .5, 1.8) - 1))
    return de_lab(np.stack([q[..., 0], c2 * np.cos(h2), c2 * np.sin(h2)], -1))


def apagar_verdes(v, fuerza: float = 0.42):
    """Pasto y amarillos chillones de la ventana: menos color y un poco menos de luz, para que mande la cara."""
    q = a_lab(v)
    c = np.hypot(q[..., 1], q[..., 2])
    h = np.degrees(np.arctan2(q[..., 2], q[..., 1]))
    w = fuerza * np.clip((h - 78) / 16, 0, 1) * np.clip((165 - h) / 20, 0, 1) * np.clip((c - 8) / 12, 0, 1)
    q[..., 1:] *= (1 - w)[..., None]
    q[..., 0] *= 1 - 0.22 * w
    return de_lab(q)


def revelar(v, piel=None, croma: float | None = None, hacia: float | None = None, negro: float = 2.0, medios: float = 4.0,
            techo: float = 97.0, sombras: float = 0.35):
    """Último toque, como un revelado de cine: abre un poco las sombras, aclara la cara y redondea los blancos.

    `piel` = color actual del rostro (RGB); `croma` y `hacia` = cuánto color y hacia dónde debe quedar (Lab).
    `negro` y `medios` = puntos de claridad (0-100) que suben el negro y la mitad; `sombras` = cuánto tinte pierden los oscuros."""
    if piel is not None and (croma or hacia):
        q0 = a_lab(piel)
        n = a_lab(tono(v, piel, croma or float(np.hypot(*q0[1:])), hacia or float(np.degrees(np.arctan2(q0[2], q0[1]))), 24.0))
        o = a_lab(v)                       # paredes y telas claras casi no tienen color: se quedan como estaban
        w = np.clip((np.hypot(o[..., 1], o[..., 2]) - 9) / 9, 0, 1)[..., None]
        v = de_lab(o + (n - o) * w)
    q = a_lab(v)
    l = _curva(np.clip(q[..., :1], 0, 100), [0, 14, 50, 78, 100], [negro, 14 + negro * 1.25, 50 + medios, 78 + medios * .45, techo])
    k = 1 - sombras * np.clip(1 - q[..., :1] / 28, 0, 1)
    return de_lab(np.concatenate([l, q[..., 1:] * k], -1))
