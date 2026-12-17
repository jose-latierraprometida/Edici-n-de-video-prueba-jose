"""Quién habla en cada momento, usando las dos pistas de micrófono (izquierda y derecha)."""
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio

PASO = 0.1  # segundos


def actividad(ruta: Path, dominancia_db: float = 6, sobre_ruido_db: float = 12) -> dict:
    x = leer_audio(ruta, 16000, 2)
    n_v = int(16000 * PASO)
    n = len(x) // n_v
    rms = np.sqrt((x[: n * n_v].reshape(n, n_v, 2) ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-9)
    ruido = np.percentile(db, 10, axis=0)
    activo = db > (ruido + sobre_ruido_db)
    dif = db[:, 0] - db[:, 1]
    estado = np.full(n, "silencio", dtype=object)
    estado[activo[:, 0] & (dif > dominancia_db)] = "izquierdo"
    estado[activo[:, 1] & (dif < -dominancia_db)] = "derecho"
    ambos = activo[:, 0] & activo[:, 1] & (np.abs(dif) <= dominancia_db)
    estado[ambos] = "ambos"
    # suavizado: moda en ventana de 0,5 s
    k = 2
    suav = estado.copy()
    for i in range(n):
        v, c = np.unique(estado[max(0, i - k): i + k + 1], return_counts=True)
        suav[i] = v[np.argmax(c)]
    return {"paso_s": PASO, "estados": suav.tolist(), "ruido_db": ruido.round(1).tolist()}


def tramos(estados: list[str], paso: float = PASO) -> list[dict]:
    out = []
    for i, e in enumerate(estados):
        if out and out[-1]["estado"] == e:
            out[-1]["fin"] = round((i + 1) * paso, 3)
        else:
            out.append({"estado": e, "inicio": round(i * paso, 3), "fin": round((i + 1) * paso, 3)})
    return out
