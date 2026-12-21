"""Control antes de entregar un podcast. Devuelve {"errores": [...], "avisos": [...], "datos": {...}}.

Errores = hay que arreglarlos antes de entregar. Avisos = conviene mirarlos.
"""
from __future__ import annotations

import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio
from ..reels.cortes import normal
from .carpeta import _phat, t_video
from .sincronizar import SR_FINO

DESFASE_MAX = 0.045       # s: más que esto ya se nota en los labios

# diferencia máxima entre cámaras en la cara (Lab): más que esto se nota al cortar
COLOR_BRILLO, COLOR_TONO = 9.0, 8.0


def hms(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def sincronia(planos: list[dict], voz: Path, cada: int = 60) -> list[dict]:
    """Compara, plano por plano, el sonido propio de esa cámara con la pista final."""
    pl = [p for p in planos if p["clip"]["audio"] and p["fin"] - p["inicio"] >= 2.0]
    if len(pl) > cada:         # muestra pareja de todo el episodio
        pl = [pl[i] for i in np.linspace(0, len(pl) - 1, cada).astype(int)]

    def uno(p):
        d = min(p["fin"] - p["inicio"], 8.0)
        t = (p["inicio"] + p["fin"] - d) / 2
        x = leer_audio(voz, SR_FINO, 1, desde=t, duracion=d)[:, 0]
        y = leer_audio(p["clip"]["archivo"], SR_FINO, 1, desde=t_video(p["clip"], t), duracion=d)[:, 0]
        n = min(len(x), len(y))
        lag, nit = _phat(x[:n], y[:n], int(0.5 * SR_FINO))
        return {"T": t, "archivo": p["clip"]["nombre"], "desfase_s": round(lag / SR_FINO, 4), "nitidez": round(nit, 1), "plano": p}

    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(uno, pl))


def _filtros(video: Path, desde: float, dur: float) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-hwaccel", "videotoolbox", "-ss", f"{desde}", "-t", f"{dur}",
                        "-i", str(video), "-map", "0:v:0", "-vf",
                        "fps=10,scale=320:-2,blackdetect=d=0.15:pix_th=0.06,freezedetect=n=0.0004:d=1.2",
                        "-f", "null", "-"], capture_output=True)
    return r.stderr.decode(errors="ignore")


def imagen(video: Path, dur: float, pedazo: float = 180.0) -> dict:
    """Cuadros negros y congelados."""
    ini = np.arange(0, dur, pedazo)
    with ThreadPoolExecutor(3) as ex:
        textos = list(ex.map(lambda a: _filtros(video, a, pedazo), ini))
    negros, quietos = [], []
    for a, t in zip(ini, textos):
        negros += [(a + float(x), float(d)) for x, d in re.findall(r"black_start:([\d.]+).*?black_duration:([\d.]+)", t)]
        quietos += [a + float(x) for x in re.findall(r"freeze_start: ([\d.]+)", t)]
    return {"negros": negros, "congelados": quietos}


def palabras_perdidas(esperadas: list[dict], oidas: list[dict], juntas: list[float], radio: float = 1.2) -> list[dict]:
    """Vuelve a escuchar el resultado: palabras que debían estar junto a un corte y ya no se entienden."""
    a, b = [normal(p["texto"]) for p in esperadas], [normal(p["texto"]) for p in oidas]
    out = []
    for op, i0, i1, j0, j1 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op not in ("delete", "replace"):
            continue
        for i in range(i0, i1):
            p = esperadas[i]
            if len(a[i]) < 3 or (op == "replace" and any(SequenceMatcher(None, a[i], x).ratio() > 0.6 for x in b[j0:j1])):
                continue
            j = min(juntas, key=lambda t: min(abs(t - p["inicio"]), abs(t - p["fin"])), default=None)
            if j is not None and min(abs(j - p["inicio"]), abs(j - p["fin"])) < 0.25:
                out.append({"t": round(j, 2), "palabra": p["texto"]})
    return out


def duraciones(video: Path) -> tuple[float, float]:
    f = lambda s: float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", s, "-show_entries", "stream=duration",
                                        "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.split()[0])
    return f("v:0"), f("a:0")


def color(video, planos: list[dict], por_camara: int = 6, esperado: dict | None = None) -> dict:
    """Cada rostro, el suyo en todas las cámaras: mide la piel en el video YA terminado.
    `esperado` {cámara: Lab}: a dónde iba cada una; dos personas distintas pueden ser distintas."""
    from ..color import piel
    from . import vista
    ts = {}
    for p in planos:
        d = p["cuadros"] / p.get("fps", 24000 / 1001)
        if p["camara"] >= 0 and d > 1.5:
            ts.setdefault(p["camara"], []).append(p["sale"] + d * 0.35)
            if d > 8:
                ts[p["camara"]].append(p["sale"] + d * 0.75)
    med = {}
    for c, t in ts.items():
        t = [t[i] for i in np.unique(np.linspace(0, len(t) - 1, por_camara).astype(int))]
        m = [piel.a_lab(x) for im, cs in vista.caras_en(str(video), t, con_imagen=True) for k in cs
             if (x := piel.muestra(im / 255.0, k)) is not None]
        m = [x for x in m if 8 < x[0] < 92]
        if len(m) >= min(3, len(t)):      # una sola muestra puede ser una olla que parecía cara
            med[c] = np.median(m, axis=0)
    v = [x - np.asarray((esperado or {}).get(c, 0.0)) for c, x in med.items()]
    brillo = max((abs(a[0] - b[0]) for a in v for b in v), default=0.0)
    tono = max((float(np.hypot(*(a[1:] - b[1:]))) for a in v for b in v), default=0.0)
    return {"caras": {str(c + 1): [round(float(z), 1) for z in x] for c, x in med.items()},
            "brillo": round(float(brillo), 1), "tono": round(tono, 1), "bien": bool(brillo <= COLOR_BRILLO and tono <= COLOR_TONO)}
