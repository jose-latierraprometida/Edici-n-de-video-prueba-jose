"""Edición multicámara del podcast: quién habla → qué cámara se ve.

Cada cámara muestra a una persona. Se sincronizan por audio, se mira la boca de cada una y,
donde hay voz, se muestra a quien habla. Reglas (orgánicas, nada de cortes nerviosos):
- se cambia de cámara solo si la otra persona habla al menos CAMBIO_MIN s seguidos;
- ningún plano dura menos de PLANO_MIN s;
- el corte entra ADELANTO s antes de que empiece a hablar la otra persona;
- silencios, risas compartidas o dudas: se queda la cámara que está.
"""
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ..reels.energia import MapaEnergia
from . import boca
from .sincronizar import sincronizar

PASO = 1 / boca.FPS        # 0,1 s
CAMBIO_MIN = 1.2
PLANO_MIN = 2.5
ADELANTO = 0.15
DOMINA = 1.4               # cuánto más se tiene que mover una boca que la otra
HABLA = 0.035              # movimiento de boca típico de alguien hablando (apertura alto/ancho)
# Monólogos largos: un plano corto de quien escucha, entre REACCION_CADA y REACCION_MAX s después del
# último corte, en el momento en que esa persona más gesticula (nunca a intervalos fijos).
REACCION_CADA = 20.0
REACCION_MAX = 38.0
REACCION_DUR = 2.4


def voz_por_paso(ref: Path, n: int) -> np.ndarray:
    """True donde hay voz en el audio de referencia, a pasos de 0,1 s."""
    m = MapaEnergia.desde_audio(ref)
    k = int(round(PASO / 0.01))
    db = m.db[: (len(m.db) // k) * k].reshape(-1, k).mean(axis=1)
    umbral = m.ruido + 0.35 * (m.voz - m.ruido)
    v = db > umbral
    if len(v) < n:
        v = np.pad(v, (0, n - len(v)))
    return v[:n]


def _alinear(x: np.ndarray, desfase: float, n: int) -> np.ndarray:
    """Pasa una serie de la cámara al tiempo de referencia (t_ref = t_cam + desfase)."""
    # la serie de cada cámara ya se mide desde t_cam = -desfase si se leyó con `desde`;
    # aquí se asume que x[0] corresponde a t_ref = 0
    out = np.full(n, np.nan)
    m = min(n, len(x))
    out[:m] = x[:m]
    return out


def hablantes(movs: list[np.ndarray], voz: np.ndarray) -> np.ndarray:
    """Índice de cámara de quien habla en cada paso; -1 = silencio o dudoso."""
    n = len(voz)
    # Sin normalizar por cámara: la apertura ya está medida en proporción al ancho de la boca,
    # así que es comparable entre personas. Normalizar por cámara inflaba los gestos pequeños
    # de quien escucha (sonrisas, asentir) hasta parecer habla.
    M = np.vstack(movs)                       # cámaras x pasos
    M = np.where(np.isnan(M), 0, M) / HABLA
    orden = np.argsort(M, axis=0)
    mejor, segundo = orden[-1], orden[-2] if len(movs) > 1 else orden[-1]
    vm = M[mejor, np.arange(n)]
    vs = M[segundo, np.arange(n)]
    quien = np.where(voz & (vm > 1.0) & (vm > DOMINA * vs), mejor, -1)
    # suavizado: moda en 0,9 s
    k = 4
    suav = quien.copy()
    for i in range(n):
        v = quien[max(0, i - k): i + k + 1]
        v = v[v >= 0]
        if len(v):
            c = np.bincount(v)
            suav[i] = int(np.argmax(c)) if c.max() >= 3 else -1
        else:
            suav[i] = -1
    return suav


def turnos(quien: np.ndarray) -> list[dict]:
    out = []
    for i, q in enumerate(quien):
        if out and out[-1]["cam"] == q:
            out[-1]["fin"] = (i + 1) * PASO
        else:
            out.append({"cam": int(q), "inicio": i * PASO, "fin": (i + 1) * PASO})
    return out


def planos(quien: np.ndarray, reacciones: bool = False, movs: list | None = None) -> list[dict]:
    """Lista de planos {cam, inicio, fin} en tiempo de referencia."""
    tur = [t for t in turnos(quien) if t["cam"] >= 0]
    dur = len(quien) * PASO
    if not tur:
        return [{"cam": 0, "inicio": 0.0, "fin": dur}]
    cortes = [(0.0, tur[0]["cam"])]
    for t in tur:
        actual = cortes[-1][1]
        if t["cam"] == actual or t["fin"] - t["inicio"] < CAMBIO_MIN:
            continue
        en = max(t["inicio"] - ADELANTO, 0.0)
        if en - cortes[-1][0] < PLANO_MIN:
            # el plano anterior quedaría muy corto: si es el primero se reemplaza, si no se espera
            if len(cortes) == 1:
                cortes[0] = (0.0, t["cam"])
                continue
            en = cortes[-1][0] + PLANO_MIN
            if en >= t["fin"] - 0.5:
                continue
        cortes.append((round(en, 2), t["cam"]))
    out = []
    for i, (ini, cam) in enumerate(cortes):
        fin = cortes[i + 1][0] if i + 1 < len(cortes) else dur
        out.append({"cam": cam, "inicio": round(ini, 2), "fin": round(fin, 2)})
    if reacciones:
        out = _con_reacciones(out, len(set(c for _, c in cortes)) or 1, movs)
    return out


def _momento(mov, a: float, b: float) -> float | None:
    """Inicio de la reacción en [a, b]: donde más gesticula quien escucha y se le ve la cara siempre."""
    if mov is None:
        return (a + b) / 2
    x = np.asarray(mov, dtype=float)
    k = int(round(REACCION_DUR / PASO))
    mejor, puntos = None, -1.0
    for i in range(int(round(a / PASO)), int(round(b / PASO)) + 1):
        v = x[i: i + k]
        if len(v) == k and not np.isnan(v).any() and v.mean() > puntos:
            mejor, puntos = i * PASO, v.mean()
    return mejor


def _con_reacciones(pl: list[dict], ncams: int, movs: list | None = None) -> list[dict]:
    if ncams < 2:
        return pl
    out = []
    for p in pl:
        otra = 1 - p["cam"] if ncams == 2 else (p["cam"] + 1) % ncams
        mov = movs[otra] if movs is not None else None
        t = busca = p["inicio"]
        while True:
            a = busca + REACCION_CADA
            b = min(busca + REACCION_MAX, p["fin"] - REACCION_DUR - PLANO_MIN)
            if b < a:
                break
            r = _momento(mov, a, b)
            if r is None:          # en este rato no se le ve la cara: se sigue buscando más adelante
                busca = b - REACCION_CADA + PASO
                if b >= p["fin"] - REACCION_DUR - PLANO_MIN:
                    break
                continue
            r = round(r, 2)
            out.append({"cam": p["cam"], "inicio": round(t, 2), "fin": r})
            t = busca = round(r + REACCION_DUR, 2)
            out.append({"cam": otra, "inicio": r, "fin": t, "reaccion": True})
        out.append({"cam": p["cam"], "inicio": round(t, 2), "fin": p["fin"]})
    return out


def analizar(camaras: list[Path], carpeta: Path, ref_audio: Path | None = None) -> dict:
    """Sincroniza, mide bocas y arma la línea de quién habla. Guarda todo en `carpeta`."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ref = camaras[0]
    ref_audio = ref_audio or ref
    sinc = sincronizar(ref, camaras[1:])
    movs = []
    for s in sinc:
        cam = Path(s["archivo"])
        cache = carpeta / f"boca_{cam.stem}.npy"
        desde = -s["desfase_s"]  # t_cam = t_ref - desfase
        if cache.exists():
            ap = np.load(cache)
        else:
            ap = boca.apertura(cam, max(desde, 0.0))
            np.save(cache, ap)
        if desde < 0:  # la cámara empezó después que la referencia: rellenar al inicio
            ap = np.concatenate([np.full(int(round(-desde / PASO)), np.nan), ap])
        movs.append(boca.movimiento(ap))
    n = max(len(m) for m in movs)
    movs = [_alinear(m, 0, n) for m in movs]
    voz = voz_por_paso(ref_audio, n)
    quien = hablantes(movs, voz)
    datos = {"camaras": sinc, "paso_s": PASO, "quien": quien.tolist(), "audio": str(ref_audio),
             "movs": [[None if np.isnan(x) else round(float(x), 4) for x in m] for m in movs]}
    (carpeta / "hablantes.json").write_text(json.dumps(datos, ensure_ascii=False))
    return datos


def _duracion(v: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(v)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def renderizar(datos: dict, pl: list[dict], salida: Path, desde: float = 0.0, hasta: float | None = None,
               alto: int = 1080, lufs: float = -14.0, luts: list[Path] | None = None) -> Path:
    """Arma el video: cada plano se codifica aparte (mismo formato) y se unen sin recodificar;
    el audio es una sola pista continua de la referencia, nivelada a `lufs`.
    `luts`: un LUT por cámara (igualación + look); sin LUTs queda el color original."""
    salida = Path(salida)
    tmp = salida.with_suffix("")
    tmp = tmp.parent / (tmp.name + "_planos")
    tmp.mkdir(parents=True, exist_ok=True)
    cams = datos["camaras"]
    hasta = hasta if hasta is not None else min(
        _duracion(Path(cams[0]["archivo"])), max(p["fin"] for p in pl))
    fps = 30000 / 1001
    sel = []  # bordes en la rejilla de cuadros para que la suma no se desfase del audio
    for p in pl:
        fa = round((max(p["inicio"], desde) - desde) * fps)
        fb = round((min(p["fin"], hasta) - desde) * fps)
        if fb > fa:
            sel.append((p["cam"], desde + fa / fps, fb - fa))

    if luts:
        from ..color.proceso import _salida_yuv, cadena_color
        from ..medios import resumen
        mv = [resumen(Path(c["archivo"]))["video"] for c in cams]
        filtros = [f"scale=-2:{alto}:flags=lanczos,fps=30000/1001,"
                   f"{cadena_color([l], v.get('matriz'), v.get('rango'))},{_salida_yuv()}"
                   for l, v in zip(luts, mv)]
        perfil = ["-profile:v", "main10"]     # 10 bits: paredes lisas sin franjas
    else:
        filtros = [f"scale=-2:{alto}:flags=lanczos,fps=30000/1001,format=yuv420p"] * len(cams)
        perfil = []

    def uno(i_p):
        i, (cam, a, cuadros) = i_p
        c = cams[cam]
        t_cam = a - c["desfase_s"]
        out = tmp / f"{i:04d}.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", f"{t_cam:.3f}", "-i", c["archivo"],
             "-frames:v", str(cuadros),
             "-an", "-vf", filtros[cam] + ",setpts=N/(30000/1001)/TB",
             "-c:v", "hevc_videotoolbox", "-bf", "0", "-q:v", "62", *perfil, "-tag:v", "hvc1",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", str(out)],
            check=True)
        return out

    with ThreadPoolExecutor(3) as ex:
        partes = list(ex.map(uno, enumerate(sel)))
    lista = tmp / "lista.txt"
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p in partes))
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
         "-ss", f"{desde:.3f}", "-t", f"{hasta - desde:.3f}", "-i", datos["audio"],
         "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-shortest", "-movflags", "+faststart", str(salida)], check=True)
    return salida
