"""Mapa de foco del video, para desenfocar el fondo como un lente de verdad.

Por cada fotograma combina:
  - persona (MediaPipe): bordes nítidos de quien habla,
  - profundidad (Depth Anything V2 Small): lo que está a la distancia de la persona
    (el piso a sus pies, la silla) sigue nítido y el desenfoque crece con la distancia.

Se guarda como video FFV1 yuv444p en la línea de tiempo del original:
  Y = foco con la caída por defecto, U = persona, V = cercanía relativa a la persona
  (1 = a su distancia o más cerca). Así pasa por los mismos cortes y encuadres, y la
  caída del desenfoque se puede ajustar después sin recalcular.
"""
import subprocess
from pathlib import Path

import numpy as np

CACHE = Path.home() / ".cache" / "hofman"
SEG_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/"
           "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite")
SEG = CACHE / "selfie_multiclass.tflite"
PROF_REPO, PROF_ARCHIVO = "onnx-community/depth-anything-v2-small", "onnx/model.onnx"  # Apache-2.0


def _segmentador() -> Path:
    if not SEG.exists():
        SEG.parent.mkdir(parents=True, exist_ok=True)
        import urllib.request
        print("Descargando el modelo de segmentación (solo la primera vez)…")
        urllib.request.urlretrieve(SEG_URL, SEG)
    return SEG


class Profundidad:
    def __init__(self):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        ruta = hf_hub_download(PROF_REPO, PROF_ARCHIVO)
        # En el Mac usa el chip de Apple (Core ML) si está disponible
        prov = [p for p in ("CoreMLExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
        self.s = ort.InferenceSession(ruta, providers=prov)
        self.entrada = self.s.get_inputs()[0].name

    def __call__(self, rgb: np.ndarray) -> np.ndarray:
        import cv2
        h, w = rgb.shape[:2]
        alto = 518
        ancho = max(14, round(alto * w / h / 14) * 14)
        x = cv2.resize(rgb, (ancho, alto), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        d = self.s.run(None, {self.entrada: x.transpose(2, 0, 1)[None].astype(np.float32)})[0]
        d = d.reshape(d.shape[-2], d.shape[-1])
        return cv2.resize(d, (w, h), interpolation=cv2.INTER_LINEAR)  # mayor = más cerca


def cercania(prof: np.ndarray, persona: np.ndarray) -> np.ndarray:
    """Profundidad relativa a la persona: 1 a su distancia (o más cerca), 0 en el horizonte."""
    sel = persona > 0.6
    ref = np.median(prof[sel]) if sel.sum() > 50 else np.percentile(prof, 90)
    return np.clip(prof / max(ref * 0.95, 1e-6), 0, 1)


def foco_por_profundidad(prof: np.ndarray, persona: np.ndarray, caida: float = 0.6) -> np.ndarray:
    """Nitidez gradual: el piso a los pies casi nítido, lo de atrás cada vez más suave."""
    return cercania(prof, persona) ** caida


def generar(video: Path, info: dict, salida: Path, ancho: int = 288, cada: int = 8,
            suavizado: float = 0.6, profundidad: bool = True) -> Path:
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    v = info["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270):
        w, h = h, w
    mw, mh = ancho, round(ancho * h / w / 2) * 2
    fps = v.get("fps") or 30
    prof = Profundidad() if profundidad else None
    opciones = vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=str(_segmentador())),
                                            running_mode=vision.RunningMode.VIDEO,
                                            output_confidence_masks=True)
    lector = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"scale={mw}:{mh}",
                               "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    escritor = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv444p",
                                 "-s", f"{mw}x{mh}", "-r", str(fps), "-i", "-", "-c:v", "ffv1", str(salida)],
                                stdin=subprocess.PIPE)
    tam = mw * mh * 3
    previo_p = previo_f = prof_suave = None
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    with vision.ImageSegmenter.create_from_options(opciones) as seg:
        i = 0
        while True:
            crudo = lector.stdout.read(tam)
            if len(crudo) < tam:
                break
            img = np.ascontiguousarray(np.frombuffer(crudo, np.uint8).reshape(mh, mw, 3))
            r = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=img), int(i * 1000 / fps))
            persona = 1.0 - np.asarray(r.confidence_masks[0].numpy_view(), np.float32).reshape(mh, mw)
            if previo_p is not None and suavizado:
                persona = suavizado * previo_p + (1 - suavizado) * persona
            previo_p = persona
            p = cv2.GaussianBlur(cv2.dilate(persona, nucleo), (0, 0), 1.5)
            if prof is not None:
                if i % cada == 0:
                    d = prof(img)
                    prof_suave = d if prof_suave is None else 0.7 * prof_suave + 0.3 * d
                cerca = cv2.GaussianBlur(cercania(prof_suave, persona), (0, 0), 3)
                foco = np.maximum(p, cerca ** 0.6)
            else:
                cerca = np.zeros_like(p)
                foco = p
            if previo_f is not None and suavizado:
                foco = suavizado * previo_f[0] + (1 - suavizado) * foco
                cerca = suavizado * previo_f[1] + (1 - suavizado) * cerca
            previo_f = (foco, cerca)
            y = (np.clip(foco, 0, 1) * 255).astype(np.uint8)
            u = (np.clip(p, 0, 1) * 255).astype(np.uint8)
            vv = (np.clip(cerca, 0, 1) * 255).astype(np.uint8)
            escritor.stdin.write(y.tobytes() + u.tobytes() + vv.tobytes())
            i += 1
    escritor.stdin.close()
    escritor.wait()
    lector.wait()
    return salida
