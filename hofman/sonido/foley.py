"""Efectos hechos con sonido REAL grabado en las tomas (cuchillo sobre madera, platos), no con sonidos de computador.

Cada efecto son tres capas, como en cine: aire que anuncia, golpe real que cae y un cuerpo grave que casi solo se siente.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .cine import SR, Mezcla, banda


def golpe_real(archivo: str, t: float, dur: float = .32, tono: float = 0.0, agudos: float = 6500) -> np.ndarray:
    """Un golpe de la grabación, desde su ataque exacto. tono = semitonos (negativo: más grande y cálido)."""
    from ..podcast.voz import leer_audio
    x = leer_audio(Path(archivo).expanduser(), SR, 1)[:, 0]
    a = int(max(t - .06, 0) * SR)
    x = x[a: a + int((dur * 2 + .12) * SR)].astype(float)
    if len(x) < SR * .1:
        raise SystemExit(f"{Path(archivo).name} no tiene sonido en {t:.1f} s.")
    x = banda(x, 70, None)
    env = np.convolve(np.abs(x), np.ones(96) / 96, "same")
    pico = int(np.argmax(env[: int(.14 * SR)]))
    ini = pico - int(np.argmax(env[pico::-1] < env[pico] * .06))       # donde de verdad empieza
    x = x[max(ini - 24, 0):]
    f = 2 ** (tono / 12)
    x = np.interp(np.arange(0, len(x) - 1, f), np.arange(len(x)), x)
    x = banda(x, None, agudos)[: int(dur * SR)]
    x *= np.minimum(np.arange(len(x)) / 24, 1) * np.exp(-np.arange(len(x)) / SR * 9) * np.clip((len(x) - np.arange(len(x))) / (.05 * SR), 0, 1)
    return x / (np.abs(x).max() + 1e-9) * .8


def aire(dur: float = .42, desde: float = 350, hasta: float = 3800, seed: int = 0, lado: float = .5) -> np.ndarray:
    """Aire de algo que pasa: ruido rosa cuyo color sube mientras se acerca y cruza de un lado al otro (estéreo)."""
    n, v = int(dur * SR), 1024
    u = np.arange(n) / n
    env = np.where(u < .72, (u / .72) ** 2.6, np.maximum((1 - u) / .28, 0) ** 1.6)
    ven = np.hanning(v)
    sal = []
    for c in (0, 1):
        z = np.random.default_rng(seed * 7 + c).normal(0, 1, n + 2 * v)
        y = np.zeros(n + 2 * v)
        fr = np.fft.rfftfreq(v, 1 / SR)
        for i in range(0, n + v, v // 4):
            p = min(i / n, 1)
            fc = desde * (hasta / desde) ** min(p / .72, 1)
            g = np.exp(-.5 * (np.log2((fr + 20) / fc) / .85) ** 2) / np.sqrt(np.maximum(fr, 60) / 400)
            y[i:i + v] += np.fft.irfft(np.fft.rfft(z[i:i + v] * ven) * g, v) * ven
        sal.append(y[v // 2: v // 2 + n] * env * (1 + lado * (2 * c - 1) * (2 * u - 1)))
    s = np.stack(sal, 1)
    return s / (np.abs(s).max() + 1e-9) * .6


def cuerpo(f: float = 62, dur: float = .3) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    return np.sin(2 * np.pi * np.cumsum(f + 26 * np.exp(-t * 45)) / SR) * np.exp(-t * 15) * np.minimum(t / .004, 1) * .7


def para_animaciones(capas: list[dict], dur: float, muestras: list[tuple[str, float]]) -> np.ndarray:
    """Pista de efectos de las animaciones: uno por elemento, cada uno con un golpe distinto. `cae` = cuándo aterriza."""
    m = Mezcla(dur, 2)
    k = 0
    for c in capas:
        if c["tipo"] in ("Tarjetas", "Pasos", "Comparacion", "Grafico"):
            tiempos = c.get("tiempos") or [c["palabra"]]
            for i, t in enumerate(tiempos):
                cae, pan = t + .02, (-.22, .22)[i % 2]
                a, s = muestras[k % len(muestras)]
                m.poner(aire(.40, seed=k, lado=.5 * (-1) ** i), cae - .29, -21, 0, .12)
                m.poner(golpe_real(a, s, .2, tono=-3 + .7 * (i % 4)), cae, -11, pan, .16)
                m.poner(cuerpo(58 + 3 * (i % 4)), cae, -20, 0, 0)
                k += 1
        else:                                           # palabras, citas, celular…: solo aire y cuerpo, sin golpe
            m.poner(aire(.75, 220, 2200, seed=40 + k, lado=.35), c["inicio"] - .30, -20, 0, .25)
            m.poner(cuerpo(52, .5), c["inicio"] + .24, -21, 0, .1)
    return m.salida(.7)[: int(dur * SR)]
