"""Piezas tristes y nostálgicas, distintas entre sí, a la medida de un reel: tono menor, compás, melodía y acompañante propios.

Cada mundo se escribe en grados de la escala menor (0 = tónica, 7 = una octava arriba). `melodia`: por compás, (tiempo, grado, duración)."""
import random
from dataclasses import dataclass, field

import numpy as np

SR = 48000
ESCALA = (0, 2, 3, 5, 7, 8, 10)
ACORDES = {"i": (0, 2, 4), "III": (2, 4, 6), "iv": (3, 5, 7), "v": (4, 6, 8), "VI": (5, 7, 9), "VII": (6, 8, 10)}


@dataclass
class Mundo:
    nombre: str
    tonica: int                       # nota MIDI de la tónica grave (45 = La2)
    tiempos: int                      # pulsos por compás
    compas: float                     # segundos por compás (se estira para que el cierre entre en su acorde)
    acordes: list
    melodia: list
    patron: list                      # acompañamiento: (pulso, nota del acorde 0-4, fuerza relativa)
    mano: str = "piano"               # quién lleva el acompañamiento: piano o guitarra
    canta: str = "piano"              # quién lleva la melodía: piano, chelo o los dos
    cinta: float = 0.0                # vaivén de cinta vieja (0 a 1)
    octava: int = 2                   # octava de la melodía sobre la tónica grave
    brillo: int = 5200                # agudos del piano (más bajo = más fieltro)
    cuerdas: float = 1.0
    calla: int = 2                    # compases del comienzo sin melodía
    extra: dict = field(default_factory=dict)


V4 = [(0, 0, 0), (1, 2, -8), (2, 3, -5), (3, 2, -8)]
OCHO = [(0, 0, 0), (.5, 1, -9), (1, 2, -7), (1.5, 3, -8), (2, 4, -4), (2.5, 3, -8), (3, 2, -8), (3.5, 1, -10)]
VALS = [(0, 0, 0), (1, 2, -9), (1, 3, -11), (2, 2, -10), (2, 3, -12)]
SEIS = [(0, 0, 0), (1, 1, -9), (2, 2, -8), (3, 3, -4), (4, 2, -9), (5, 1, -10)]
MUNDOS = {
    "vals": Mundo("vals", 45, 3, 2.9, ["i", "VI", "III", "VII", "i", "iv", "VI", "v"],
                  [[(0, 4, 2), (2, 3, 1)], [(0, 2, 3)], [(0, 4, 2), (2, 6, 1)], [(0, 3, 3)], [(0, 7, 2), (2, 6, 1)], [(0, 5, 2), (2, 3, 1)], [(0, 2, 2), (2, 0, 1)], [(0, 1, 3)]],
                  VALS, canta="los dos", brillo=4200),
    "guitarra": Mundo("guitarra", 40, 4, 3.5, ["i", "VI", "iv", "v", "i", "III", "VI", "VII"],
                      [[(0, 2, 1.5), (1.5, 1, .5), (2, 0, 2)], [(0, 0, 3)], [(0, 3, 1.5), (1.5, 2, .5), (2, 0, 2)], [(0, 1, 3)], [(0, 4, 2), (2, 2, 2)], [(0, 6, 2), (2, 4, 2)],
                       [(0, 5, 1.5), (1.5, 4, .5), (2, 2, 2)], [(0, 1, 3)]], OCHO, mano="guitarra", octava=3, brillo=4000, cuerdas=.7),
    "cinta": Mundo("cinta", 38, 6, 3.7, ["i", "III", "VII", "iv", "VI", "III", "iv", "v"],
                   [[(0, 4, 5)], [(0, 6, 3), (3, 4, 3)], [(0, 3, 5)], [(0, 5, 3), (3, 3, 3)], [(0, 2, 5)], [(0, 4, 2), (2, 3, 1), (3, 2, 3)], [(0, 0, 5)], [(0, 1, 5)]],
                   SEIS, cinta=1.0, octava=2, brillo=3000, cuerdas=.45),
    "chelo": Mundo("chelo", 42, 4, 3.9, ["i", "VII", "VI", "iv", "i", "v", "VI", "VII"],
                   [[(0, 0, 3), (3, 1, 1)], [(0, 3, 4)], [(0, 2, 3), (3, 1, 1)], [(0, 0, 4)], [(0, 4, 3), (3, 3, 1)], [(0, 1, 4)], [(0, 2, 2), (2, 0, 2)], [(0, -1, 4)]],
                   V4, canta="chelo", octava=1, brillo=3600, cuerdas=.6, calla=1),
    "cajita": Mundo("cajita", 48, 3, 2.6, ["i", "v", "VI", "III", "iv", "i", "iv", "v"],
                    [[(0, 7, 1), (1, 8, 1), (2, 9, 1)], [(0, 8, 2), (2, 4, 1)], [(0, 7, 1), (1, 5, 1), (2, 7, 1)], [(0, 6, 2), (2, 4, 1)], [(0, 5, 1), (1, 7, 1), (2, 5, 1)],
                     [(0, 4, 2), (2, 2, 1)], [(0, 3, 1), (1, 5, 1), (2, 3, 1)], [(0, 1, 3)]], VALS, octava=2, cinta=.45, brillo=6500, cuerdas=.4),
    "marea": Mundo("marea", 47, 4, 3.3, ["i", "i", "VI", "VI", "iv", "iv", "v", "VII"],
                   [[(0, 2, 1), (1, 2, 1), (2, 2, 1), (3, 1, 1)], [(0, 0, 4)], [(0, 2, 1), (1, 2, 1), (2, 2, 1), (3, 3, 1)], [(0, 0, 4)], [(0, 5, 1), (1, 5, 1), (2, 5, 1), (3, 4, 1)],
                    [(0, 3, 4)], [(0, 1, 1), (1, 1, 1), (2, 1, 1), (3, 2, 1)], [(0, 1, 4)]], OCHO, brillo=4600, cuerdas=1.5),
    "noche": Mundo("noche", 43, 4, 4.4, ["i", "VI", "iv", "v"],
                   [[(1, 4, 3)], [(1, 2, 2), (3, 0, 1)], [(1, 3, 3)], [(1, 1, 3)]], [(0, 0, 0), (0, 2, -8), (0, 3, -8), (2.5, 2, -12)], canta="los dos", brillo=2800, cuerdas=1.3, calla=1),
    "camino": Mundo("camino", 37, 6, 3.4, ["i", "VI", "III", "VII"],
                    [[(0, 4, 2), (2, 3, 1), (3, 2, 3)], [(0, 0, 3), (3, 2, 3)], [(0, 4, 2), (2, 6, 1), (3, 4, 3)], [(0, 3, 3), (3, 1, 3)]], SEIS, mano="guitarra", canta="los dos", octava=3, brillo=4000, cuerdas=.6),
}


def nota(m: Mundo, grado: int) -> int:
    """Nota MIDI de un grado de la escala, sobre la tónica grave."""
    o, g = divmod(grado, 7)
    return m.tonica + 12 * o + ESCALA[g]


def clases(m: Mundo, acorde: str) -> set:
    return {nota(m, g) % 12 for g in ACORDES[acorde]}


def acompana(m: Mundo, acorde: str) -> list[int]:
    """Cinco notas del acorde de grave a agudo: bajo, quinta, octava, tercera y quinta de arriba."""
    r, t, q = ACORDES[acorde]
    b = r if r < 5 else r - 7
    t, q = t - r + b, q - r + b
    v = [b, q, b + 7, t + 7, q + 7]
    if nota(m, b) > 50:                      # un bajo muy agudo suena flaco
        v[0] = b - 7
    return [nota(m, g) for g in v]


def estructura(m: Mundo, cuerpo: float, dur_cierre: float) -> tuple[list, float]:
    """[(inicio, acorde, energía 0-3, melodía)] y segundos por compás. El cierre lleva cuatro acordes y descansa en la tónica."""
    n = max(3, round(cuerpo / m.compas))
    c, out = cuerpo / n, []
    for i in range(n):
        e = 0 if i == 0 else 1 if i < n * .4 else 2 if i < n * .85 else 1
        k = i % len(m.acordes)
        mel = [] if i < min(m.calla, n // 3) else m.melodia[k]
        if i >= len(m.acordes) and (i // len(m.acordes)) % 2 and k in (1, 5):       # la segunda vuelta respira
            mel = mel[:1]
        out.append((i * c, m.acordes[k], e, mel))
    paso = min(dur_cierre / 3.75, 3.65)
    for j, (a, mel) in enumerate([("VI", [(0, 2, 2), (2, 0, 1)]), ("III", [(0, 4, 2)]), ("iv", [(0, 3, 2), (2, 2, 1)]), ("i", [(0, 0, 3)])]):
        out.append((cuerpo + j * paso, a, [2, 1, 1, 0][j], mel))
    return out, c


def guitarra(f: float, dur: float, vel: float, rng) -> np.ndarray:
    """Cuerda de nailon pulsada (cuerda que se apaga sola) con la caja de madera resonando."""
    from scipy.signal import lfilter, butter, sosfilt
    n, p = int(dur * SR), SR / f - .5
    k, fr = int(p), p - int(p)
    x = np.zeros(n)
    x[:k] = np.convolve(rng.uniform(-1, 1, k), np.hanning(9 + int(16 * (1 - vel))), "same")
    x -= np.pad(x, (int(k * .17), 0))[:n] * .8                          # la uña pulsa cerca de la boca
    g = .9988 ** (110 / f) * .997
    a = np.zeros(k + 3)
    a[0] = 1
    a[k:k + 3] = -g * np.convolve([1 - fr, fr], [.5, .5])
    y = lfilter([1], a, x)
    caja = sum(sosfilt(butter(1, [q * .85, q * 1.18], btype="band", fs=SR, output="sos"), y) * w for q, w in ((104, .7), (205, .6), (410, .3)))
    y = (y + caja) * np.minimum(1, np.arange(n)[::-1] / (.12 * SR))
    return y / (np.abs(y).max() + 1e-9) * vel


def cinta_vieja(x: np.ndarray, cuanto: float) -> np.ndarray:
    """El vaivén de afinación y los bordes gastados de un casete."""
    if cuanto <= 0:
        return x
    n = len(x)
    t = np.arange(n) / SR
    d = cuanto * SR * (.0011 * np.sin(2 * np.pi * .55 * t) + .00045 * np.sin(2 * np.pi * 1.37 * t + 1) + .00005 * np.sin(2 * np.pi * 6.3 * t))
    p = np.clip(np.arange(n) + d, 0, n - 1)
    return np.stack([np.interp(p, np.arange(n), x[:, c]) for c in range(x.shape[1])], 1)


def partitura(m: Mundo, dur: float, t0: float, cuerpo: float, semilla: int = 0) -> dict:
    """Notas por instrumento: {"piano": [...], "guitarra": [...], "chelo": [...]} como (segundo, MIDI, fuerza, duración), y los compases."""
    r = random.Random(semilla)
    comp, c = estructura(m, cuerpo, dur - t0 - cuerpo)
    b, s = c / m.tiempos, {"piano": [], "guitarra": [], "chelo": []}
    for i, (t, a, e, mel) in enumerate(comp):
        t, q, v, ult = t + t0, acompana(m, a), [36, 42, 48, 52][e], i == len(comp) - 1
        if ult:
            for j, p in enumerate([q[0], q[1], q[2], q[3], nota(m, 8) + 12]):      # termina abierto, con la segunda arriba
                s["piano"].append((t + j * .13, p, 42 - 2 * j, 3.4))
            continue
        for p, k, d in (m.patron if e or m.mano == "guitarra" else [x for x in m.patron if x[0] in (0, m.tiempos // 2)]):
            s[m.mano].append((t + p * b + r.uniform(-.010, .013), q[k], v + d + r.randint(-3, 3), max(1.4, 2 * b)))
        if m.mano == "guitarra" and e:
            s["piano"].append((t, q[0], v - 10, 3.0))
        for p, g, d in mel:
            n = nota(m, g) + 12 * m.octava
            if m.canta in ("piano", "los dos"):
                s["piano"].append((t + p * b + r.uniform(-.008, .016), n, v + 13, max(1.2, d * b)))
            if m.canta == "chelo" or (m.canta == "los dos" and e == 2):
                s["chelo"].append((t + p * b - .05, n if n < 67 else n - 12, .8 if m.canta == "chelo" else .45, d * b + .25))
    s["compases"] = [(t + t0, a, e) for t, a, e, _ in comp]
    return s
