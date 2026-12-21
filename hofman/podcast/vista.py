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


# ---------------------------------------------------------------- cabezas completas (regla de Jose: nunca recortar a nadie)
CORONA, MENTON, LADO = 1.12, 0.78, 0.86      # del centro de la cara, en anchos de cara: hasta el pelo, el mentón y cada lado


def cabezas(video: str, ts, ancho: int, alto: int) -> list[list[tuple[float, float, float, float]]]:
    """Por instante, la caja (x0, y0, x1, y1) en píxeles de cada cabeza con su pelo, de izquierda a derecha."""
    out = []
    for cs in caras_en(video, ts):
        cs = [c for c in cs if c[1] < 0.72 and c[2] > 0.025]
        mayor = max((c[2] for c in cs), default=0)
        out.append(sorted((x * ancho - LADO * s * ancho, y * alto - CORONA * s * ancho, x * ancho + LADO * s * ancho, y * alto + MENTON * s * ancho)
                          for x, y, s in cs if s > 0.45 * mayor))
    return out


def juntar(cajas) -> tuple[float, float, float, float]:
    """La caja que contiene a todas."""
    a = np.array(cajas)
    return float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 2].max()), float(a[:, 3].max())


def encuadrar(caja, ancho: int, alto: int, w: float, prop: float = 16 / 9, ve=(0.0, 0.0, 1.0, 1.0), aire: float = 0.04) -> list[int]:
    """Recorte (w, h, x, y) con `caja` completa y centrada de lado a lado. w = ancho pedido: se abre si la cabeza no cabe
    y se cierra un poco si el borde de la toma no deja centrarla. ve = zona del cuadro que de verdad se ve (franjas y zoom)."""
    x0, y0, x1, y1 = caja
    vx0, vy0, vx1, vy1 = ve
    cx = (x0 + x1) / 2
    cabe = max((x1 - x0) / (vx1 - vx0 - 0.02), (y1 - y0) / (vy1 - vy0 - aire - 0.01) * prop)
    tope = min(ancho, alto * prop)
    centrado = 2 * min(cx, ancho - cx)
    w = min(max(min(w, centrado), cabe), tope)
    h = w / prop
    x = cx - w / 2
    if len(ve) and centrado < w:                       # no se puede centrar: al menos que quede entera
        x = min(max(x, 0), ancho - w)
    y = min(y0 - (vy0 + aire) * h, (y0 + y1) / 2 - ((vy0 + vy1) / 2 - 0.04) * h)
    return [int(v) // 2 * 2 for v in (w, h, np.clip(x, 0, ancho - w), np.clip(y, 0, alto - h))]


def vertical(cajas: list, ts, ancho: int, alto: int, todas: list | None = None, aire: float = 0.08, acerca: float = 1.25) -> tuple[list[int], list[tuple[float, float]]]:
    """Recorte 9:16 con la cabeza cerca del borde de arriba (aire = pared encima del pelo) y el rostro centrado.
    Devuelve el recorte y, si la persona se mueve, el camino [(segundo, x)] para acompañarla despacio, como un camarógrafo.
    todas = cajas de esa cámara en todo el reel: el tamaño sale de ahí, para que no cambie de un corte a otro."""
    a, ts = np.array(cajas), np.asarray(ts, float)
    b = np.array(todas or cajas)
    y0 = float(np.percentile(b[:, 1], 8))
    pelo = float(np.median(b[:, 2] - b[:, 0]))
    h = min(alto, max((alto - y0) / (1 - aire), alto / acerca, pelo / 0.94 * 16 / 9))
    w = h * 9 / 16
    cx = (a[:, 0] + a[:, 2]) / 2
    cx = np.array([np.median(cx[max(k - 1, 0):k + 2]) for k in range(len(cx))])          # una lectura loca no mueve la cámara
    rejilla = np.arange(ts[0], ts[-1] + 0.25, 0.25)
    v = np.interp(rejilla, ts, cx)
    holgura, cam = 0.045 * w, [float(np.median(v[: 8]))]
    for z in v[1:]:                                    # la cámara solo se mueve cuando la persona se sale de su zona
        cam.append(float(np.clip(cam[-1], z - holgura, z + holgura)))
    k = np.exp(-0.5 * (np.arange(-16, 17) / 5) ** 2)
    cam = np.convolve(np.pad(cam, 16, mode="edge"), k / k.sum(), "valid")
    xs = np.clip(cam - w / 2, 0, ancho - w)
    rec = [int(z) // 2 * 2 for z in (w, h, np.median(xs), np.clip(y0 - aire * h, 0, alto - h))]
    if np.ptp(xs) < 0.03 * w:
        return rec, []
    return rec, [(round(float(t), 2), round(float(x), 1)) for t, x in zip(rejilla[::2], xs[::2])]


def camino_ffmpeg(camino: list[tuple[float, float]]) -> str:
    """La x del recorte como expresión de ffmpeg: rampas que se suman."""
    e = f"{camino[0][1]:.1f}"
    for (t0, x0), (t1, x1) in zip(camino, camino[1:]):
        if abs(x1 - x0) >= 0.05:
            e += f"{x1 - x0:+.1f}*clip((t-{t0:.2f})/{t1 - t0:.2f},0,1)"
    return e
