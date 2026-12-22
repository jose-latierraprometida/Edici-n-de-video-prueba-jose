"""Cinta que pasa de lado a lado sobre el reel (avisos: última fecha, cupos): se dibuja un período y se repite sin costura."""
import math
import re
import subprocess
from pathlib import Path

from .zona import ARRIBA


def dibujar(textos: list[tuple[str, str]], js: Path, nombre: str, fondo: str, adorno: str, alto: int = 78, cap: float = 33,
            opciones: dict | None = None, aire: int = 34):
    """textos: [(texto, color)], con un sol de línea entre uno y otro. Una «o» entre dos números sale pequeña, para que no
    parezca un cero. Devuelve la imagen de un período, a tamaño real (1080 de ancho)."""
    from PIL import Image, ImageDraw

    from .detras import tinta_js
    e = 2
    partes = [(i, p, p == "o") for i, (t, _) in enumerate(textos) for p in re.split(r"(?<=\d) (o) (?=\d)", t)]
    grandes = [p.upper() for _, p, chica in partes if not chica]
    tintas = iter(tinta_js(grandes, js, nombre, 1080, 0.9, opciones, tope=cap, doble=True))
    chica_ = tinta_js(["O"], js, nombre, 1080, 0.9, opciones, tope=cap * 0.6, doble=True)[0][0] if any(c for *_, c in partes) else None
    piezas = [[] for _ in textos]
    for i, _, chica in partes:
        piezas[i].append((chica_, True) if chica else (next(tintas)[0], False))
    sol, junta = round(cap * 1.25) * e, round(cap * 0.62) * e
    largo = [sum(x.width for x, _ in ps) + junta * (len(ps) - 1) for ps in piezas]
    ancho = sum(largo) + len(textos) * (sol + 2 * aire * e)
    ancho += -ancho % (2 * e)                                    # período par: el color no salta al moverse
    im = Image.new("RGBA", (ancho, alto * e), fondo)
    d, x = ImageDraw.Draw(im), aire * e // 2
    base = (alto + cap) / 2 * e                                  # la mayúscula centrada; la tilde sube libre
    for ps, (_, color) in zip(piezas, textos):
        for tinta, chica in ps:
            y = (alto * e - tinta.height) / 2 if chica else base - tinta.height
            im.paste(Image.new("RGBA", tinta.size, color), (x, round(y)), tinta)
            x += tinta.width + junta
        x += aire * e - junta
        cx, cy, r = x + sol / 2, alto * e / 2, sol / 2
        d.ellipse((cx - r * .38, cy - r * .38, cx + r * .38, cy + r * .38), outline=adorno, width=5)
        for i in range(12):
            a, f = i * math.pi / 6, 1 if i % 2 == 0 else .84
            d.line((cx + math.cos(a) * r * .62, cy + math.sin(a) * r * .62, cx + math.cos(a) * r * f, cy + math.sin(a) * r * f), fill=adorno, width=4)
        x += sol + aire * e
    return im.resize((ancho // e, alto), Image.LANCZOS)


def poner(video: Path, cinta: Path, periodo: int, salida: Path, sonido: Path | None = None, y: int = ARRIBA, hasta: float | None = None, paso: int = 4,
          calidad: list[str] | None = None) -> Path:
    """La cinta pasa de derecha a izquierda de principio a fin (`paso` px por cuadro). El sonido se copia tal cual."""
    # `hasta`: segundo en que la cinta se va, desvanecida (el cierre ya trae la fecha)
    corta = f":enable='lt(t,{hasta + .5:.3f})'" if hasta else ""
    sale = f",fade=t=out:st={hasta:.3f}:d=0.45:alpha=1" if hasta else ""
    veces = math.ceil(1080 / periodo) + 1
    f = (f"[1:v]tile={veces}x1:nb_frames={veces},scale=out_color_matrix=bt709:out_range=tv,format=yuva444p10le,loop=-1:1:0,setpts=N/30/TB{sale}[c];"
         f"[0:v][c]overlay=x='-mod(n*{paso},{periodo})':y={y}:shortest=1{corta}:format=yuv420p10[v]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-loop", "1", "-framerate", "30", "-i", str(cinta),
                    *(["-i", str(sonido)] if sonido else []), "-filter_complex", f, "-map", "[v]", "-map", "2:a" if sonido else "0:a?",
                    *(calidad or ["-c:v", "hevc_videotoolbox", "-profile:v", "main10", "-b:v", "16M", "-tag:v", "hvc1"]),
                    "-c:a", "copy", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-movflags", "+faststart", str(salida)], check=True)
    return salida
