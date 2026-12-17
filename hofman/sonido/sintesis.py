"""Síntesis básica (numpy): notas, piano suave, colchón (pad), reverberación y efectos."""
import numpy as np

SR = 48000
NOTAS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
         "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def hz(nota: str) -> float:
    """'A4' -> 440."""
    nombre, octava = nota[:-1], int(nota[-1])
    n = NOTAS[nombre] + 12 * (octava + 1)
    return 440.0 * 2 ** ((n - 69) / 12)


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def piano(f: float, dur: float, vel: float = 0.6, rng=None) -> np.ndarray:
    """Piano suave: parciales que se apagan, ataque corto con martillo de fieltro."""
    t = _t(dur)
    rng = rng or np.random.default_rng(0)
    s = np.zeros_like(t)
    for k, amp in enumerate([1, .45, .22, .12, .07, .04], start=1):
        inarm = 1 + 0.0004 * k * k  # leve inarmonicidad de cuerda
        decae = np.exp(-t * (0.9 + 0.55 * k) / max(vel, .2))
        s += amp * np.sin(2 * np.pi * f * k * inarm * t + rng.uniform(0, 6.28)) * decae
    ataque = np.minimum(t / 0.006, 1)
    martillo = rng.normal(0, 1, len(t)) * np.exp(-t * 90) * 0.03
    return (s * ataque + martillo) * vel * 0.25


def pad(frecs: list[float], dur: float, brillo: float = 0.5, rng=None) -> np.ndarray:
    """Colchón cálido: ondas desafinadas apenas, filtradas, con entrada y salida lentas."""
    t = _t(dur)
    rng = rng or np.random.default_rng(1)
    s = np.zeros_like(t)
    for f in frecs:
        for d in (-0.07, 0.0, 0.06):
            fase = rng.uniform(0, 6.28)
            ff = f * 2 ** (d / 12)
            # triángulo suave (pocos armónicos) = calidez
            onda = sum(((-1) ** j) / (2 * j + 1) ** 2 * np.sin(2 * np.pi * ff * (2 * j + 1) * t + fase)
                       for j in range(4 if brillo > .5 else 2))
            s += onda
    env = np.minimum(t / min(1.8, dur / 2), 1) * np.minimum((dur - t) / min(1.8, dur / 2), 1)
    trem = 1 + 0.06 * np.sin(2 * np.pi * 0.18 * t)
    return s * env * trem / (3 * max(len(frecs), 1)) * 0.5


def paso_bajo(x: np.ndarray, corte: float) -> np.ndarray:
    """Filtro de un polo (suaviza agudos)."""
    from scipy.signal import lfilter
    a = np.exp(-2 * np.pi * corte / SR)
    return lfilter([1 - a], [1, -a], x, axis=0)


def reverb(x: np.ndarray, segundos: float = 2.8, mezcla: float = 0.35, seed: int = 3) -> np.ndarray:
    """Reverberación por convolución con una cola de ruido que decae (sala grande, cálida)."""
    from scipy.signal import fftconvolve, lfilter
    rng = np.random.default_rng(seed)
    n = int(segundos * SR)
    t = np.arange(n) / SR
    cola = rng.normal(0, 1, (n, 2)) * np.exp(-t * 6.9 / segundos)[:, None]
    a = np.exp(-2 * np.pi * 5000 / SR)
    cola = lfilter([1 - a], [1, -a], cola, axis=0)
    cola[: int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))[:, None]
    cola /= np.sqrt((cola ** 2).sum(0, keepdims=True))
    mono = x if x.ndim == 1 else x.mean(1)
    mojado = np.stack([fftconvolve(mono, cola[:, c])[: len(mono)] for c in (0, 1)], 1)
    seco = np.stack([mono, mono], 1) if x.ndim == 1 else x
    return seco * (1 - mezcla) + mojado * mezcla * 1.6


# ---------- Efectos de sonido ----------

def whoosh(dur: float = 1.2, subida: bool = True, seed: int = 5) -> np.ndarray:
    """Ruido filtrado que barre en frecuencia (transición)."""
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(seed)
    t = _t(dur)
    ruido = rng.normal(0, 1, len(t))
    out = np.zeros_like(t)
    pasos = 24
    for i in range(pasos):
        a, b = int(i * len(t) / pasos), int((i + 1) * len(t) / pasos)
        p = i / (pasos - 1)
        fc = 300 * (12 ** (p if subida else 1 - p))
        sos = butter(2, [fc * 0.7, min(fc * 1.6, SR / 2 - 100)], btype="band", fs=SR, output="sos")
        out[a:b] = sosfilt(sos, ruido[max(0, a - 2000):b])[-(b - a):]
    env = np.sin(np.pi * t / dur) ** 2
    return out * env * 0.5


def golpe(dur: float = 2.5) -> np.ndarray:
    """Golpe grave cinematográfico (impacto suave tipo latido)."""
    t = _t(dur)
    f = 55 * np.exp(-t * 3) + 38
    fase = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(fase) * np.exp(-t * 2.2) * np.minimum(t / 0.004, 1) * 0.9


def brillo(dur: float = 2.2, base: str = "E6", seed: int = 7) -> np.ndarray:
    """Destello de campanitas (para palabras de acento)."""
    rng = np.random.default_rng(seed)
    t = _t(dur)
    s = np.zeros_like(t)
    f0 = hz(base)
    for k, r in enumerate([1, 1.5, 2, 2.5, 3]):
        ini = int(k * 0.045 * SR)
        tt = t[: len(t) - ini]
        s[ini:] += np.sin(2 * np.pi * f0 * r * tt + rng.uniform(0, 6)) * np.exp(-tt * 3.2) * (0.5 / (k + 1))
    return s * 0.35


def subida(dur: float = 2.0) -> np.ndarray:
    """Riser: ruido y tono que crecen hacia un momento clave."""
    t = _t(dur)
    w = whoosh(dur, True, seed=9) * (t / dur)
    tono = np.sin(2 * np.pi * np.cumsum(200 + 600 * (t / dur) ** 2) / SR) * (t / dur) ** 3 * 0.12
    return w + tono
