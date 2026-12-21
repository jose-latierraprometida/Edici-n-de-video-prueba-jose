"""Guion: elegir y reordenar fragmentos del video (p. ej. empezar con la mejor frase como gancho).

guion.txt en la carpeta del reel, una parte por línea, en el orden del reel final:
    2:23.1-2:28.1   gancho          # tiempos en segundos o mm:ss del video original
    9.9-32.6        el regalo
Dentro de cada parte se aplican los cortes normales (silencios, muletillas, tartamudeos).
"""
import re
from pathlib import Path

from .cortes import anotar_palabras, planificar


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
    tramos, descartes, revisar, tomas = [], [], [], []
    salida = 0.0
    for k, p in enumerate(partes):
        sub = [w for w in palabras if p["inicio"] <= (w["inicio"] + w["fin"]) / 2 <= p["fin"]]
        if not sub:
            raise SystemExit(f"La parte «{p['nombre']}» ({p['inicio']}-{p['fin']}) no tiene palabras.")
        plan = planificar(sub, mapa, duracion_total=p["fin"] + 0.3, **opciones)
        prim = plan["tramos"][0] if plan["tramos"] else None
        # Nunca tomar un pedazo de la palabra vecina que quedó fuera de la parte
        antes = [w["fin"] for w in palabras if w["fin"] <= sub[0]["inicio"] and w not in sub]
        despues = [w["inicio"] for w in palabras if w["inicio"] >= sub[-1]["fin"] and w not in sub]
        if prim and antes:
            prim["inicio"] = round(max(prim["inicio"], max(antes) + 0.02), 3)
            if mapa is not None and sub[0]["inicio"] - max(antes) < 1.0:
                # habla de corrido: cortar en el punto más silencioso entre las dos palabras
                prim["inicio"] = mapa.valle(prim["inicio"], 0.6, limite_izq=max(antes), limite_der=sub[0]["inicio"])
        ult = plan["tramos"][-1] if plan["tramos"] else None
        if ult and despues:
            ult["fin"] = round(min(ult["fin"], min(despues) - 0.02), 3)
            if mapa is not None and min(despues) - sub[-1]["fin"] < 1.0:
                ult["fin"] = mapa.valle(ult["fin"], 0.6, limite_izq=sub[-1]["fin"], limite_der=min(despues))
        # Si el primer tramo arranca antes del inicio del guion y en ese pedazo no hay voz
        # (ruido, alguien mirando al camarógrafo), empieza donde dice el guion.
        if prim and mapa is not None and prim["inicio"] < p["inicio"] < prim["fin"] \
                and not mapa.hay_sonido(prim["inicio"], p["inicio"], min_dur=0.12):
            prim["inicio"] = round(p["inicio"], 3)
        p["inicio_salida"] = round(salida, 3)
        for t in plan["tramos"]:
            t["parte"] = k
            tramos.append(t)
            salida += t["fin"] - t["inicio"]
        p["fin_salida"] = round(salida, 3)
        descartes += plan["descartes"]
        revisar += plan["revisar"]
        tomas += plan["tomas"]
    anotar_palabras(tramos, len(palabras))  # los bordes de cada parte se ajustaron arriba
    original = max(w["fin"] for w in palabras)
    return {"tramos": tramos, "descartes": descartes, "revisar": revisar, "tomas": tomas, "partes": partes,
            "duracion_original_s": round(original, 2), "duracion_final_s": round(salida, 2)}
