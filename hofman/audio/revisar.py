"""Revisión técnica del audio: canales, niveles, saturación, ruido y si cada micrófono va en su pista."""
import subprocess
from pathlib import Path

import numpy as np

from ..medios import requiere, resumen

VENTANA_S = 0.05


def _db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def revisar(video: Path, pista: int = 0) -> dict:
    requiere("ffmpeg")
    info = resumen(video)
    if not info["audio"]:
        return {"archivo": str(video), "error": "El archivo no tiene audio."}
    a = info["audio"][pista]
    canales, sr = a["canales"], a["muestreo_hz"]
    proc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(video), "-map", f"0:a:{pista}",
         "-f", "f32le", "-acodec", "pcm_f32le", "-"],
        stdout=subprocess.PIPE)
    n_vent = int(sr * VENTANA_S)
    bloque = n_vent * canales * 4 * 200
    pico = np.zeros(canales)
    recortes = np.zeros(canales)
    rms_vent = [[] for _ in range(canales)]
    sxy = sxx = syy = 0.0
    total = 0
    resto = b""
    while True:
        datos = proc.stdout.read(bloque)
        if not datos:
            break
        datos = resto + datos
        util = len(datos) // (canales * 4 * n_vent) * (canales * 4 * n_vent)
        resto = datos[util:]
        x = np.frombuffer(datos[:util], dtype=np.float32).reshape(-1, canales).astype(np.float64)
        if not len(x):
            continue
        total += len(x)
        pico = np.maximum(pico, np.abs(x).max(axis=0))
        recortes += (np.abs(x) >= 0.98).sum(axis=0)
        v = x.reshape(-1, n_vent, canales)
        r = np.sqrt((v ** 2).mean(axis=1))
        for c in range(canales):
            rms_vent[c].extend(r[:, c].tolist())
        if canales >= 2:
            sxy += float((x[:, 0] * x[:, 1]).sum())
            sxx += float((x[:, 0] ** 2).sum())
            syy += float((x[:, 1] ** 2).sum())
    proc.wait()

    nombres = ["izquierdo", "derecho"] if canales == 2 else [f"canal {i + 1}" for i in range(canales)]
    por_canal = []
    for c in range(canales):
        r = np.array(rms_vent[c])
        voz = r[r > np.percentile(r, 70)] if len(r) else r
        por_canal.append({
            "canal": nombres[c],
            "pico_dbfs": round(float(_db(pico[c])), 1),
            "voz_rms_dbfs": round(float(_db(np.sqrt((voz ** 2).mean()))), 1) if len(voz) else None,
            "ruido_fondo_dbfs": round(float(_db(np.percentile(r, 10))), 1) if len(r) else None,
            "muestras_saturadas": int(recortes[c]),
        })
    r = {"archivo": str(video), "duracion_s": round(total / sr, 1), "canales": canales,
         "muestreo_hz": sr, "por_canal": por_canal, "diagnostico": []}
    diag = r["diagnostico"]

    if canales == 1:
        diag.append("MONO: las dos voces quedaron mezcladas en una pista. Pon el receptor DJI en modo estéreo.")
    elif canales >= 2:
        corr = sxy / np.sqrt(sxx * syy) if sxx and syy else 0.0
        L, R = np.array(rms_vent[0]), np.array(rms_vent[1])
        dif = _db(L) - _db(R)
        activas = (L > np.percentile(L, 60)) | (R > np.percentile(R, 60))
        dom_l = float(((dif > 6) & activas).mean()) if len(dif) else 0
        dom_r = float(((dif < -6) & activas).mean()) if len(dif) else 0
        r["correlacion_LR"] = round(float(corr), 3)
        r["tiempo_domina_izq"] = round(dom_l, 2)
        r["tiempo_domina_der"] = round(dom_r, 2)
        if corr > 0.97 and abs(por_canal[0]["pico_dbfs"] - por_canal[1]["pico_dbfs"]) < 1:
            diag.append("PISTAS DUPLICADAS: izquierdo y derecho son iguales (mono copiado a estéreo). "
                        "Activa el modo estéreo en DJI Mimo y entrada estéreo en la app de cámara.")
        elif dom_l > 0.05 and dom_r > 0.05:
            diag.append("BIEN: cada micrófono va en su propia pista (se distingue quién habla).")
        else:
            diag.append("DUDOSO: los canales son distintos, pero casi siempre domina uno. "
                        "¿Hablaron las dos personas? Revisa que ambos transmisores estén encendidos.")

    for c in por_canal:
        n = c["canal"]
        if c["muestras_saturadas"] > 0 or c["pico_dbfs"] > -1:
            diag.append(f"{n}: SATURA (pico {c['pico_dbfs']} dBFS). Baja la ganancia un paso.")
        elif c["pico_dbfs"] < -20:
            diag.append(f"{n}: muy bajo (pico {c['pico_dbfs']} dBFS). Sube la ganancia.")
        elif c["pico_dbfs"] > -6:
            diag.append(f"{n}: picos altos ({c['pico_dbfs']} dBFS), sin saturar. Bien, aunque sin margen.")
        else:
            diag.append(f"{n}: nivel bueno (pico {c['pico_dbfs']} dBFS).")
        if c["ruido_fondo_dbfs"] is not None and c["ruido_fondo_dbfs"] > -50:
            diag.append(f"{n}: ruido de fondo alto ({c['ruido_fondo_dbfs']} dBFS). Revisa ventiladores, aire o calle.")
    return r
