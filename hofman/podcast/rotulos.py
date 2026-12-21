"""Nombres en pantalla: cada persona se presenta una vez, en su primer plano largo."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ..reels.subtitulos import REMOTION, _fuentes_publicas, _navegador, _preparar_remotion

DUR = 4.5


def capa(nombre: str, rol: str, marca: dict, carpeta_fuentes: str, salida: Path) -> Path:
    if salida.exists():
        return salida
    _preparar_remotion()
    fam = marca.get("tipografia", {}).get("cuerpo", "Google Sans")
    col = marca.get("colores", {})
    props = {"texto": nombre, "subtexto": rol, "fondo": "", "color": "#FFFFFF", "duracion_s": DUR,
             "acento": col.get("durazno") or col.get("acento") or "#EBC9A8", "fuente": f"{fam}, Helvetica Neue, sans-serif",
             "fuentes": _fuentes_publicas(fam, carpeta_fuentes)}
    pj = salida.with_suffix(".json")
    pj.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    cmd = ["npx", "remotion", "render", "src/index.ts", "MG-TercioInferior", str(salida.resolve()), f"--props={pj.resolve()}",
           "--width=1920", "--height=1080", "--codec=prores", "--prores-profile=4444", "--pixel-format=yuva444p10le",
           "--image-format=png", "--log=error"]
    if _navegador():
        cmd.append(f"--browser-executable={_navegador()}")
    subprocess.run(cmd, cwd=REMOTION, check=True)
    return salida


def donde(planos: list[dict], tipos: dict) -> dict:
    """{cámara: índice del plano} donde entra cada nombre: el primero de esa persona con tiempo para leerlo."""
    out = {}
    for i, p in enumerate(planos):
        c = p["camara"]
        if tipos.get(c) == "persona" and c not in out and p["cuadros"] / (30000 / 1001) >= DUR + 1.2:
            out[c] = i
    return out
