"""Qué muestra cada cámara: una persona (primer plano) o a todos (plano general), y cómo encuadrarla."""
from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

URL = ("https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/"
       "float16/1/blaze_face_short_range.tflite")
MODELO = Path.home() / ".cache" / "hofman" / "blaze_face_short_range.tflite"
CUADROS = 10


def _cuadro(video: str, t: float, ancho: int = 1920) -> np.ndarray | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-map", "0:v:0", "-frames:v", "1",
                        "-vf", f"scale={ancho}:-2", "-f", "image2pipe", "-c:v", "bmp", "-"], capture_output=True)
    if not r.stdout:
        return None
    import cv2
    im = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
    return None if im is None else cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


def caras(im: np.ndarray, det) -> list[tuple[float, float, float]]:
    """(x, y, tamaño) de cada cara, en fracción del ancho y alto. Busca por recortes: ve caras pequeñas."""
    import mediapipe as mp
    H, W = im.shape[:2]
    out = []
    for lado in (min(H, W), min(H, W) // 2, min(H, W) // 3):
        paso = max(lado // 2, 1)
        for y in range(0, max(H - lado, 0) + 1, paso):
            for x in range(0, max(W - lado, 0) + 1, paso):
                r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB,
                                        data=np.ascontiguousarray(im[y:y + lado, x:x + lado])))
                for d in r.detections:
                    b, s = d.bounding_box, d.categories[0].score
                    out.append((s, x + b.origin_x + b.width / 2, y + b.origin_y + b.height / 2, b.width))
    buenas = []
    for s, cx, cy, w in sorted(out, reverse=True):
        if all(np.hypot(cx - a, cy - b) > 0.6 * max(w, c) for a, b, c in buenas):
            buenas.append((cx, cy, w))
    return [(a / W, b / H, c / W) for a, b, c in buenas]


def caras_en(video: str, ts, con_imagen: bool = False) -> list:
    """Caras de cada instante pedido (con_imagen: pares (imagen, caras))."""
    import urllib.request

    from mediapipe.tasks.python import BaseOptions, vision
    if not MODELO.exists():
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, MODELO)
    with ThreadPoolExecutor(3) as ex:
        ims = [i for i in ex.map(lambda t: _cuadro(video, t), ts) if i is not None]
    op = vision.FaceDetectorOptions(base_options=BaseOptions(model_asset_path=str(MODELO)),
                                    min_detection_confidence=0.6)
    with vision.FaceDetector.create_from_options(op) as det:
        return [(i, caras(i, det)) if con_imagen else caras(i, det) for i in ims]


def mirar(video: str, dur: float, cuadros: int = CUADROS) -> dict:
    """{"tipo": "persona" | "general" | "vacia", "caras": [[x, y, tamaño], ...]}"""
    ts = np.linspace(0.05, 0.95, cuadros) * dur
    por = caras_en(video, ts)
    todas = [c for cs in por for c in cs]
    # grupos estables: la misma cara en casi el mismo lugar en varios cuadros
    grupos: list[list] = []
    for c in todas:
        g = next((g for g in grupos if abs(np.median([x[0] for x in g]) - c[0]) < 0.07
                  and abs(np.median([x[1] for x in g]) - c[1]) < 0.12), None)
        g.append(c) if g else grupos.append([c])
    estables = [np.median(g, axis=0).tolist() for g in grupos if len(g) >= max(0.3 * len(por), 2)]
    estables.sort()
    # general = dos caras A LA VEZ, separadas de lado a lado y de tamaño parecido (una blusa o un cuadro
    # que el detector confunde con una cara queda encima o debajo, y no cuenta)
    def dos(cs):
        return any(abs(p[0] - q[0]) > 1.3 * max(p[2], q[2]) and min(p[2], q[2]) > 0.45 * max(p[2], q[2])
                   for i, p in enumerate(cs) for q in cs[i + 1:])
    varias = sum(dos(cs) for cs in por) >= max(0.35 * len(por), 2)
    if estables and not varias:
        votos = lambda c: sum(any(abs(z[0] - c[0]) < 0.07 and abs(z[1] - c[1]) < 0.12 for z in cs) for cs in por)
        estables = [max(estables, key=lambda c: (votos(c), -c[1]))]
    tipo = "vacia" if not estables else "general" if varias else "persona"
    return {"tipo": tipo, "caras": estables}


def encuadre(info: dict, ancho: int, alto: int, prop: float = 16 / 9, ancho_min: int = 1920) -> tuple[int, int, int, int]:
    """Recorte (w, h, x, y) en `prop`. En el plano general se acerca a las personas sin perder nitidez."""
    w = min(ancho, alto * prop)
    h = w / prop
    cx, cy = ancho / 2, alto / 2
    cs = info["caras"]
    if info["tipo"] == "general":
        xs = [c[0] * ancho for c in cs]
        ys = [c[1] * alto for c in cs]
        tam = max(c[2] for c in cs) * ancho
        w = float(np.clip(max((max(xs) - min(xs)) + 11 * tam, 15 * tam), min(ancho_min, w), w))
        h = w / prop
        cx = (max(xs) + min(xs)) / 2
        cy = min(ys) + h * 0.16           # caras hacia el tercio de arriba, con el cuerpo completo
    elif cs and abs(ancho / alto - prop) > 0.02:
        cy = cs[0][1] * alto + h * 0.12
    x = float(np.clip(cx - w / 2, 0, ancho - w))
    y = float(np.clip(cy - h / 2, 0, alto - h))
    return tuple(int(v) // 2 * 2 for v in (w, h, x, y))
