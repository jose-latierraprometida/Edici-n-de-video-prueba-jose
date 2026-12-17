"""Aprende el estilo de un video de referencia y lo guarda como perfil (JSON).

Mide cinco cosas, todas con herramientas locales:
  - ritmo: cortes (detector de escena de ffmpeg), planos por minuto, largo de los planos;
  - movimiento: flujo óptico entre fotogramas (cuánto se mueve la imagen y cuánto es zoom);
  - color: luz media, contraste, saturación, temperatura (cálido/frío), puntos negro/blanco y paleta;
  - texto: cuánto tiempo hay texto en pantalla (bordes finos y contrastados, aproximado);
  - sonido: volumen (LUFS), rango dinámico y tempo aproximado de la música.

    python -m hofman estilo analizar referencia.mp4 --nombre mi_referente

El perfil va a estilos/referentes/<nombre>.json. Así Hofman puede editar «al estilo de».
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np

ANCHO = 160  # análisis en miniatura: rápido y suficiente para ritmo, movimiento y color


def _info(video: Path) -> dict:
    from ..medios import resumen
    return resumen(video)


def cortes(video: Path, umbral: float = 4.0) -> list[float]:
    """Segundos donde cambia el plano. Busca saltos bruscos entre fotogramas seguidos comparados
    con su vecindario: así también encuentra los «jump cuts» (mismo fondo, la persona salta),
    que el detector de escena de ffmpeg no ve."""
    info = _info(video)
    fps = float(info["video"].get("fps") or 30)
    previo, difs = None, []
    for f in _fotogramas(video, fps):
        g = f.astype(np.float32)  # los tres canales: rojo→azul de igual luz también es un corte
        difs.append(0.0 if previo is None else float(np.abs(g - previo).mean()))
        previo = g
    d = np.array(difs)
    out = []
    for i in range(1, len(d)):
        vecinos = np.concatenate([d[max(1, i - 8):i], d[i + 1:i + 9]])
        base = np.median(vecinos) if len(vecinos) else 0
        if d[i] > 3.0 and d[i] > umbral * max(base, 0.5) and d[i] == d[max(1, i - 2):i + 3].max():
            out.append(round(i / fps, 3))
    return out


def ritmo(tiempos: list[float], duracion: float) -> dict:
    bordes = [0.0] + tiempos + [duracion]
    planos = np.diff(bordes)
    planos = planos[planos > 0.04]
    return {"cortes": len(tiempos), "cortes_por_minuto": round(len(tiempos) / duracion * 60, 1),
            "plano_medio_s": round(float(planos.mean()), 2), "plano_mediano_s": round(float(np.median(planos)), 2),
            "plano_min_s": round(float(planos.min()), 2), "plano_max_s": round(float(planos.max()), 2),
            "tiempos_corte_s": tiempos}


def _fotogramas(video: Path, fps: float):
    """Fotogramas en miniatura (RGB) a `fps` por segundo."""
    info = _info(video)
    w, h = (int(n) for n in info["video"]["resolucion"].split("x"))
    if abs(info["video"].get("rotacion") or 0) in (90, 270):
        w, h = h, w
    mh = round(ANCHO * h / w / 2) * 2
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"fps={fps},scale={ANCHO}:{mh}",
                          "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    tam = ANCHO * mh * 3
    while True:
        b = p.stdout.read(tam)
        if len(b) < tam:
            break
        yield np.frombuffer(b, np.uint8).reshape(mh, ANCHO, 3)
    p.wait()


def movimiento(video: Path, fps: float = 10) -> dict:
    """Movimiento de cámara por flujo óptico: magnitud (en % del ancho por segundo) y parte radial (zoom)."""
    import cv2
    previo, mags, zooms = None, [], []
    for f in _fotogramas(video, fps):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        if previo is not None:
            flujo = cv2.calcOpticalFlowFarneback(previo, g, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            h, w = g.shape
            m = np.linalg.norm(flujo, axis=2)
            if np.median(m) < w * 0.08:  # un corte no es movimiento
                # movimiento de CÁMARA: solo el marco exterior (el centro suele ser la persona,
                # que se mueve al hablar aunque la cámara esté quieta); mediana para ignorar hojas al viento
                yy, xx = np.mgrid[0:h, 0:w]
                borde = (np.abs(xx - w / 2) > w * 0.3) | (np.abs(yy - h / 2) > h * 0.3)
                rx, ry = xx - w / 2, yy - h / 2
                n = np.sqrt(rx ** 2 + ry ** 2) + 1e-6
                radial = (flujo[..., 0] * rx + flujo[..., 1] * ry) / n
                mags.append(float(np.median(m[borde])) / w * 100 * fps)
                zooms.append(float(np.median(radial[borde])) / w * 100 * fps)
        previo = g
    if not mags:
        return {}
    mags, zooms = np.array(mags), np.array(zooms)
    return {"movimiento_medio": round(float(mags.mean()), 2),
            "movimiento_p90": round(float(np.percentile(mags, 90)), 2),
            "zoom_medio": round(float(zooms.mean()), 3),
            "parte_con_zoom": round(float((np.abs(zooms) > 0.3).mean()), 2),
            "unidad": "% del ancho por segundo"}


def color(video: Path, fps: float = 1) -> dict:
    import cv2
    muestras = []
    for f in _fotogramas(video, fps):
        muestras.append(f.reshape(-1, 3))
    px = np.concatenate(muestras).astype(np.float32)
    luma = px @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    hsv = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2HSV).reshape(-1, 3)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    sub = px[np.random.default_rng(0).choice(len(px), min(len(px), 40000), replace=False)]
    _, etiquetas, centros = cv2.kmeans(sub, 6, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    pesos = np.bincount(etiquetas.ravel(), minlength=6) / len(etiquetas)
    orden = np.argsort(-pesos)
    return {"luz_media": round(float(luma.mean() / 255), 3), "contraste": round(float(luma.std() / 255), 3),
            "negro_p2": round(float(np.percentile(luma, 2) / 255), 3),
            "blanco_p98": round(float(np.percentile(luma, 98) / 255), 3),
            "saturacion": round(float(hsv[:, 1].mean() / 255), 3),
            "temperatura": round(float((px[:, 0] - px[:, 2]).mean() / 255), 3),
            "paleta": [{"color": "#%02X%02X%02X" % tuple(int(c) for c in centros[i]),
                        "peso": round(float(pesos[i]), 2)} for i in orden]}


def texto(video: Path, fps: float = 2) -> dict:
    """Aproximado: un fotograma «tiene texto» si muestra muchos bordes finos muy contrastados
    agrupados en franjas horizontales. Sirve para comparar videos, no para leer el texto."""
    import cv2
    con = 0
    total = 0
    for f in _fotogramas(video, fps):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        bordes = cv2.Canny(g, 120, 240)
        filas = bordes.mean(axis=1) / 255
        franjas = (filas > 0.12).sum()
        total += 1
        con += franjas >= 3
    return {"parte_con_texto_aprox": round(con / max(total, 1), 2)}


def sonido(video: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-vn", "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    lra = re.findall(r"LRA:\s+([\d.]+) LU", r.stderr)
    out = {"lufs": float(lufs[-1]) if lufs else None, "rango_dinamico_lu": float(lra[-1]) if lra else None}
    # tempo aproximado: autocorrelación de la envolvente de ataques
    crudo = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "8000",
                            "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(crudo, np.int16).astype(np.float32)
    if len(a) > 8000 * 5:
        paso = 80  # 10 ms
        env = np.sqrt(np.add.reduceat(a ** 2, np.arange(0, len(a) - paso, paso)) / paso)
        ataques = np.maximum(np.diff(np.log1p(env)), 0)
        ataques -= ataques.mean()
        ac = np.correlate(ataques, ataques, "full")[len(ataques) - 1:]
        lo, hi = int(60 / 180 * 100), int(60 / 70 * 100)  # entre 70 y 180 bpm
        k = lo + int(np.argmax(ac[lo:hi]))
        out["tempo_bpm_aprox"] = round(6000 / k, 1)
    return out


def analizar(video: Path, nombre: str | None = None) -> dict:
    info = _info(video)
    dur = float(info["duracion_s"])
    t = cortes(video)
    perfil = {"nombre": nombre or video.stem, "fuente": video.name, "duracion_s": round(dur, 2),
              "resolucion": info["video"]["resolucion"], "fps": info["video"].get("fps"),
              "ritmo": ritmo(t, dur), "movimiento": movimiento(video), "color": color(video),
              "texto": texto(video), "sonido": sonido(video) if info.get("audio") else {}}
    return perfil


def guardar(perfil: dict, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{perfil['nombre']}.json"
    ruta.write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
    return ruta
