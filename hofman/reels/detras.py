"""Títulos grandes detrás de la persona (efecto «texto detrás del sujeto»).

detras.txt en la carpeta del reel, una frase por línea; «/» separa los renglones:

    Coloreando / Corazones

Cuando la persona dice la frase, el título aparece arriba del video, grande, y la persona queda
delante (máscara de MediaPipe). Los subtítulos de esas palabras no se dibujan: el título ya las dice.
Capas: fondo → título → persona → subtítulos.
"""
import json
import subprocess
from pathlib import Path

import numpy as np

ENTRA = 0.30          # fundido de entrada (s)
SALE = 0.25           # fundido de salida si el plano sigue después de la frase
QUEDA = 0.8           # tiempo que el título se queda tras la última palabra, si el plano sigue
MARGEN_SUP = 0.10     # fracción del alto: zona de la interfaz de Instagram arriba
ANCHO_UTIL = 0.92     # el renglón más largo ocupa este ancho


def leer(ruta: Path) -> list[list[str]]:
    if not ruta.exists():
        return []
    out = []
    for l in ruta.read_text(encoding="utf-8").splitlines():
        l = l.split("#", 1)[0].strip()
        if l and not l.startswith("arco:"):
            out.append([x.strip() for x in l.split("/") if x.strip()])
    return out


def leer_arcos(ruta: Path) -> list[str]:
    """«arco: frase»: un arco y un sol de línea que se dibujan detrás de la persona desde esa frase."""
    ls = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
    return [l.split("#", 1)[0][5:].strip() for l in ls if l.strip().startswith("arco:")]


def _clave(t: str) -> str:
    from .cortes import normal
    return normal(t)


def ubicar(titulos: list[list[str]], palabras: list[dict], tramos: list[dict]) -> list[dict]:
    """Busca cada frase en las palabras de la salida. Devuelve inicio/fin en la salida y el tramo."""
    inicios, s = [], 0.0
    for t in tramos:
        inicios.append(s)
        s += t["fin"] - t["inicio"]
    claves = [_clave(p["texto"]) for p in palabras]
    out = []
    for renglones in titulos:
        frase = [_clave(x) for x in " ".join(renglones).split()]
        for i in range(len(claves) - len(frase) + 1):
            if claves[i:i + len(frase)] == frase:
                a, b = palabras[i]["inicio"], palabras[i + len(frase) - 1]["fin"]
                k = max(j for j, x in enumerate(inicios) if x <= a + 1e-6)
                fin_tramo = inicios[k] + tramos[k]["fin"] - tramos[k]["inicio"]
                fin = fin_tramo if fin_tramo - b < QUEDA + SALE + 0.3 else b + QUEDA + SALE
                out.append({"renglones": renglones, "inicio": round(max(a - 0.1, inicios[k]), 3),
                            "fin": round(fin, 3), "tramo": k, "desde_tramo": inicios[k],
                            "corte": fin >= fin_tramo - 1e-3, "indices": list(range(i, i + len(frase)))})
                break
        else:
            print(f"Título detrás: no encontré «{' '.join(renglones)}» en el reel.")
    return out


def dibujar(renglones: list[str], fuente: Path, w: int, h: int, color: str, techo: int, salida: Path) -> Path:
    """PNG transparente del tamaño del video con los renglones grandes, centrados, arriba.
    `techo`: fila más alta a la que llega la cabeza; el título se apoya un poco detrás de ella."""
    from PIL import Image, ImageDraw, ImageFont
    def medir(tam):
        f = ImageFont.truetype(str(fuente), tam)
        cajas = [f.getbbox(r) for r in renglones]
        return f, cajas
    tam = 400
    f, cajas = medir(tam)
    mayor = max(c[2] - c[0] for c in cajas)
    tam = int(tam * ANCHO_UTIL * w / mayor)
    f, cajas = medir(tam)
    alto_r = max(c[3] - c[1] for c in cajas)
    inter = int(alto_r * 0.10)
    bloque = len(renglones) * alto_r + (len(renglones) - 1) * inter
    # el último renglón entra un 35 % detrás de la cabeza; nunca dentro de la zona de la interfaz
    y0 = max(int(MARGEN_SUP * h), min(techo + int(0.35 * alto_r) - bloque, int(0.18 * h)))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for n, (r, c) in enumerate(zip(renglones, cajas)):
        x = (w - (c[2] - c[0])) // 2 - c[0]
        y = y0 + n * (alto_r + inter) - c[1]
        d.text((x, y), r, font=f, fill=color)
    img.save(salida)
    return salida


def techo_persona(mascara: Path, desde: float, dur: float, filtro: str, w: int, h: int) -> int:
    """Fila más alta (en el video final) que toca la persona durante el título."""
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", f"{desde:.3f}", "-t", f"{dur:.3f}", "-i", str(mascara),
           "-vf", f"{filtro},scale={w // 4}:{h // 4},format=gray", "-f", "rawvideo", "-"]
    crudo = subprocess.run(cmd, capture_output=True, check=True).stdout
    m = np.frombuffer(crudo, np.uint8).reshape(-1, h // 4, w // 4)
    # una fila cuenta como persona si la cubre al menos un 3 % del ancho en algún fotograma
    # (así una hoja o una palma que la máscara confunda no corre el título)
    cubierta = ((m > 128).sum(axis=2) >= 0.03 * m.shape[2]).any(axis=0)
    filas = np.where(cubierta)[0]
    return int(filas[0] * 4) if len(filas) else h // 3


def color_legible(video_png: Path, colores: dict, zona: tuple[int, int, int, int]) -> str:
    """Elige entre los colores de la marca el de más contraste con el fondo de la zona del título."""
    from PIL import Image
    img = np.asarray(Image.open(video_png).convert("RGB"), np.float32) / 255
    x0, y0, x1, y1 = zona
    fondo = img[y0:y1, x0:x1].reshape(-1, 3).mean(0)

    def lum(c):
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    lf = lum(fondo)
    mejor, puntaje = "#FFFFFF", 0
    for nombre, hexa in colores.items():
        c = np.array([int(hexa[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255
        lc = lum(c)
        contraste = (max(lf, lc) + 0.05) / (min(lf, lc) + 0.05)
        if contraste > puntaje:
            mejor, puntaje = hexa, contraste
    return mejor


def quitar_de_subtitulos(palabras: list[dict], titulos: list[dict]) -> list[dict]:
    fuera = {i for t in titulos for i in t["indices"]}
    return [p for i, p in enumerate(palabras) if i not in fuera]


def guardar(titulos: list[dict], ruta: Path):
    ruta.write_text(json.dumps(titulos, ensure_ascii=False, indent=1), encoding="utf-8")
