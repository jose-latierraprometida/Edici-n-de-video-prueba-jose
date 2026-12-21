"""Los pocos puntos que Jose revisa: un solo video corto con cada momento numerado, y sus respuestas.

Cada punto muestra 4 s antes y 3 s después. Lo dudoso lleva una franja; Jose contesta «1 sí, 2 no».
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..color.proceso import linea_concat

ANTES, DESPUES, LARGO_MAX = 4.0, 3.0, 22.0
LETRA = ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _letra(n):
    return ImageFont.truetype(next(p for p in LETRA if Path(p).exists()), n)


def _rotulo(txt1: str, txt2: str, ruta: Path, w=1280, h=720, marca=False):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f1, f2 = _letra(34), _letra(26)
    d.rectangle((0, 0, w, 96), fill=(0, 0, 0, 190))
    d.text((28, 12), txt1, font=f1, fill="white")
    while d.textlength(txt2, font=f2) > w - 60:
        txt2 = txt2[:-2].rstrip("… ") + "…"
    d.text((28, 56), txt2, font=f2, fill=(255, 255, 255, 215))
    if marca:
        d.rectangle((0, 96, w, 106), fill=(230, 60, 60, 255))
        d.text((28, h - 60), "ESTO ES LO DUDOSO", font=f1, fill=(255, 90, 90, 255), stroke_width=3, stroke_fill="black")
    im.save(ruta)


def video(trabajo: Path, salida: Path) -> Path | None:
    r = json.loads((trabajo / "resumen.json").read_text(encoding="utf-8"))
    if not r["puntos"]:
        return None
    tmp = trabajo / "repaso"
    tmp.mkdir(exist_ok=True)
    partes = []
    for p in r["puntos"]:
        fin = min(p["t_fin"], p["t"] + LARGO_MAX)
        a, b = max(p["t"] - ANTES, 0), min(fin + DESPUES, r["duracion_s"])
        n = p["n"]
        t1, t2 = f"Punto {n} de {len(r['puntos'])}  ·  minuto {p['minuto']}  ·  {p['pregunta']}", p["motivo"]
        _rotulo(t1, t2, tmp / f"{n}a.png")
        _rotulo(t1, t2, tmp / f"{n}b.png", marca=True)
        x, y = p["t"] - a, fin - a
        out = tmp / f"{n}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", r["video"],
                        "-i", str(tmp / f"{n}a.png"), "-i", str(tmp / f"{n}b.png"), "-filter_complex",
                        f"[0:v]scale=1280:720,format=yuv420p[v];[v][1:v]overlay=enable='not(between(t,{x:.3f},{y:.3f}))'[k];"
                        f"[k][2:v]overlay=enable='between(t,{x:.3f},{y:.3f})',setpts=PTS-STARTPTS[o]",
                        "-map", "[o]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "96k", "-ar", "48000", str(out)], check=True)
        partes.append(out)
    (tmp / "lista.txt").write_text("".join(linea_concat(p) for p in partes))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "lista.txt"), "-c", "copy",
                    "-movflags", "+faststart", str(salida)], check=True)
    return salida


def responder(trabajo: Path, respuestas: dict[int, bool]) -> int:
    """Pasa las respuestas de Jose («1 sí, 2 no») a decisiones.json. Devuelve cuántas aplicó."""
    ruta = trabajo / "decisiones.json"
    dec = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    r = json.loads((trabajo / "resumen.json").read_text(encoding="utf-8"))
    k = 0
    for p in r["puntos"]:
        if p["n"] not in respuestas or p["fin"] <= p["inicio"]:
            continue
        b = dec.setdefault(str(p["bloque"]), {})
        b["preguntar"] = [q for q in b.get("preguntar", []) if not (
            (p["id"] and q.get("id") == p["id"]) or (q.get("inicio") == p["inicio"] and q.get("fin") == p["fin"]))]
        if p["id"]:
            b.setdefault("aceptar" if respuestas[p["n"]] else "dejar", []).append(p["id"])
        elif respuestas[p["n"]]:
            b.setdefault("quitar", []).append({"inicio": p["inicio"], "fin": p["fin"], "motivo": f"Jose: sí ({p['motivo']})"})
        k += 1
    ruta.write_text(json.dumps(dec, ensure_ascii=False, indent=1), encoding="utf-8")
    return k
