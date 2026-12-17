"""Detección de caras a lo largo del video (OpenCV YuNet), para encuadrar en vertical."""
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

from ..color.proceso import cadena_color
from ..medios import requiere

URL_MODELO = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
              "face_detection_yunet/face_detection_yunet_2023mar.onnx")
MODELO = Path.home() / ".cache" / "hofman" / "yunet.onnx"
ANCHO = 640


def _modelo() -> Path:
    if not MODELO.exists() or MODELO.stat().st_size < 100_000:
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL_MODELO, MODELO)
    return MODELO


def detectar(video: Path, info: dict, fps: float = 5.0) -> list[dict]:
    """Una muestra cada 1/fps s: {"t", "caras": [{"x","y","w","h","conf"}]} con coordenadas 0-1."""
    requiere("ffmpeg")
    import cv2
    v = info["video"]
    ancho, alto = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270):
        ancho, alto = alto, ancho
    h = int(round(ANCHO * alto / ancho / 2) * 2)
    filtro = f"fps={fps},{cadena_color([], v.get('matriz'), v.get('rango'))},scale={ANCHO}:{h},format=bgr24"
    proc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vf", filtro,
                             "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    det = cv2.FaceDetectorYN.create(str(_modelo()), "", (ANCHO, h), 0.6, 0.3, 5000)
    tam = ANCHO * h * 3
    out, k = [], 0
    while True:
        buf = proc.stdout.read(tam)
        if len(buf) < tam:
            break
        img = np.frombuffer(buf, np.uint8).reshape(h, ANCHO, 3)
        # el LOG sale lavado: estirar contraste ayuda al detector
        img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX)
        _, caras = det.detect(img)
        lista = []
        for c in caras if caras is not None else []:
            x, y, w, hh = c[:4]
            lista.append({"x": float((x + w / 2) / ANCHO), "y": float((y + hh / 2) / h),
                          "w": float(w / ANCHO), "h": float(hh / h), "conf": float(c[-1])})
        lista.sort(key=lambda c: c["w"] * c["h"], reverse=True)
        out.append({"t": round(k / fps, 3), "caras": lista})
        k += 1
    proc.wait()
    return out
