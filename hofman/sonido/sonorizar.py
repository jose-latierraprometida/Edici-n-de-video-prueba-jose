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


def _pista_a_medida(pista: Path, duracion: float, salida: Path, desde: float = 0.0) -> Path:
    fin = 2.5
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(desde), "-t", f"{duracion:.3f}", "-i", str(pista),
                    "-af", f"aformat=channel_layouts=stereo,aresample={SR},afade=t=in:d=0.4,"
                    f"afade=t=out:st={max(duracion - fin, 0):.3f}:d={fin},loudnorm=I=-20:TP=-4",
                    str(salida)], check=True)
    return salida


def sonorizar(video: Path, carpeta: Path, plan: dict, modo: str, salida: Path,
              pista: Path | None = None, pista_desde: float = 0.0, estilo_musica: str = "emotiva",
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
