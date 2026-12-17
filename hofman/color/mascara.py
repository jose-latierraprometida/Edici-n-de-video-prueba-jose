"""Máscara de persona (MediaPipe) a lo largo del video, para desenfocar solo el fondo.

Se guarda como video en escala de grises (blanco = persona) en la línea de tiempo
del original, así pasa por los mismos cortes y encuadres que la imagen.
"""
import subprocess
from pathlib import Path

import numpy as np

MODELO_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/"
              "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite")
MODELO = Path.home() / ".cache" / "hofman" / "selfie_multiclass.tflite"


def _modelo() -> Path:
    if not MODELO.exists():
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        import urllib.request
        print("Descargando el modelo de segmentación (solo la primera vez)…")
        urllib.request.urlretrieve(MODELO_URL, MODELO)
    return MODELO


def generar(video: Path, info: dict, salida: Path, ancho: int = 288, suavizado: float = 0.6) -> Path:
    """Escribe la máscara (ancho x alto proporcional, gris, FFV1). suavizado: 0 = sin filtro temporal."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    v = info["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270):
        w, h = h, w
    mw, mh = ancho, round(ancho * h / w / 2) * 2
    fps = v.get("fps") or 30
    opciones = vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=str(_modelo())),
                                            running_mode=vision.RunningMode.VIDEO,
                                            output_confidence_masks=True)
    lector = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"scale={mw}:{mh}",
                               "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    escritor = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                                 "-s", f"{mw}x{mh}", "-r", str(fps), "-i", "-", "-c:v", "ffv1", str(salida)],
                                stdin=subprocess.PIPE)
    tam = mw * mh * 3
    previo = None
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    with vision.ImageSegmenter.create_from_options(opciones) as seg:
        i = 0
        while True:
            crudo = lector.stdout.read(tam)
            if len(crudo) < tam:
                break
            img = np.frombuffer(crudo, np.uint8).reshape(mh, mw, 3)
            r = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)),
                                      int(i * 1000 / fps))
            fondo = r.confidence_masks[0].numpy_view()
            persona = 1.0 - np.asarray(fondo, np.float32).reshape(mh, mw)
            if previo is not None and suavizado:
                persona = suavizado * previo + (1 - suavizado) * persona
            previo = persona
            m = cv2.dilate(persona, nucleo)                 # no comerse el pelo ni los bordes
            m = cv2.GaussianBlur(m, (0, 0), 2.0)            # borde suave, como el de un lente
            escritor.stdin.write((np.clip(m, 0, 1) * 255).astype(np.uint8).tobytes())
            i += 1
    escritor.stdin.close()
    escritor.wait()
    lector.wait()
    return salida
