"""Sonido suave de lápiz sobre papel: un trazo o dos por letra, hechos con una grabación real de roce de papel."""
import numpy as np

from .cine import SR, banda


def trazos(textos: list[tuple], dur: float, roce: np.ndarray, seed: int = 0) -> np.ndarray:
    """textos: (texto, inicio, fin, fuerza). Cada letra raspa cuando se escribe y suena donde está en el renglón. Estéreo, pico 1."""
    rng = np.random.default_rng(seed)
    base = banda(np.asarray(roce, float), 700, 5200)
    base /= np.sqrt((base ** 2).mean()) + 1e-9
    y = np.zeros((int(dur * SR), 2))
    for texto, a, b, fuerza in textos:
        paso = (b - a) / max(len(texto), 1)
        for i, letra in enumerate(texto):
            if letra == " ":
                continue
            for k in range(1 if letra in "IL-—" else 2):
                d = paso * rng.uniform(.5, .8)
                n = max(int(d * SR), 480)
                f = rng.uniform(.62, .92)                       # más lento = más suave y cercano
                largo = int(n * f) + 2
                p = rng.integers(0, max(len(base) - largo, 1))
                x = np.interp(np.arange(n) * f, np.arange(largo), base[p:p + largo])
                u = np.arange(n) / n
                x = x * np.sin(np.pi * u ** .7) ** 1.6 * (1 + .35 * np.sin(2 * np.pi * rng.uniform(1.5, 3) * u)) * rng.uniform(.55, 1) * fuerza
                j = int((a + i * paso + k * paso * .42 + rng.uniform(-.008, .008)) * SR)
                x = x[:max(0, len(y) - j)]
                lado = .5 * (2 * (i + .5) / len(texto) - 1)
                y[j:j + len(x)] += np.stack([x * (1 - lado), x * (1 + lado)], 1)
    return y / (np.abs(y).max() + 1e-9)
