"""Música original y efectos para un reel, compuestos a la medida del guion.

La intensidad sigue el arco del reel: entra suave en el gancho, crece en el
desarrollo, llega al punto alto en el cierre y resuelve al final. Todo se
sintetiza aquí (sin derechos de autor de terceros). Si el proyecto tiene pistas
con licencia en `musica/`, se pueden usar en lugar de esta.
"""
from pathlib import Path
import wave

import numpy as np

from . import sintesis as sx
from .sintesis import SR

# Progresiones emotivas (grados en semitonos desde la tónica, acorde = tríada)
TONALIDADES = {
    # nombre: (tónica, progresión [(grado, menor?)])
    "emotiva": ("D", [(9, True), (5, False), (0, False), (7, False)]),   # vi–IV–I–V
    "esperanza": ("C", [(0, False), (7, False), (9, True), (5, False)]),  # I–V–vi–IV
    "intima": ("A", [(0, True), (8, False), (3, False), (10, False)]),    # i–VI–III–VII
}


def _acorde(tonica_hz: float, grado: int, menor: bool, octava: int = 0) -> list[float]:
    raiz = tonica_hz * 2 ** ((grado + 12 * octava) / 12)
    tercera = 3 if menor else 4
    return [raiz, raiz * 2 ** (tercera / 12), raiz * 2 ** (7 / 12)]


def curva_intensidad(duracion: float, partes: list[dict] | None = None) -> callable:
    """Intensidad 0..1 en el tiempo: gancho suave, crecimiento, clímax en el cierre."""
    cierre = duracion * 0.85
    for p in partes or []:
        if "cierre" in p.get("nombre", "").lower():
            cierre = p["inicio_salida"]
    puntos = [(0, 0.35), (min(4, duracion * .1), 0.4), (cierre * 0.6, 0.62),
              (cierre, 0.95), (duracion - 2.5, 1.0), (duracion, 0.55)]
    xs, ys = zip(*sorted(puntos))
    return lambda t: np.interp(t, xs, ys)


def componer(duracion: float, partes=None, estilo: str = "emotiva", bpm: float = 70,
             seed: int = 11) -> np.ndarray:
    """Devuelve audio estéreo float (n, 2) de `duracion` segundos."""
    rng = np.random.default_rng(seed)
    nota_t, prog = TONALIDADES[estilo]
    tonica = sx.hz(nota_t + "3")
    inten = curva_intensidad(duracion, partes)
    n = int((duracion + 3) * SR)
    piano = np.zeros(n)
    colchon = np.zeros(n)
    beat = 60 / bpm
    compas = 4 * beat
    t0 = 0.0
    k = 0
    while t0 < duracion:
        grado, menor = prog[k % len(prog)]
        i = float(inten(t0))
        ultimo = t0 + compas >= duracion
        if ultimo:
            grado, menor = 0, estilo == "intima"
        # Colchón del acorde (sube con la intensidad)
        largo = min(compas + 1.5, duracion + 3 - t0)
        p = sx.pad(_acorde(tonica, grado, menor, -1), largo, brillo=i, rng=rng)
        a = int(t0 * SR)
        colchon[a:a + len(p)] += p[: n - a] * (0.35 + 0.65 * i)
        # Bajo
        bajo = sx.piano(tonica * 2 ** ((grado - 12) / 12), compas * 1.5, vel=0.35 + 0.3 * i, rng=rng)
        piano[a:a + len(bajo)] += bajo[: n - a]
        # Arpegio: más notas cuanto más intensidad
        notas = _acorde(tonica, grado, menor, 1) + [_acorde(tonica, grado, menor, 2)[0]]
        paso = beat if i < 0.55 else beat / 2
        patron = [0, 1, 2, 3, 2, 1, 2, 3]
        j = 0
        t = t0
        while t < t0 + compas - 1e-6 and t < duracion:
            if not ultimo or j == 0:
                f = notas[patron[j % len(patron)]]
                vel = (0.25 + 0.35 * i) * (1.0 if j % 4 == 0 else 0.75) * rng.uniform(0.9, 1.05)
                nota = sx.piano(f, 3.5 if not ultimo else 5.0, vel=vel, rng=rng)
                b = int((t + rng.normal(0, 0.006)) * SR)
                b = max(b, 0)
                piano[b:b + len(nota)] += nota[: n - b]
            j += 1
            t += paso
        t0 += compas
        k += 1
    mezcla = piano * 0.9 + sx.paso_bajo(colchon, 2500) * 0.6
    musica = sx.reverb(mezcla, segundos=3.2, mezcla=0.38)
    # salida: fundido final
    m = musica[: int((duracion + 0.01) * SR)]
    cola = int(min(2.0, duracion / 4) * SR)
    m[-cola:] *= np.linspace(1, 0, cola)[:, None] ** 1.5
    m[: int(0.4 * SR)] *= np.linspace(0, 1, int(0.4 * SR))[:, None]
    return m


def efectos(duracion: float, partes=None, acentos: list[float] = (), golpe_inicio=True) -> np.ndarray:
    """Pista de efectos: golpe en el gancho, brillo en acentos, subida hacia el cierre."""
    n = int((duracion + 3) * SR)
    out = np.zeros(n)

    def poner(x, t, g=1.0):
        a = max(int(t * SR), 0)
        out[a:a + len(x)] += x[: n - a] * g

    if golpe_inicio:
        poner(sx.golpe(), 0.0, 0.9)
    for i, t in enumerate(acentos):
        if t > 0.6:  # el del gancho ya tiene el golpe
            poner(sx.brillo(seed=7 + i, base="E6" if i % 2 else "B5"), t - 0.05, 0.7)
    cierre = next((p["inicio_salida"] for p in partes or [] if "cierre" in p.get("nombre", "").lower()), None)
    if cierre and cierre > 3:
        poner(sx.subida(2.2), cierre - 2.2, 0.55)
        poner(sx.golpe(2.0), cierre, 0.45)
    est = sx.reverb(out, segundos=2.0, mezcla=0.25, seed=8)
    return est[: int((duracion + 0.01) * SR)]


def a_rms(x: np.ndarray, dbfs: float) -> np.ndarray:
    r = np.sqrt(np.mean(x ** 2)) + 1e-12
    return x * (10 ** (dbfs / 20) / r)


def guardar_wav(x: np.ndarray, ruta: Path) -> Path:
    pico = np.abs(x).max()
    if pico > 0.98:
        x = x * (0.98 / pico)
    datos = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(x.shape[1] if x.ndim == 2 else 1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(datos.tobytes())
    return ruta
