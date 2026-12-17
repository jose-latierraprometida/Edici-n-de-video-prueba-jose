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
    corr_vent = []
    tiempos_recorte = [[] for _ in range(canales)]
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
        rec = np.abs(x) >= 0.98
        recortes += rec.sum(axis=0)
        for c in range(canales):
            tiempos_recorte[c].extend(((np.where(rec[:, c])[0] + total - len(x)) / sr).tolist())
        v = x.reshape(-1, n_vent, canales)
        r = np.sqrt((v ** 2).mean(axis=1))
        for c in range(canales):
            rms_vent[c].extend(r[:, c].tolist())
        if canales >= 2:
            a, b = v[:, :, 0], v[:, :, 1]
            num = (a * b).sum(axis=1)
            den = np.sqrt((a ** 2).sum(axis=1) * (b ** 2).sum(axis=1))
            corr_vent.extend(np.where(den > 0, num / np.maximum(den, 1e-12), 0).tolist())
            sxy += float((x[:, 0] * x[:, 1]).sum())
            sxx += float((x[:, 0] ** 2).sum())
            syy += float((x[:, 1] ** 2).sum())
    proc.wait()

    nombres = ["izquierdo", "derecho"] if canales == 2 else [f"canal {i + 1}" for i in range(canales)]
    por_canal = []
    for c in range(canales):
        r = np.array(rms_vent[c])
        # Ventanas con voz de ese micrófono: hasta 15 dB por debajo de sus partes más fuertes.
        # (Con pistas separadas, cada canal solo tiene voz cuando habla su persona.)
        voz = r[_db(r) > _db(np.percentile(r, 95)) - 15] if len(r) else r
        por_canal.append({
            "canal": nombres[c],
            "pico_dbfs": round(float(_db(pico[c])), 1),
            "voz_rms_dbfs": round(float(_db(np.sqrt((voz ** 2).mean()))), 1) if len(voz) else None,
            "ruido_fondo_dbfs": round(float(_db(np.percentile(r, 10))), 1) if len(r) else None,
            "muestras_saturadas": int(recortes[c]),
            "saturado_en_s": sorted(set(round(t, 1) for t in tiempos_recorte[c]))[:10],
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
        cv = np.array(corr_vent)
        corr_voz = float(np.median(cv[activas])) if activas.any() else 0.0
        r["correlacion_en_voz"] = round(corr_voz, 2)
        if corr > 0.97 and abs(por_canal[0]["pico_dbfs"] - por_canal[1]["pico_dbfs"]) < 1:
            diag.append("PISTAS DUPLICADAS: izquierdo y derecho son iguales (mono copiado a estéreo). "
                        "Activa el modo estéreo en DJI Mimo y entrada estéreo en la app de cámara.")
        elif dom_l > 0.05 and dom_r > 0.05:
            diag.append("BIEN: cada micrófono va en su propia pista (se distingue quién habla).")
        elif corr_voz > 0.7:
            diag.append("VOCES MEZCLADAS: los dos canales captan las mismas voces casi al mismo nivel. "
                        "Suele pasar cuando graba el micrófono interno del iPhone en estéreo, o cuando el "
                        "receptor DJI está en mono. Revisa la entrada de audio en la app (USB / DJI) "
                        "y el modo estéreo en DJI Mimo.")
        else:
            diag.append("DUDOSO: los canales son distintos, pero casi siempre domina uno. "
                        "¿Hablaron las dos personas? Revisa que ambos transmisores estén encendidos.")

    for c in por_canal:
        n = c["canal"]
        voz = c["voz_rms_dbfs"]
        if c["muestras_saturadas"] > 0:
            momentos = ", ".join(f"{t}s" for t in c["saturado_en_s"])
            if c["muestras_saturadas"] < 200:
                diag.append(f"{n}: satura en un instante ({momentos}). Suele ser una 'p' fuerte, un golpe o un roce; "
                            "si no fue eso, baja la ganancia un paso.")
            else:
                diag.append(f"{n}: SATURA seguido ({momentos}...). Baja la ganancia un paso.")
        elif c["pico_dbfs"] > -3:
            diag.append(f"{n}: algún pico muy alto ({c['pico_dbfs']} dBFS), sin recortar. "
                        "Si fue una palmada, está bien.")
        if voz is not None and -32 <= voz < -26:
            diag.append(f"{n}: voz un poco baja (promedio {voz} dBFS; ideal -24 a -18). Sube la ganancia un paso; "
                        "igual se puede subir en la edición.")
        elif voz is not None and voz < -32:
            diag.append(f"{n}: la voz está baja (promedio {voz} dBFS; lo ideal es -24 a -18). Sube la ganancia.")
        elif voz is not None and voz > -14:
            diag.append(f"{n}: la voz está muy alta (promedio {voz} dBFS). Baja la ganancia.")
        elif voz is not None:
            diag.append(f"{n}: nivel de voz bueno (promedio {voz} dBFS).")
        if c["ruido_fondo_dbfs"] is not None and c["ruido_fondo_dbfs"] > -50:
            diag.append(f"{n}: ruido de fondo alto ({c['ruido_fondo_dbfs']} dBFS). Revisa ventiladores, aire o calle.")
    return r
