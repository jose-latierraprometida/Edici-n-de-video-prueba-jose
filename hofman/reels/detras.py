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

from .zona import ALTO, TITULO

ENTRA = 0.30          # fundido de entrada (s)
SALE = 0.25           # fundido de salida si el plano sigue después de la frase
QUEDA = 0.8           # tiempo que el título se queda tras la última palabra, si el plano sigue
MARGEN_SUP = TITULO / ALTO     # fracción del alto: zona segura de Instagram y cinta arriba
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


def arco_de(marca: dict, arcos: list[str]) -> dict:
    """Los colores del arco están en la marca que lo tiene como símbolo. A otra marca no se le presta."""
    if arcos and not marca.get("arco"):
        raise SystemExit(f"El arco con sol es un símbolo propio de otra marca: {marca.get('nombre', 'este proyecto')} no lo tiene en marca.toml ([arco]).")
    return {k: marca["arco"][k] for k in ("tinta", "acento", "tinta_clara") if k in marca["arco"]} if arcos else {}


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


def dibujar(renglones: list[str], fuente, w: int, h: int, color: str, techo: int, salida: Path,
            anchos=None, espacios=None, asoma: float = 0.35, junta: float = 0.10) -> Path:
    """PNG transparente del tamaño del video con los renglones grandes, centrados, arriba.
    `techo`: fila más alta a la que llega la cabeza; el título se apoya un poco detrás de ella.
    `fuente` puede ser una lista (una letra por renglón); `anchos`: cuánto del cuadro ocupa cada renglón;
    `espacios`: interletrado de cada uno, en fracción del tamaño (-0.03 = apenas más cerrado);
    `asoma`: qué parte del último renglón queda detrás de la cabeza; `junta`: aire entre renglones (negativo: se encajan)."""
    from PIL import Image, ImageDraw, ImageFont
    n = len(renglones)
    fuentes = list(fuente) if isinstance(fuente, (list, tuple)) else [fuente] * n
    fuentes += [fuentes[-1]] * (n - len(fuentes))
    esp = [*(espacios or []), *[0.0] * n][:n]

    def tinta(texto, ruta, tam, e):              # el renglón ya dibujado y recortado a su tinta
        f = ImageFont.truetype(str(ruta), tam)
        im = Image.new("L", (int(f.getlength(texto) + 3 * tam), int(4 * tam)), 0)
        d, x = ImageDraw.Draw(im), float(tam)
        if e:
            for k, c in enumerate(texto):
                d.text((x, 1.2 * tam), c, font=f, fill=255)
                x += f.getlength(texto[k:k + 2]) - f.getlength(texto[k + 1:k + 2]) + e * tam
        else:
            d.text((x, 1.2 * tam), texto, font=f, fill=255)
        return im.crop(im.getbbox())

    if anchos:
        tams = [int(200 * a * w / tinta(r, f, 200, e).width) for r, f, e, a in zip(renglones, fuentes, esp, [*anchos, *[anchos[-1]] * n])]
    else:
        tams = [int(200 * ANCHO_UTIL * w / max(tinta(r, f, 200, e).width for r, f, e in zip(renglones, fuentes, esp)))] * n
    lineas = [tinta(r, f, t, e) for r, f, t, e in zip(renglones, fuentes, tams, esp)]
    return _apoyar(lineas, w, h, color, techo, salida, asoma, junta)


def _apoyar(lineas, w: int, h: int, color: str, techo: int, salida: Path, asoma: float, junta: float) -> Path:
    """Centra los renglones ya dibujados (en gris: su tinta) y los apoya apenas detrás de la cabeza."""
    from PIL import Image
    inter = int(lineas[-1].height * junta)
    bloque = sum(x.height for x in lineas) + (len(lineas) - 1) * inter
    # el último renglón entra un poco detrás de la cabeza; nunca dentro de la zona de la interfaz
    y = max(int(MARGEN_SUP * h), min(techo + int(asoma * lineas[-1].height) - bloque, int((MARGEN_SUP + 0.05) * h)))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for x in lineas:
        img.paste(Image.new("RGBA", x.size, color), ((w - x.width) // 2, y), x)
        y += x.height + inter
    img.save(salida)
    return salida


def navegador() -> str | None:
    """El navegador sin ventana que trae Remotion."""
    from .subtitulos import _navegador
    base = Path(__file__).resolve().parents[2] / "remotion" / "node_modules" / ".remotion"
    return _navegador() or next((str(p) for p in sorted(base.rglob("chrome-headless-shell")) if p.is_file()), None)


def tinta_js(textos: list[str], js: Path, nombre: str, w: int, ancho: float, opciones: dict | None = None,
             tope: float | None = None, doble: bool = False) -> list[tuple]:
    """Dibuja cada texto con la letra propia de una marca: un .js con `draw<nombre>` y `measure<nombre>` que la hace en SVG.
    Devuelve [(tinta en gris recortada, altura de la mayúscula)]. Sin `tope`, todos a la misma altura y el más largo ocupa
    `ancho` del cuadro; con `tope`, cada uno crece hasta esa altura si cabe. `doble`: imagen al doble de tamaño."""
    import json
    import subprocess
    import tempfile

    from PIL import Image
    alto = int(w * 0.5)
    pagina = f"""<!doctype html><meta charset=utf-8><style>*{{margin:0}}svg{{display:block}}</style><body><script>
{js.read_text(encoding="utf-8")}
</script><script>
const T={json.dumps(textos)}, O={json.dumps(opciones or {})}, W={w}, H={alto}, TOPE={json.dumps(tope)};
const A=T.map(t=>100*{ancho}*W/measure{nombre}(t,{{...O,cap:100}})), M=Math.min(...A);
const C=A.map(a=>TOPE?Math.min(a,TOPE):M); document.title=JSON.stringify(C);
T.forEach((t,i)=>{{const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('width',W);s.setAttribute('height',H);
document.body.appendChild(s);draw{nombre}(s,t,{{...O,x:W/2,y:H/2+C[i]/2,cap:C[i],color:'#000',align:'center',seed:7+i}});}});
</script>"""
    base = [navegador(), "--headless", "--disable-gpu", "--hide-scrollbars"]
    with tempfile.TemporaryDirectory() as t:
        html, png = Path(t) / "l.html", Path(t) / "l.png"
        html.write_text(pagina, encoding="utf-8")
        subprocess.run([*base, "--default-background-color=00000000", "--force-device-scale-factor=2",
                        f"--window-size={w},{alto * len(textos)}", f"--screenshot={png}", html.as_uri()],
                       check=True, capture_output=True, timeout=60)
        dom = subprocess.run([*base, "--dump-dom", html.as_uri()], check=True, capture_output=True, text=True, timeout=60).stdout
        caps = json.loads(dom.split("<title>")[1].split("</title>")[0])
        tinta = Image.open(png).convert("RGBA").getchannel("A")
        if not doble:
            tinta = tinta.resize((w, alto * len(textos)), Image.LANCZOS)      # al doble y reducida: borde limpio
    e = 2 if doble else 1
    lineas = [tinta.crop((0, i * alto * e, w * e, (i + 1) * alto * e)) for i in range(len(textos))]
    return [(x.crop(x.point(lambda v: 255 * (v > 40)).getbbox()), c) for x, c in zip(lineas, caps)]


def dibujar_js(renglones: list[str], js: Path, nombre: str, w: int, h: int, color: str, techo: int, salida: Path,
               ancho: float = 0.82, asoma: float = 0.35, junta: float = 0.35, opciones: dict | None = None) -> Path:
    """El título de detrás con la letra propia de la marca, en mayúsculas."""
    lineas = [x for x, _ in tinta_js([r.upper() for r in renglones], js, nombre, w, ancho, opciones)]
    return _apoyar(lineas, w, h, color, techo, salida, asoma, junta)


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


def aclarar(titulo_png: Path, fondo_png: Path, claro: str, umbral: float = 0.55) -> int:
    """Cada letra que cae sobre algo oscuro (un árbol, una pared) pasa a `claro`, entera, para que el título se lea completo.
    Devuelve cuántas cambió."""
    import cv2
    from PIL import Image
    t = np.asarray(Image.open(titulo_png).convert("RGBA")).copy()
    f = np.asarray(Image.open(fondo_png).convert("L").resize((t.shape[1], t.shape[0])), np.float32) / 255
    n, partes, caja, _ = cv2.connectedComponentsWithStats((t[..., 3] > 40).astype(np.uint8))
    nuevo = np.array([int(claro[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)
    letras = [i for i in range(1, n) if caja[i][4] > 30]
    claras = [i for i in letras if np.median(f[caja[i][1]:caja[i][1] + caja[i][3], caja[i][0]:caja[i][0] + caja[i][2]]) < umbral]
    if len(claras) >= 0.8 * len(letras):     # si casi todas cambian, todas: una letra suelta oscura se pierde
        claras = letras
    cambia = 0
    for i in claras:
        x, y, w, h, _ = caja[i]
        if w and h:
            zona = t[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
            zona[..., :3] = nuevo
            cambia += 1
    Image.fromarray(t).save(titulo_png)
    return cambia


def tinta_de_arco(simbolo: dict, fondo_png: Path, umbral: float = 0.5) -> dict:
    """El arco oscuro no se ve sobre árboles: si donde pasa la línea está oscuro, se dibuja con `tinta_clara`."""
    from PIL import Image
    s = dict(simbolo)
    clara = s.pop("tinta_clara", None)
    f = np.asarray(Image.open(fondo_png).convert("L").resize((1080, 1920)), np.float32) / 255
    linea = np.concatenate([f[300:950, 90:180].ravel(), f[300:950, 900:990].ravel(), f[190:300, 300:780].ravel()])
    if clara and np.median(linea) < umbral:
        s["tinta"], s["clara"] = clara, True
    return s


def quitar_de_subtitulos(palabras: list[dict], titulos: list[dict]) -> list[dict]:
    fuera = {i for t in titulos for i in t["indices"]}
    return [p for i, p in enumerate(palabras) if i not in fuera]


def guardar(titulos: list[dict], ruta: Path):
    ruta.write_text(json.dumps(titulos, ensure_ascii=False, indent=1), encoding="utf-8")
