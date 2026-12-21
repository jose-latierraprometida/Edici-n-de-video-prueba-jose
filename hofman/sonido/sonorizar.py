"""Paso final de sonido de un reel ya renderizado (el video se copia sin recodificar).

Modos:
  hofman     música compuesta por Hofman + efectos + voz pulida
  pista      una canción con licencia (--pista), recortada al reel con fundido + efectos + voz
  instagram  solo voz pulida + efectos: la canción se agrega en Instagram al publicar
  voz        solo voz pulida
"""
import json
import subprocess
from pathlib import Path

import numpy as np

from . import musica as mu
from .mezcla import mezclar
from .sintesis import SR

MODOS = ("hofman", "pista", "instagram", "voz")


def _duracion(video: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _en_vueltas(x: np.ndarray, unos: list[float], dur: float) -> np.ndarray:
    """Una canción más corta que el video da la vuelta justo en un «uno», con un cruce corto: no se oye la costura."""
    n, c = int(round(dur * SR)), int(0.03 * SR)
    if len(unos) > 3:
        x, k = x[max(int(unos[0] * SR) - c, 0):], int((unos[-1] - unos[0]) * SR)
    else:
        k = len(x) - c
    out = np.zeros((n + len(x), 2), np.float32)
    v = x[: k + c].copy()
    v[:c] *= np.linspace(0, 1, c)[:, None]
    v[-c:] *= np.linspace(1, 0, c)[:, None]
    for t in range(0, n, k):
        out[t:t + len(v)] += v
    return out[:n]


def _pista_a_medida(cancion: Path, duracion: float, salida: Path, desde: float | None = None) -> Path:
    """Sin `desde`, Hofman escoge: entra en un primer tiempo de la parte más fuerte y cierra con la música."""
    from . import pista
    from ..podcast.voz import leer_audio
    x = pista.preparar(cancion, duracion, desde=desde)
    if len(x) < duracion * SR - SR * 0.1:                      # no alcanza
        y = leer_audio(str(cancion), SR)
        x = _en_vueltas(np.repeat(y, 2, 1) if y.shape[1] == 1 else y[:, :2], pista.analizar(cancion)["unos"], duracion)
    m = int(min(2.5, duracion / 3) * SR)
    x = x.copy()
    x[-m:] *= np.linspace(1, 0, m)[:, None] ** 1.5
    cruda = mu.guardar_wav(x, salida.with_name(salida.stem + "_cruda.wav"))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(cruda), "-af", "loudnorm=I=-20:TP=-4", "-ar", str(SR), str(salida)], check=True)
    return salida


def sonorizar(video: Path, carpeta: Path, plan: dict, modo: str, salida: Path,
              pista: Path | None = None, pista_desde: float | None = None, estilo_musica: str = "emotiva",
              efectos: bool = False, nivel_musica: float = -20) -> Path:
    if modo not in MODOS:
        raise SystemExit(f"Modo de música desconocido: {modo}. Opciones: {', '.join(MODOS)}")
    dur = _duracion(video)
    partes = plan.get("partes")
    ruta_grupos = carpeta / "subtitulos.json"
    grupos = json.loads(ruta_grupos.read_text(encoding="utf-8")) if ruta_grupos.exists() else []
    acentos = [g["inicio"] for g in grupos if g.get("acento")]
    musica = sfx = None
    if modo == "hofman":
        m = mu.a_rms(mu.componer(dur, partes, estilo=estilo_musica), nivel_musica)
        musica = mu.guardar_wav(m, carpeta / "musica.wav")
    elif modo == "pista":
        if not pista:
            raise SystemExit("Falta --pista con la canción (con licencia comercial).")
        musica = _pista_a_medida(Path(pista), dur, carpeta / "musica.wav", pista_desde)
    if efectos and modo != "voz":
        e = mu.efectos(dur, partes, acentos)
        pico = np.abs(e).max() or 1
        sfx = mu.guardar_wav(e / pico * 0.35, carpeta / "efectos.wav")
    return mezclar(video, musica, sfx, salida)
