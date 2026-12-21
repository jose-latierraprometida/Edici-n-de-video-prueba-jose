"""Detección de caras a lo largo del video (OpenCV YuNet), para encuadrar en vertical."""
import json
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

from ..color.proceso import cadena_color
from ..medios import requiere, tamano
from .archivos import firma, guardar_json

URL_MODELO = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
              "face_detection_yunet/face_detection_yunet_2023mar.onnx")
MODELO = Path.home() / ".cache" / "hofman" / "yunet.onnx"
ANCHO = 640


def _modelo() -> Path:
    if not MODELO.exists() or MODELO.stat().st_size < 100_000:
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        tmp = MODELO.with_suffix(".descarga")  # si la descarga se corta, no queda un modelo a medias
        try:
            urllib.request.urlretrieve(URL_MODELO, tmp)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise SystemExit(f"No pude descargar el detector de caras (solo se baja la primera vez). "
                             f"Revisa el internet y repite. ({e})")
        tmp.replace(MODELO)
    return MODELO


def detectar(video: Path, info: dict, fps: float = 5.0) -> list[dict]:
    """Una muestra cada 1/fps s: {"t", "caras": [{"x","y","w","h","conf"}]} con coordenadas 0-1."""
    requiere("ffmpeg")
    import cv2
    v = info["video"]
    ancho, alto = tamano(v)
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
    if proc.wait() != 0 or not out:
        raise SystemExit(f"No pude leer {Path(video).name} para buscar la cara: el archivo puede estar dañado.")
    return out


def cargar_o_detectar(video: Path, info: dict, ruta: Path) -> list[dict]:
    """Muestras guardadas en `ruta` si son de este video y están completas; si no, se detectan y se guardan."""
    f = firma(video)
    if ruta.exists():
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
        except ValueError:
            d = []
        muestras = d["muestras"] if isinstance(d, dict) else d
        # las guardadas sin huella (listas de antes) valen si cubren todo el video
        if muestras and (d["firma"] == f if isinstance(d, dict) else
                         abs(muestras[-1]["t"] - info["duracion_s"]) < 1.0):
            return muestras
    muestras = detectar(video, info)
    guardar_json(ruta, {"firma": f, "muestras": muestras}, indent=None)
    return muestras
