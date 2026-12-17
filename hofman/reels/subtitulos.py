"""Subtítulos al estilo de la marca: grupos de 2 a 4 palabras con la palabra activa resaltada.

Se dibujan con Remotion (carpeta remotion/) como una capa transparente que ffmpeg pone sobre el video.
El estilo sale de la sección [subtitulos] de proyectos/<p>/marca.toml.
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from ..proyecto import RAIZ, Proyecto

REMOTION = RAIZ / "remotion"

ESTILO_BASE = {
    "fuente": "Archivo", "peso": 800, "tamano": 88, "color": "#FFFFFF", "color_activo": "#FFD54A",
    "fondo_activo": "", "borde_color": "#000000", "borde": 0, "sombra": True, "posicion_y": 0.70,
    "mayusculas": False, "animacion": "pop",
    # agrupación
    "max_palabras": 3, "max_letras": 18, "pausa_corte": 0.35,
}


def estilo_de(proyecto: Proyecto) -> dict:
    e = dict(ESTILO_BASE)
    tipo = proyecto.marca.get("tipografia", {})
    if tipo.get("titulos"):
        e["fuente"] = tipo["titulos"]
    e.update(proyecto.marca.get("subtitulos", {}))
    return e


def palabras_en_salida(palabras: list[dict], tramos: list[dict]) -> list[dict]:
    """Pasa las palabras de la transcripción al tiempo del video ya cortado."""
    out, offset = [], 0.0
    for t in tramos:
        a, b = t["inicio"], t["fin"]
        for w in palabras:
            medio = (w["inicio"] + w["fin"]) / 2
            if a <= medio < b and w["texto"].strip().lower() not in ("marca",):
                out.append({"texto": w["texto"].strip(),
                            "inicio": round(offset + max(w["inicio"], a) - a, 3),
                            "fin": round(offset + min(w["fin"], b) - a, 3)})
        offset += b - a
    return out


def agrupar(palabras: list[dict], max_palabras=3, max_letras=18, pausa_corte=0.35, duracion=None) -> list[dict]:
    grupos, actual = [], []
    for i, w in enumerate(palabras):
        if actual:
            letras = sum(len(x["texto"]) + 1 for x in actual) + len(w["texto"])
            pausa = w["inicio"] - actual[-1]["fin"]
            cierre = actual[-1]["texto"][-1:] in ".,;:!?…"
            if len(actual) >= max_palabras or letras > max_letras or pausa > pausa_corte or cierre:
                grupos.append(actual)
                actual = []
        actual.append(w)
    if actual:
        grupos.append(actual)
    out = []
    for i, g in enumerate(grupos):
        fin = g[-1]["fin"] + 0.35
        if i + 1 < len(grupos):
            fin = min(fin, grupos[i + 1][0]["inicio"])
        if duracion:
            fin = min(fin, duracion)
        out.append({"inicio": g[0]["inicio"], "fin": round(max(fin, g[-1]["fin"]), 3), "palabras": g})
    return out


def _navegador() -> str | None:
    if os.environ.get("HOFMAN_CHROME"):
        return os.environ["HOFMAN_CHROME"]
    base = Path("/opt/pw-browsers")  # entorno en la nube; en el Mac, Remotion descarga el suyo
    for p in sorted(base.glob("chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell")):
        return str(p)
    return None


def _preparar_remotion():
    if not shutil.which("npx"):
        raise SystemExit("Falta Node.js para los subtítulos. En el Mac: brew install node")
    if not (REMOTION / "node_modules").exists():
        print("Instalando Remotion (solo la primera vez)…")
        subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=REMOTION, check=True)


def _fuentes_publicas(familia: str) -> list[dict]:
    from ..fuentes import descargar
    destino = REMOTION / "public" / "fuentes"
    destino.mkdir(parents=True, exist_ok=True)
    archivos = descargar(familia)
    # Google sirve fuentes variables: el mismo archivo para todos los pesos. Se registra una vez con todo el rango.
    por_hash: dict[str, list] = {}
    for f in archivos:
        por_hash.setdefault(hashlib.md5(f["ruta"].read_bytes()).hexdigest(), []).append(f)
    out = []
    for lista in por_hash.values():
        f = lista[0]
        shutil.copy(f["ruta"], destino / f["ruta"].name)
        pesos = sorted(x["peso"] for x in lista)
        peso = str(pesos[0]) if len(pesos) == 1 else "100 900"
        out.append({"familia": familia, "peso": peso, "archivo": f"fuentes/{f['ruta'].name}"})
    return out


def renderizar_capa(grupos: list[dict], estilo: dict, ancho: int, alto: int, fps: float,
                    duracion: float, salida: Path) -> Path:
    """Capa transparente (ProRes 4444 con alfa) con los subtítulos."""
    _preparar_remotion()
    props = {
        "fuentes": _fuentes_publicas(estilo["fuente"]),
        "ancho": ancho, "alto": alto, "fps": fps, "duracion_s": duracion,
        "estilo": {k: estilo[k] for k in ("fuente", "peso", "tamano", "color", "color_activo", "fondo_activo",
                                          "borde_color", "borde", "sombra", "posicion_y", "mayusculas", "animacion")},
        "grupos": grupos,
    }
    salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_props = salida.with_suffix(".json")
    ruta_props.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = ["npx", "remotion", "render", "src/index.ts", "Subtitulos", str(salida.resolve()),
           f"--props={ruta_props.resolve()}", "--codec=prores", "--prores-profile=4444",
           "--pixel-format=yuva444p10le", "--image-format=png", "--log=error"]
    nav = _navegador()
    if nav:
        cmd.append(f"--browser-executable={nav}")
    subprocess.run(cmd, cwd=REMOTION, check=True)
    return salida
