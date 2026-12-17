"""Guion: elegir y reordenar fragmentos del video (p. ej. empezar con la mejor frase como gancho).

guion.txt en la carpeta del reel, una parte por línea, en el orden del reel final:
    2:23.1-2:28.1   gancho          # tiempos en segundos o mm:ss del video original
    9.9-32.6        el regalo
Dentro de cada parte se aplican los cortes normales (silencios, muletillas, tartamudeos).
"""
import re
from pathlib import Path

from .cortes import planificar


def _seg(t: str) -> float:
    t = t.strip()
    if ":" in t:
        m, s = t.split(":", 1)
        return int(m) * 60 + float(s)
    return float(t)


def leer_guion(ruta: Path) -> list[dict]:
    partes = []
    for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        linea = linea.split("#", 1)[0].strip()
        if not linea:
            continue
        m = re.match(r"^([\d:.]+)\s*-\s*([\d:.]+)\s*(.*)$", linea)
        if not m:
            raise SystemExit(f"{ruta}:{n}: no entiendo «{linea}». Formato: INICIO-FIN nombre")
        a, b = _seg(m.group(1)), _seg(m.group(2))
        if b <= a:
            raise SystemExit(f"{ruta}:{n}: el fin debe ser mayor que el inicio")
        partes.append({"inicio": a, "fin": b, "nombre": m.group(3).strip() or f"parte {len(partes) + 1}"})
    if not partes:
        raise SystemExit(f"{ruta} está vacío.")
    return partes


def planificar_guion(palabras: list[dict], mapa, partes: list[dict], **opciones) -> dict:
    """Planifica cada parte por separado y las une en el orden del guion."""
    tramos, descartes, revisar = [], [], []
    salida = 0.0
    for k, p in enumerate(partes):
        sub = [w for w in palabras if p["inicio"] <= (w["inicio"] + w["fin"]) / 2 <= p["fin"]]
        if not sub:
            raise SystemExit(f"La parte «{p['nombre']}» ({p['inicio']}-{p['fin']}) no tiene palabras.")
        plan = planificar(sub, mapa, duracion_total=p["fin"] + 0.3, **opciones)
        p["inicio_salida"] = round(salida, 3)
        for t in plan["tramos"]:
            t["parte"] = k
            tramos.append(t)
            salida += t["fin"] - t["inicio"]
        p["fin_salida"] = round(salida, 3)
        descartes += plan["descartes"]
        revisar += plan["revisar"]
    original = max(w["fin"] for w in palabras)
    return {"tramos": tramos, "descartes": descartes, "revisar": revisar, "partes": partes,
            "duracion_original_s": round(original, 2), "duracion_final_s": round(salida, 2)}
