"""Sincroniza varias cámaras por su audio.

Paso 1: correlación de la "envolvente de ataques" (cada 10 ms) para la posición aproximada.
Paso 2: correlación de la onda real (16 kHz) en un tramo de 20 s para precisión de milisegundos.
"""
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio

SR_ENV = 8000
HOP = 80          # 10 ms
SR_FINO = 16000


def _envolvente(x: np.ndarray) -> np.ndarray:
    x = x.mean(axis=1) if x.ndim > 1 else x
    n = len(x) // HOP
    e = np.log(np.sqrt((x[: n * HOP].reshape(n, HOP) ** 2).mean(axis=1)) + 1e-4)
    d = np.maximum(np.diff(e, prepend=e[0]), 0)  # solo subidas (ataques: palmadas, sílabas)
    return (d - d.mean()) / (d.std() + 1e-9)


def _correlacion(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """c[k] = sum a[n+k] * b[n], con k desde -(len(b)-1) hasta len(a)-1."""
    n = len(a) + len(b) - 1
    t = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(a, t) * np.conj(np.fft.rfft(b, t)), t)
    return np.concatenate([c[-(len(b) - 1):], c[: len(a)]]) if len(b) > 1 else c[: len(a)]


def desfase(referencia: Path, otro: Path, max_s: float = 600) -> dict:
    """Segundos que hay que sumar al tiempo de `otro` para llevarlo al tiempo de `referencia`."""
    ea = _envolvente(leer_audio(referencia, SR_ENV, 1))
    eb = _envolvente(leer_audio(otro, SR_ENV, 1))
    c = _correlacion(ea, eb)
    lags = np.arange(-(len(eb) - 1), len(ea))
    validos = np.abs(lags) <= max_s * 100
    c = np.where(validos, c, -np.inf)
    i = int(np.argmax(c))
    grueso = lags[i] / 100.0
    pico = c[i] / min(len(ea), len(eb))
    ruido = np.std(c[validos])
    confianza = float(c[i] / (ruido * 6 + 1e-9))

    # Afinar: tramo de 20 s con mucha actividad dentro de la zona común
    ini_ref = max(grueso, 0) + 2
    ventana = 20.0
    a = leer_audio(referencia, SR_FINO, 1, desde=ini_ref, duracion=ventana)[:, 0]
    b = leer_audio(otro, SR_FINO, 1, desde=ini_ref - grueso - 0.1, duracion=ventana + 0.2)[:, 0]
    fino = grueso
    if len(a) > SR_FINO and len(b) > SR_FINO:
        cf = _correlacion(b, a)  # posición de a dentro de b
        lags_f = np.arange(-(len(a) - 1), len(b))
        zona = (lags_f >= 0) & (lags_f <= int(0.2 * SR_FINO))
        k = int(np.argmax(np.where(zona, cf, -np.inf)))
        # a empieza en b en el índice lags_f[k] -> tiempo en otro = ini_ref - grueso - 0.1 + lags_f[k]/SR
        t_otro = ini_ref - grueso - 0.1 + lags_f[k] / SR_FINO
        fino = ini_ref - t_otro
    return {"archivo": str(otro), "desfase_s": round(float(fino), 4), "confianza": round(confianza, 2),
            "pico": round(float(pico), 3)}


def sincronizar(referencia: Path, otros: list[Path]) -> list[dict]:
    res = [{"archivo": str(referencia), "desfase_s": 0.0, "confianza": None}]
    for o in otros:
        r = desfase(referencia, o)
        if r["confianza"] < 1.0:
            r["aviso"] = "Sincronía poco segura: ¿grabó audio esta cámara? Usa una palmada al inicio."
        res.append(r)
    return res
