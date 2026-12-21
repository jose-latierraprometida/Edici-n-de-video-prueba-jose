"""Quién habla, mirando la boca: cada cámara del podcast muestra a una persona.

Para cada cámara se mide, a 10 muestras por segundo, cuánto se abre la boca (MediaPipe
FaceLandmarker). Hablar = la apertura cambia mucho en poco tiempo. Se compara entre cámaras
y, donde hay voz, habla la persona cuya boca se mueve más.
"""
from __future__ import annotations

import subprocess
import urllib.request
from pathlib import Path

import numpy as np

URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
       "face_landmarker/float16/1/face_landmarker.task")
MODELO = Path.home() / ".cache" / "hofman" / "face_landmarker.task"
FPS = 10
ANCHO = 480
# Puntos de los labios (malla de 478 puntos de MediaPipe)
LABIO_SUP, LABIO_INF, COMISURA_I, COMISURA_D = 13, 14, 78, 308


def _modelo() -> Path:
    if not MODELO.exists() or MODELO.stat().st_size < 1_000_000:
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, MODELO)
    return MODELO


def apertura(video: Path, desde: float = 0.0, duracion: float | None = None) -> np.ndarray:
    """Apertura de boca normalizada (alto/ancho de la boca) a FPS muestras por segundo.
    NaN donde no hay cara."""
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    opciones = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(_modelo())),
        running_mode=vision.RunningMode.VIDEO, num_faces=1)
    # ancho fijo, alto par según el video (el iPhone guarda 3840x2160 horizontal)
    sonda = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, check=True).stdout.split()[0].split(",")
    w, h = int(sonda[0]), int(sonda[1])
    alto = int(round(ANCHO * h / w / 2) * 2)
    cmd = ["ffmpeg", "-v", "error", *_acelerador(), "-ss", f"{desde}"]
    if duracion:
        cmd += ["-t", f"{duracion}"]
    cmd += ["-i", str(video), "-vf", f"fps={FPS},scale={ANCHO}:{alto}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tam = ANCHO * alto * 3
    out = []
    with vision.FaceLandmarker.create_from_options(opciones) as det:
        i = 0
        while True:
            b = proc.stdout.read(tam)
            if len(b) < tam:
                break
            img = mp.Image(image_format=mp.ImageFormat.SRGB,
                           data=np.frombuffer(b, np.uint8).reshape(alto, ANCHO, 3))
            r = det.detect_for_video(img, int(i * 1000 / FPS))
            if r.face_landmarks:
                p = r.face_landmarks[0]
                a = abs(p[LABIO_INF].y - p[LABIO_SUP].y) * alto
                b_ = abs(p[COMISURA_D].x - p[COMISURA_I].x) * ANCHO
                out.append(a / max(b_, 1e-6))
            else:
                out.append(np.nan)
            i += 1
    proc.wait()
    return np.array(out, dtype=float)


def _acelerador() -> list[str]:
    import platform
    return ["-hwaccel", "videotoolbox"] if platform.system() == "Darwin" else []


def _pedazo(a):
    return apertura(Path(a[0]), a[1], a[2])


def apertura_rapida(video: Path, desde: float, duracion: float, pedazo: float = 60.0, procesos: int = 4) -> np.ndarray:
    """Igual que `apertura`, partida en pedazos que se miden a la vez."""
    import multiprocessing as mp_
    _modelo()
    cortes = np.arange(0, duracion, pedazo)
    tareas = [(str(video), desde + c, min(pedazo, duracion - c)) for c in cortes]
    with mp_.get_context("spawn").Pool(min(procesos, len(tareas))) as pool:
        partes = pool.map(_pedazo, tareas, chunksize=1)
    out = []
    for (_, _, d), x in zip(tareas, partes):      # cada pedazo ocupa exactamente su lugar
        n = int(round(d * FPS))
        out.append(np.concatenate([x[:n], np.full(max(n - len(x), 0), np.nan)]))
    return np.concatenate(out)


def movimiento(ap: np.ndarray, ventana_s: float = 0.6) -> np.ndarray:
    """Cuánto se mueve la boca: desviación de la apertura en una ventana corta."""
    k = max(int(ventana_s * FPS), 2)
    x = np.where(np.isnan(ap), np.nanmedian(ap) if np.isfinite(ap).any() else 0, ap)
    pad = np.pad(x, (k // 2, k - k // 2 - 1), mode="edge")
    vent = np.lib.stride_tricks.sliding_window_view(pad, k)
    m = vent.std(axis=1)
    return np.where(np.isnan(ap), np.nan, m)
