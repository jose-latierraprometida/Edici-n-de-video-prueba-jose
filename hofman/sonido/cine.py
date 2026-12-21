"""Sonido de cine hecho en casa (numpy): golpes de tráiler, metales graves, cuerdas, percusión latina y cocina.

Todo se sintetiza aquí, sin muestras de terceros. Los instrumentos de tono fijo suman armónicos con
su propio apagado (así el «filtro» se abre y se cierra sin artefactos). Cada función devuelve mono
float, con el ataque en 0; `Mezcla` los pone en el tiempo, con paneo y envío a una sala común.
"""
from __future__ import annotations

import numpy as np

from .sintesis import SR, _t, paso_bajo, reverb


class Mezcla:
    """Pistas en el tiempo: `poner(sonido, segundo, volumen dB, paneo -1..1, sala 0..1)`."""

    def __init__(self, dur: float, cola: float = 4.0):
        self.dur, self.n = dur, int((dur + cola) * SR)
        self.seco, self.sala = np.zeros((self.n, 2)), np.zeros((self.n, 2))

    def poner(self, x: np.ndarray, t: float, db: float = 0.0, pan: float = 0.0, sala: float = 0.2):
        a = int(round(t * SR))
        if a < 0:
            x, a = x[-a:], 0
        x = x[: max(self.n - a, 0)]
        if not len(x):
            return self
        if x.ndim == 1:
            ang = (pan + 1) * np.pi / 4
            x = x[:, None] * np.array([np.cos(ang), np.sin(ang)]) * 2 ** .5
        g = 10 ** (db / 20)
        self.seco[a:a + len(x)] += x * g
        self.sala[a:a + len(x)] += x * g * sala
        return self

    def salida(self, segundos: float = 2.6) -> np.ndarray:
        mojado = np.stack([reverb(self.sala[:, c], segundos, 1.0, seed=3 + c)[:, c] for c in (0, 1)], 1)
        return self.seco + mojado


def banda(x: np.ndarray, a: float | None, b: float | None, orden: int = 2) -> np.ndarray:
    from scipy.signal import butter, sosfilt
    if a and b:
        s = butter(orden, [a, min(b, SR * .49)], btype="band", fs=SR, output="sos")
    else:
        s = butter(orden, a or b, btype="high" if a else "low", fs=SR, output="sos")
    return sosfilt(s, x, axis=0)


def saturar(x: np.ndarray, fuerza: float = 2.0) -> np.ndarray:
    return np.tanh(x * fuerza) / np.tanh(fuerza)


def _armonicos(f: float, t: np.ndarray, corte, n: int, voces=(0,), rng=None, pend: float = 1.0) -> np.ndarray:
    """Sierra por suma de armónicos; `corte` (Hz, número o curva) hace de filtro que se mueve."""
    rng = rng or np.random.default_rng(0)
    s = np.zeros_like(t)
    for cents in voces:
        ff = f * 2 ** (cents / 1200)
        for k in range(1, n + 1):
            fk = ff * k
            if fk > 15000:
                break
            s += np.sin(2 * np.pi * fk * t + rng.uniform(0, 6.28)) / k ** pend / (1 + (fk / corte) ** 4)
    return s / len(voces)


# ---------------------------------------------------------------- tráiler

def metales(f: float = 36.71, dur: float = 3.4, brillo: float = 1.0, seed: int = 0) -> np.ndarray:
    """El «BRAAM»: metales graves a todo pulmón que se abren y se cierran."""
    t, rng = _t(dur), np.random.default_rng(seed)
    abre = 180 + 2400 * brillo * np.minimum(t / 0.09, 1) * np.exp(-t * 1.15)
    s = sum(g * _armonicos(f * r, t, abre, 34, (-13, -5, 4, 11), rng) for r, g in ((1, 1), (2, .8), (3, .35), (4, .4)))
    env = np.minimum(t / 0.03, 1) * np.exp(-t * 0.75) * np.clip((dur - t) / 0.7, 0, 1)
    return saturar(s * env * 0.8, 1.8) * 0.75


def impacto(dur: float = 3.2, seed: int = 0) -> np.ndarray:
    """Golpe de tráiler: caída subgrave, cuerpo, chasquido y polvo."""
    t, rng = _t(dur), np.random.default_rng(seed)
    f = 34 + 95 * np.exp(-t * 16)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.9)
    ruido = rng.normal(0, 1, len(t))
    cuerpo = banda(ruido, 60, 420) * np.exp(-t * 9) * 1.3
    chas = banda(ruido, 1800, 7500) * np.exp(-t * 38) * .5
    polvo = banda(ruido, 300, 2400) * np.exp(-t * 3.2) * .10
    return saturar(sub * 1.1 + cuerpo + chas + polvo, 1.5) * np.minimum(t / .0015, 1) * np.clip((dur - t) / .4, 0, 1)


def tambor(f: float = 62, dur: float = 1.1, fuerza: float = 1.0, seed: int = 0) -> np.ndarray:
    """Tambor grande de cine (tipo taiko)."""
    t, rng = _t(dur), np.random.default_rng(seed)
    ff = f * (1 + .75 * np.exp(-t * 34))
    s = np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-t * 6.5) + .35 * np.sin(2 * np.pi * np.cumsum(ff * 1.59) / SR) * np.exp(-t * 11)
    piel = banda(rng.normal(0, 1, len(t)), 180, 1900) * np.exp(-t * 48) * .8
    return saturar(s + piel * fuerza, 1.4) * np.minimum(t / .001, 1)


def latido(sep: float = 0.27) -> np.ndarray:
    """Corazón: dos golpes sordos."""
    t = _t(1.0)
    g = lambda f0, d: np.sin(2 * np.pi * np.cumsum(f0 + 38 * np.exp(-t * 30)) / SR) * np.exp(-t * d) * np.minimum(t / .004, 1)
    a, b = g(46, 11), g(52, 14) * .7
    k = int(sep * SR)
    s = a.copy()
    s[k:] += b[: len(b) - k]
    return s


def tic(seed: int = 0, f: float = 5200) -> np.ndarray:
    t, rng = _t(.09), np.random.default_rng(seed)
    return banda(rng.normal(0, 1, len(t)), f * .7, f * 1.6) * np.exp(-t * 95) * .8 + np.sin(2 * np.pi * f * .5 * t) * np.exp(-t * 160) * .4


def cuerda_corta(f: float, dur: float = .32, vel: float = .7, seed: int = 0) -> np.ndarray:
    """Violonchelos en ostinato (arco corto)."""
    t, rng = _t(dur), np.random.default_rng(seed)
    s = _armonicos(f, t, 700 + 3200 * vel * np.exp(-t * 7), 26, (-9, 0, 8), rng)
    arco = banda(rng.normal(0, 1, len(t)), 1500, 6000) * np.exp(-t * 34) * .07
    return (s * np.minimum(t / .012, 1) * np.exp(-t * 7.5) + arco) * np.clip((dur - t) / .04, 0, 1) * vel * .6


def cuerdas(fs: list[float], dur: float, brillo: float = .5, sube: float = .6, seed: int = 0) -> np.ndarray:
    """Sección de cuerdas sostenida, con vibrato y arco que crece."""
    t, rng = _t(dur), np.random.default_rng(seed)
    s = np.zeros_like(t)
    for f in fs:
        vib = 1 + .0025 * np.sin(2 * np.pi * rng.uniform(4.6, 5.6) * t + rng.uniform(0, 6)) * np.minimum(t / .8, 1)
        for c in (-7, 6):
            fase = 2 * np.pi * np.cumsum(f * 2 ** (c / 1200) * vib) / SR
            for k in range(1, 15):
                if f * k > 9000:
                    break
                s += np.sin(k * fase + rng.uniform(0, 6)) / k ** 1.15 / (1 + (f * k / (900 + 3200 * brillo)) ** 3)
    env = np.minimum(t / max(sube, .01), 1) ** 1.3 * np.clip((dur - t) / min(.9, dur / 3), 0, 1)
    return s * env / (2 * len(fs)) * .8


def subida(dur: float = 2.4, seed: int = 9, corta: bool = True) -> np.ndarray:
    """Tensión que crece y se corta en seco: ruido que se abre + tonos que suben."""
    t, rng = _t(dur), np.random.default_rng(seed)
    p = t / dur
    ruido = rng.normal(0, 1, len(t))
    bandas = [(200, 900, .0), (900, 3000, .3), (3000, 9000, .6)]
    r = sum(banda(ruido, a, b) * np.clip((p - i) / (1 - i), 0, 1) ** 2 for a, b, i in bandas)
    tono = sum(np.sin(2 * np.pi * np.cumsum(f * 2 ** (p * 1.0)) / SR) for f in (110, 164.8, 220, 331)) * p ** 2 * .16
    trem = 1 - .45 * (.5 + .5 * np.sin(2 * np.pi * np.cumsum(5 + 11 * p) / SR)) * p
    return (r * .42 + tono) * p ** 1.4 * trem * (np.clip((dur - t) / .012, 0, 1) if corta else 1)


def paso(dur: float = .5, seed: int = 0, grave: bool = False) -> np.ndarray:
    """Aire de un corte rápido (whoosh corto)."""
    t, rng = _t(dur), np.random.default_rng(seed)
    e = np.exp(-((t / dur - .55) / .2) ** 2)
    x = rng.normal(0, 1, len(t))
    return (banda(x, 140, 900) * 1.2 if grave else banda(x, 500, 5200)) * e * .5


# ---------------------------------------------------------------- fiesta latina

def bajo(f: float, dur: float = .5, vel: float = .8) -> np.ndarray:
    t = _t(dur)
    s = sum(np.sin(2 * np.pi * f * k * t) * a * np.exp(-t * (2 + 2.3 * k)) for k, a in ((1, 1), (2, .55), (3, .28), (4, .14), (5, .08)))
    return saturar(s * vel, 1.3) * np.minimum(t / .004, 1) * np.clip((dur - t) / .03, 0, 1) * .8


def conga(f: float = 210, tipo: str = "abierta", seed: int = 0) -> np.ndarray:
    t, rng = _t(.45), np.random.default_rng(seed)
    d = {"abierta": 11, "tapada": 34, "quemado": 46}[tipo]
    s = np.sin(2 * np.pi * np.cumsum(f * (1 + .12 * np.exp(-t * 60))) / SR) * np.exp(-t * d)
    s += .3 * np.sin(2 * np.pi * f * 1.51 * t) * np.exp(-t * d * 1.7)
    r = banda(rng.normal(0, 1, len(t)), 900, 5200) * np.exp(-t * (130 if tipo != "quemado" else 60))
    return s + r * (.35 if tipo != "quemado" else 1.1)


def maraca(seed: int = 0, dur: float = .085) -> np.ndarray:
    t, rng = _t(dur), np.random.default_rng(seed)
    return banda(rng.normal(0, 1, len(t)), 5200, 13000) * np.sin(np.pi * np.minimum(t / dur, 1)) ** 1.5 * .55


def clave(f: float = 2450) -> np.ndarray:
    t = _t(.16)
    return (np.sin(2 * np.pi * f * t) + .3 * np.sin(2 * np.pi * f * 2.71 * t)) * np.exp(-t * 42) * .6


def palmas(seed: int = 0) -> np.ndarray:
    t, rng = _t(.28), np.random.default_rng(seed)
    e = sum(np.where(t >= d, np.exp(-np.maximum(t - d, 0) * k), 0) for d, k in ((0, 220), (.011, 220), (.022, 200), (.031, 26)))
    return banda(rng.normal(0, 1, len(t)), 850, 3400) * e * .55


def marimba(f: float, vel: float = .7) -> np.ndarray:
    t = _t(.9)
    return (np.sin(2 * np.pi * f * t) * np.exp(-t * 6) + .28 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 17)
            + .12 * np.sin(2 * np.pi * f * 9.6 * t) * np.exp(-t * 45)) * np.minimum(t / .001, 1) * vel * .7


def trompeta(fs: list[float], dur: float = .3, vel: float = .8, seed: int = 0) -> np.ndarray:
    """Golpe de metales (varias notas juntas)."""
    t, rng = _t(dur), np.random.default_rng(seed)
    corte = 500 + 4200 * vel * np.minimum(t / .035, 1) * np.exp(-t * 3)
    s = sum(_armonicos(f, t, corte, 18, (-6, 5), rng, .9) for f in fs) / len(fs)
    return saturar(s * np.minimum(t / .018, 1) * np.clip((dur - t) / .05, 0, 1), 1.4) * vel * .7


# ---------------------------------------------------------------- cocina

def chisporroteo(dur: float = 3.0, seed: int = 0) -> np.ndarray:
    """Aceite caliente: siseo que respira y gotas que saltan."""
    t, rng = _t(dur), np.random.default_rng(seed)
    s = banda(rng.normal(0, 1, len(t)), 3200, 14000) * (.10 + .05 * paso_bajo(rng.normal(0, 1, len(t)), 6) * 60)
    for a in np.sort(rng.uniform(0, dur, int(dur * 75))):
        i, m = int(a * SR), int(rng.uniform(.0008, .006) * SR)
        x = rng.normal(0, 1, m) * np.exp(-np.arange(m) / (m * .25)) * rng.pareto(2.4) * .22
        s[i:i + m] += x[: len(s) - i]
    return banda(np.clip(s, -1.2, 1.2), 900, None) * np.minimum(t / .05, 1) * np.clip((dur - t) / .35, 0, 1)


def hervor(dur: float = 3.0, seed: int = 0) -> np.ndarray:
    """Burbujas de olla."""
    t, rng = _t(dur), np.random.default_rng(seed)
    s = np.zeros_like(t)
    for a in rng.uniform(0, max(dur - .1, .1), int(dur * 26)):
        i, d = int(a * SR), rng.uniform(.02, .07)
        u = _t(d)
        f = rng.uniform(260, 900)
        x = np.sin(2 * np.pi * np.cumsum(f * (1 + 1.1 * u / d)) / SR) * np.sin(np.pi * u / d) * rng.uniform(.1, .5)
        s[i:i + len(x)] += x[: len(s) - i]
    return s * np.minimum(t / .2, 1) * np.clip((dur - t) / .3, 0, 1)


def _metal(parciales, dur, seed=0):
    t, rng = _t(dur), np.random.default_rng(seed)
    return sum(a * np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.exp(-t * d) for f, a, d in parciales)


def olla(seed: int = 0) -> np.ndarray:
    """Tapa sobre la olla."""
    s = _metal([(412, .5, 6), (873, .7, 5), (1391, .5, 7), (2217, .4, 9), (3460, .3, 13), (5120, .2, 18)], 1.1, seed)
    r = np.random.default_rng(seed).normal(0, 1, len(s)) * np.exp(-_t(1.1)[: len(s)] * 150)
    return (s + banda(r, 700, 6000) * .8) * .4


def copa(seed: int = 0) -> np.ndarray:
    """Brindis: dos copas."""
    a = _metal([(2093, .6, 2.6), (3951, .35, 3.6), (5820, .25, 5), (8210, .15, 8)], 1.8, seed)
    b = _metal([(2349, .5, 2.8), (4410, .3, 4), (6480, .2, 6)], 1.8, seed + 1)
    k = int(.035 * SR)
    a[k:] += b[:-k]
    return a * .3


def filo(seed: int = 0, dur: float = .7) -> np.ndarray:
    """Cuchillo que sale: «shing»."""
    t = _t(dur)
    s = _metal([(3120, .3, 5), (4370, .35, 5), (6240, .3, 6), (8900, .2, 7), (11300, .12, 9)], dur, seed)
    r = banda(np.random.default_rng(seed).normal(0, 1, len(t)), 3500, 14000) * np.exp(-((t - .05) / .05) ** 2)
    return (s * np.minimum(t / .05, 1) + r * .7) * .3


def llama(dur: float = 1.6, seed: int = 0) -> np.ndarray:
    """Fogón de gas: chispa y llamarada."""
    t, rng = _t(dur), np.random.default_rng(seed)
    x = rng.normal(0, 1, len(t))
    e = np.where(t > .16, np.exp(-np.maximum(t - .16, 0) * 3.5) * np.minimum(np.maximum(t - .16, 0) / .05, 1), 0)
    chispa = sum(np.exp(-np.abs(t - d) * 900) for d in (.02, .09, .15)) * banda(x, 2500, 9000)
    return banda(x, 70, 620) * e * 1.5 + banda(x, 700, 3000) * e * .15 + chispa * .5


def vino(dur: float = 1.8, seed: int = 0) -> np.ndarray:
    """Vino que cae en la copa: el tono sube mientras se llena."""
    t, rng = _t(dur), np.random.default_rng(seed)
    s = np.zeros_like(t)
    for a in np.sort(rng.uniform(0, dur - .06, int(dur * 85))):
        i, d = int(a * SR), rng.uniform(.012, .04)
        u, f = _t(d), (420 + 700 * a / dur) * rng.uniform(.75, 1.4)
        x = np.sin(2 * np.pi * np.cumsum(f * (1 + .6 * u / d)) / SR) * np.sin(np.pi * u / d) * rng.uniform(.1, .45)
        s[i:i + len(x)] += x[: len(s) - i]
    return (s + banda(rng.normal(0, 1, len(t)), 700, 4500) * .05) * np.minimum(t / .08, 1) * np.clip((dur - t) / .2, 0, 1)
