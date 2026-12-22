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


def tam_profundidad(w: int, h: int, alto: int = 518) -> tuple[int, int]:
    """(alto, ancho) de entrada del modelo de profundidad: múltiplos de 14."""
    return alto, max(14, round(alto * w / h / 14) * 14)


class Profundidad:
    """Depth Anything V2 Small con ONNX Runtime.

    En el Mac usa Core ML con la entrada fija (alto x ancho), formato MLProgram y todas las
    unidades (CPU, GPU y Neural Engine): ~40 ms por imagen en un M3 Pro, contra ~140 ms solo con
    CPU y ~350 ms con Core ML de tamaño variable (que parte mal el modelo). La primera vez para
    cada tamaño compila (~30 s) y lo guarda en ~/.cache/hofman/coreml/<alto>x<ancho>/.
    Si Core ML falla, sigue con CPU.
    """

    def __init__(self, alto: int = 518, ancho: int = 294):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        ruta = hf_hub_download(PROF_REPO, PROF_ARCHIVO)
        self.alto, self.ancho = alto, ancho
        self.s = None
        if "CoreMLExecutionProvider" in ort.get_available_providers():
            so = ort.SessionOptions()
            for nombre, valor in (("batch_size", 1), ("height", alto), ("width", ancho)):
                so.add_free_dimension_override_by_name(nombre, valor)
            cache = CACHE / "coreml" / f"{alto}x{ancho}"
            cache.mkdir(parents=True, exist_ok=True)
            try:
                self.s = ort.InferenceSession(ruta, so, providers=[
                    ("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL",
                                                 "RequireStaticInputShapes": "1", "ModelCacheDirectory": str(cache)}),
                    "CPUExecutionProvider"])
            except Exception as e:  # noqa: BLE001 - cualquier fallo de Core ML: seguir con CPU
                print(f"Core ML no disponible para la profundidad ({type(e).__name__}); uso CPU.")
        if self.s is None:
            self.s = ort.InferenceSession(ruta, providers=["CPUExecutionProvider"])
        self.entrada = self.s.get_inputs()[0].name

    def __call__(self, rgb: np.ndarray) -> np.ndarray:
        import cv2
        h, w = rgb.shape[:2]
        alto, ancho = self.alto, self.ancho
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


MARGEN = 0.5  # segundos extra a cada lado de cada tramo


def _registro(salida: Path) -> Path:
    return salida.with_name(salida.stem + ".tramos.json")


def rangos_de_tramos(tramos: list[dict], fps: float, n: int, margen: float = MARGEN) -> list[list[int]]:
    """Tramos del plan (segundos del original) a rangos de fotogramas [a, b), con margen, unidos y ordenados."""
    rangos = []
    for t in tramos:
        a = max(0, int(np.floor((float(t["inicio"]) - margen) * fps)))
        b = min(n, int(np.ceil((float(t["fin"]) + margen) * fps)))
        if b > a:
            rangos.append([a, b])
    return unir(rangos)


def unir(rangos: list[list[int]]) -> list[list[int]]:
    out = []
    for a, b in sorted(rangos):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def restar(necesarios: list[list[int]], hechos: list[list[int]]) -> list[list[int]]:
    """Partes de `necesarios` que no están en `hechos`."""
    out = []
    for a, b in necesarios:
        cur = a
        for c, d in hechos:
            if d <= cur or c >= b:
                continue
            if c > cur:
                out.append([cur, c])
            cur = max(cur, d)
            if cur >= b:
                break
        if cur < b:
            out.append([cur, b])
    return out


def _escribir(salida: Path, n: int, fps: float, mw: int, mh: int, nuevos: list[list[int]],
              hechos: list[list[int]], fuente) -> None:
    """Escribe el mapa completo (n fotogramas) en un archivo temporal y lo pone en su lugar al final.

    Fotogramas en `nuevos`: los genera fuente(a, b) (iterador de bytes yuv444p).
    Fotogramas en `hechos`: se copian del mapa anterior. El resto va vacío (ceros),
    sin pasar por los modelos: el render nunca lee fuera de los tramos.
    """
    tam = mw * mh * 3
    vacio = bytes(tam)
    viejo = None
    if hechos and salida.exists():
        viejo = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(salida), "-f", "rawvideo",
                                  "-pix_fmt", "yuv444p", "-"], stdout=subprocess.PIPE)
    tmp = salida.with_name(salida.stem + ".tmp" + salida.suffix)
    escritor = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv444p",
                                 "-s", f"{mw}x{mh}", "-r", str(fps), "-i", "-", "-c:v", "ffv1", str(tmp)],
                                stdin=subprocess.PIPE)
    try:
        i = 0
        for a, b in nuevos + [[n, n]]:
            while i < a:  # hueco: copia del mapa anterior o vacío
                previo = viejo.stdout.read(tam) if viejo else b""
                escritor.stdin.write(previo if len(previo) == tam else vacio)
                i += 1
            if a >= n:
                break
            for cuadro in fuente(a, b):
                if viejo:
                    viejo.stdout.read(tam)  # avanza el mapa anterior al mismo ritmo
                escritor.stdin.write(cuadro)
                i += 1
            while i < b:  # el video entregó menos fotogramas de los esperados
                if viejo:
                    viejo.stdout.read(tam)
                escritor.stdin.write(vacio)
                i += 1
        escritor.stdin.close()
        if escritor.wait() != 0:
            raise SystemExit("No pude escribir el mapa de foco.")
    finally:
        if viejo:
            viejo.stdout.close()
            viejo.wait()
    tmp.replace(salida)


def generar(video: Path, info: dict, salida: Path, tramos: list[dict] | None = None, ancho: int = 288,
            cada: int = 8, suavizado: float = 0.6, profundidad: bool = True, margen: float = MARGEN) -> Path:
    """Mapa de foco en la línea de tiempo completa del original, calculado solo donde hace falta.

    tramos: los del plan del reel (inicio/fin en segundos del original). Se calcula cada tramo con
    `margen` segundos a cada lado; fuera de ellos el mapa va vacío. Sin tramos, se calcula todo.
    Junto al mapa queda <nombre>.tramos.json con lo calculado: un render que necesite tramos
    nuevos calcula solo los que faltan y los agrega.
    """
    import json

    v = info["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270):
        w, h = h, w
    mw, mh = ancho, round(ancho * h / w / 2) * 2
    fps = v.get("fps") or 30
    n = int(round(float(info["duracion_s"]) * fps))
    necesarios = rangos_de_tramos(tramos, fps, n, margen) if tramos else [[0, n]]

    reg = _registro(salida)
    hechos = []
    if salida.exists() and reg.exists():
        r = json.loads(reg.read_text())
        if (r.get("fotogramas"), r.get("ancho"), r.get("alto")) == (n, mw, mh):
            hechos = unir(r.get("rangos", []))
    faltan = restar(necesarios, hechos)
    if not faltan:
        return salida
    total = sum(b - a for a, b in faltan)
    print(f"Mapa de foco: calculando {total / fps:.1f} s de {n / fps:.1f} s "
          f"({len(faltan)} tramo{'s' if len(faltan) != 1 else ''})…")
    _escribir(salida, n, fps, mw, mh, faltan, hechos, _fuente_modelos(video, mw, mh, fps, cada, suavizado, profundidad))
    reg.write_text(json.dumps({"fotogramas": n, "fps": fps, "ancho": mw, "alto": mh,
                               "rangos": unir(hechos + faltan)}))
    return salida


def _fuente_modelos(video: Path, mw: int, mh: int, fps: float, cada: int, suavizado: float, profundidad: bool):
    """Devuelve fuente(a, b): lee solo esos fotogramas del video (-ss/-frames) y los pasa por los modelos."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    prof = Profundidad(*tam_profundidad(mw, mh)) if profundidad else None
    # MediaPipe en la GPU (Metal en el Mac): ~9 ms por fotograma contra ~107 ms en CPU, misma máscara.
    delegado = BaseOptions.Delegate.GPU

    def opciones():
        return vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=str(_segmentador()), delegate=delegado),
            running_mode=vision.RunningMode.VIDEO, output_confidence_masks=True)

    try:
        vision.ImageSegmenter.create_from_options(opciones()).close()
    except Exception as e:  # noqa: BLE001 - sin GPU: seguir con CPU
        print(f"MediaPipe sin GPU ({type(e).__name__}); uso CPU.")
        delegado = BaseOptions.Delegate.CPU
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    tam = mw * mh * 3

    def fuente(a: int, b: int):
        lector = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{a / fps:.4f}", "-i", str(video),
                                   "-frames:v", str(b - a), "-vf", f"fps={fps},scale={mw}:{mh}",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        previo_p = previo_f = prof_suave = None
        # un segmentador por tramo: sus marcas de tiempo deben crecer y el suavizado no cruza cortes
        with vision.ImageSegmenter.create_from_options(opciones()) as seg:
            for k in range(b - a):
                crudo = lector.stdout.read(tam)
                if len(crudo) < tam:
                    break
                i = a + k
                img = np.ascontiguousarray(np.frombuffer(crudo, np.uint8).reshape(mh, mw, 3))
                r = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=img), int(i * 1000 / fps))
                persona = 1.0 - np.asarray(r.confidence_masks[0].numpy_view(), np.float32).reshape(mh, mw)
                if previo_p is not None and suavizado:
                    persona = suavizado * previo_p + (1 - suavizado) * persona
                previo_p = persona
                p = cv2.GaussianBlur(cv2.dilate(persona, nucleo), (0, 0), 1.5)
                if prof is not None:
                    if k % cada == 0:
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
                yield y.tobytes() + u.tobytes() + vv.tobytes()
        lector.stdout.close()
        lector.wait()

    return fuente


def _segundos(ruta: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def persona(video: Path, info: dict, inicio: float, fin: float, salida: Path, ancho: int = 540,
            suavizado: float = 0.5) -> Path:
    """Máscara de la persona (gris, FFV1) solo entre `inicio` y `fin` del original, en alta resolución
    para que el texto quede detrás con bordes limpios. El archivo empieza en `inicio` (su segundo 0)."""
    v = info["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270):
        w, h = h, w
    mw, mh = ancho, round(ancho * h / w / 2) * 2
    fps = v.get("fps") or 30
    a, b = int(round(inicio * fps)), int(round(fin * fps))
    if salida.exists() and _segundos(salida) >= (b - a - 2) / fps:
        return salida  # (si el tramo se alargó, la guardada queda corta y hay que rehacerla)
    fuente = _fuente_modelos(video, mw, mh, fps, 8, suavizado, False)
    tmp = salida.with_name(salida.stem + ".tmp" + salida.suffix)
    escritor = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                                 "-s", f"{mw}x{mh}", "-r", str(fps), "-i", "-", "-c:v", "ffv1", str(tmp)],
                                stdin=subprocess.PIPE)
    plano = mw * mh
    for cuadro in fuente(a, b):
        u = np.frombuffer(cuadro[plano:2 * plano], np.uint8).astype(np.float32) / 255  # plano U = persona
        # borde más firme: sin esto queda un halo claro alrededor del pelo sobre el título
        u = np.clip((u - 0.45) / 0.3, 0, 1)
        escritor.stdin.write((u * 255).astype(np.uint8).tobytes())
    escritor.stdin.close()
    if escritor.wait() != 0:
        raise SystemExit("No pude escribir la máscara de persona.")
    tmp.replace(salida)
    return salida
