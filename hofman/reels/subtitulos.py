"""Subtítulos al estilo de la marca: grupos de 2 a 4 palabras con la palabra activa resaltada.

Se dibujan con Remotion (carpeta remotion/) como una capa transparente que ffmpeg pone sobre el video.
El estilo sale de la sección [subtitulos] de proyectos/<p>/marca.toml.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ..proyecto import RAIZ, Proyecto
from .zona import SUBTITULOS

REMOTION = RAIZ / "remotion"

ESTILOS = RAIZ / "estilos"

ESTILO_BASE = {
    "fuente": "Inter", "peso": 800, "tamano": 88, "color": "#FFFFFF", "color_activo": "#FFD54A",
    "fondo_activo": "", "borde_color": "#000000", "borde": 0, "sombra": True, "sombra_fuerza": 1.0, "velo": 0.5, "posicion_y": SUBTITULOS,
    "mayusculas": False, "animacion": "pop",   # "pop" | "cine" (cada palabra sube cuando se dice) | "ninguna"
    "trazo": "",         # color del trazo a mano bajo los acentos (solo con "cine"); "" = el del acento
    # agrupación
    "max_palabras": 3, "max_letras": 18, "pausa_corte": 0.35,
    # acentos: palabras o frases de énfasis con la tipografía de acento de la marca
    # acento_origen: "fuente" (se dibuja con el archivo de fuente) o "canva" (imagen PNG transparente
    # hecha en Canva, cuando la licencia de la fuente solo cubre su uso dentro de Canva)
    "acento_origen": "fuente",
    "acento_fuente": "", "acento_peso": 400, "acento_color": "", "acento_escala": 1.35, "acento_mayusculas": True,
}

EXT_FUENTES = (".otf", ".ttf", ".woff2", ".woff")


def estilos_disponibles() -> list[str]:
    return sorted(p.stem for p in ESTILOS.glob("*.toml"))


def cargar_estilo(nombre: str) -> dict:
    import tomllib
    ruta = ESTILOS / f"{nombre}.toml"
    if not ruta.exists():
        raise SystemExit(f"No existe el estilo «{nombre}». Disponibles: {', '.join(estilos_disponibles())}")
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    datos.pop("paleta", None)
    return datos


def estilo_de(proyecto: Proyecto, estilo: str | None = None) -> dict:
    """Base neutra → estilo general (estilos/<nombre>.toml) → tipografía y [subtitulos] de la marca.
    Con `estilo` explícito (p. ej. --estilo old-money) se usa ese estilo encima de la base, sin la marca."""
    e = dict(ESTILO_BASE)
    sub = dict(proyecto.marca.get("subtitulos", {}))
    nombre = estilo or sub.pop("estilo", None)
    if nombre:
        e.update(cargar_estilo(nombre))
    if estilo:
        e["_carpeta_fuentes"] = str(proyecto.carpeta / "fuentes") if proyecto.carpeta else ""
        return e
    tipo = proyecto.marca.get("tipografia", {})
    if tipo.get("titulos"):
        e["fuente"] = tipo["titulos"]
    if tipo.get("acento"):
        e["acento_fuente"] = tipo["acento"]
    e.update(sub)
    e["_carpeta_fuentes"] = str(proyecto.carpeta / "fuentes") if proyecto.carpeta else ""
    return e


def _clave(t: str) -> str:
    return re.sub(r"[^\wáéíóúüñ]", "", t.lower())


def leer_acentos(ruta: Path) -> list[list[str]]:
    """acentos.txt: una palabra o frase por línea (las elige Claude o Jose).
    «era un > regalo»: lo de antes del signo va pequeño arriba y lo de después, grande.
    «es un > sueño < uno estar en paz»: además, lo que sigue va pequeño debajo."""
    if not ruta.exists():
        return []
    return [[x if x in "><" else _clave(x) for x in l.split()] for l in ruta.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]


def marcar_acentos(palabras: list[dict], acentos: list[list[str]]) -> list[dict]:
    """Marca con «acento»: n las palabras que forman cada frase de acento (n distingue frases seguidas)."""
    claves = [_clave(w["texto"]) for w in palabras]
    n = 0
    for frase in acentos:
        chicas = frase.index(">") if ">" in frase else 0
        grandes = [x for x in frase if x != ">"]
        abajo = grandes.index("<") if "<" in grandes else len(grandes)
        frase = [x for x in grandes if x != "<"]
        if not frase:
            continue
        for i in range(len(palabras) - len(frase) + 1):
            if claves[i:i + len(frase)] == frase and all("acento" not in palabras[i + k] for k in range(len(frase))):
                n += 1
                for k in range(len(frase)):
                    palabras[i + k]["acento"] = n
                    if k < chicas or k >= abajo:
                        palabras[i + k]["chica"] = True
                    if k >= abajo:
                        palabras[i + k]["abajo"] = True
    return palabras


def callados(t: dict) -> list[list[float]]:
    """Ratos del tramo sin sonido de la toma. `calla`: un segundo (desde ahí hasta el final) o una lista de [desde, hasta]."""
    c = t.get("calla")
    return [] if c is None else c if isinstance(c, list) else [[c, t["fin"]]]


ENLACES = set("y e o que de del en con a al el la los las un una muy mi tu su por para se es".split())
CONECTOR = 0.22          # un «y» o un «para» estirado sobre una pausa no ocupa la pantalla mientras no se dice lo que sigue
MIN_ACENTO = 1.5         # una palabra grande necesita este tiempo para leerse y sentirse


def con_criterio(palabras: list[dict]) -> list[dict]:
    """Una palabra corta que Whisper estiró sobre un silencio aparece justo antes de la siguiente, no sola en pantalla."""
    out = [dict(w) for w in palabras]
    for w, sig in zip(out, out[1:]):
        letras = len(_clave(w["texto"]))
        if letras <= 4 and w["fin"] - w["inicio"] > 0.45 and sig["inicio"] - w["fin"] < 0.1:
            w["inicio"] = round(w["fin"] - CONECTOR - 0.04 * letras, 3)
    return out


def palabras_en_salida(palabras: list[dict], tramos: list[dict]) -> list[dict]:
    """Pasa las palabras de la transcripción al tiempo del video ya cortado."""
    # Cada palabra va al tramo donde cae su punto medio. Si el medio cae en un hueco que el motor
    # quitó dentro de una misma parte (silencio, muletilla), va al tramo vecino con el que más se
    # solapa: Whisper a veces alarga el inicio de una palabra sobre ese silencio (p. ej. «para»
    # marcada 15,62-16,22 cuando suena desde 16,10) y se perdía aunque se oye. En los bordes de
    # las partes del guion se mantiene el punto medio, para no colar palabras que quedaron fuera.
    def solape(w, t):
        return min(w["fin"], t["fin"]) - max(w["inicio"], t["inicio"])

    # El plan ya sabe qué palabras suenan en cada tramo: esa lista manda. Solo se deduce por el tiempo si el
    # plan es de antes, si alguien movió el tramo a mano o si la transcripción es otra.
    listas = {}
    for k, t in enumerate(tramos):
        x = t.get("palabras")
        if isinstance(x, dict) and x.get("total") == len(palabras) and x.get("de") == [t["inicio"], t["fin"]]:
            listas[k] = set(x["i"])
    fijas = {i for s in listas.values() for i in s}

    mejor = {}
    for i, w in enumerate(palabras):
        if len(listas) == len(tramos) or i in fijas:
            continue
        medio = (w["inicio"] + w["fin"]) / 2
        k = next((j for j, t in enumerate(tramos) if t["inicio"] <= medio < t["fin"]), None)
        if k in listas:
            continue  # el plan la quitó de ese tramo
        if k is None:
            for j in range(len(tramos) - 1):
                t0, t1 = tramos[j], tramos[j + 1]
                if t0.get("parte") == t1.get("parte") and t0["fin"] <= medio < t1["inicio"]:
                    k = max((j, j + 1), key=lambda x: solape(w, tramos[x]))
                    if solape(w, tramos[k]) <= 0 or k in listas:
                        k = None
                    break
        if k is not None and not any(a <= medio < b for a, b in callados(tramos[k])):     # donde el tramo calla, tampoco hay subtítulo
            mejor[i] = k
    out, offset = [], 0.0
    for k, t in enumerate(tramos):
        a, b = t["inicio"], t["fin"]
        for i, w in enumerate(palabras):
            if (i in listas[k]) if k in listas else mejor.get(i) == k:
                ini = min(max(w["inicio"], a), b)
                out.append({"texto": w["texto"].strip(),
                            "inicio": round(offset + ini - a, 3),
                            "fin": round(offset + max(min(w["fin"], b), ini) - a, 3),
                            "parte": t.get("parte")})
        offset += b - a
    return out


FUGAZ = 0.3                                  # menos que esto en pantalla no se alcanza a leer


def _sin_fugaces(grupos: list[list[dict]], letras: int, pausa: float) -> list[list[dict]]:
    """Un renglón que pasaría volando («no,» en 0,1 s) o un «y» solo se une al de al lado, si cabe y suenan seguidos."""
    def caben(a, b):
        return not (a[0].get("acento") or b[0].get("acento")) and a[-1].get("parte") == b[0].get("parte") \
            and b[0]["inicio"] - a[-1]["fin"] <= pausa and sum(len(x["texto"]) + 1 for x in a + b) <= letras
    i = 0
    while i < len(grupos):
        g = grupos[i]
        dura = (grupos[i + 1][0]["inicio"] if i + 1 < len(grupos) else g[-1]["fin"] + 0.35) - g[0]["inicio"]
        solo = len(g) == 1 and _clave(g[0]["texto"]) in ENLACES
        if not g[0].get("acento") and (dura < FUGAZ or solo):
            if i and caben(grupos[i - 1], g):
                grupos[i - 1:i + 1] = [grupos[i - 1] + g]
                i -= 1
                continue
            if i + 1 < len(grupos) and caben(g, grupos[i + 1]):
                grupos[i:i + 2] = [g + grupos[i + 1]]
                continue
        i += 1
    return grupos


COLGANTES = ENLACES | set("te me nos lo le cual como esa ese esta este estos esas unos unas sus sin mis".split())
ESPERA = 0.7                                 # hasta esta pausa, la palabra que quedó colgando se va con lo que sigue


def _sin_colgantes(grupos: list[list[dict]], letras: int) -> list[list[dict]]:
    """Ningún renglón termina en «de», «que» o «para que»: esas palabras se van con lo que sigue (también encima de la palabra grande)."""
    for a, b in zip(grupos, grupos[1:]):
        if a[0].get("acento") or b[0]["inicio"] - a[-1]["fin"] > ESPERA or a[-1].get("parte") != b[0].get("parte") \
                or (b[0].get("acento") and not b[0].get("chica")):
            continue
        pasa = []
        while a and _clave(a[-1]["texto"]) in COLGANTES and a[-1]["texto"][-1:].isalpha():
            pasa.insert(0, a.pop())
        if pasa and sum(len(w["texto"]) + 1 for w in pasa + ([w for w in b if w.get("chica") and not w.get("abajo")] if b[0].get("acento") else b)) > letras:
            a += pasa
            continue
        for w in pasa:
            w["inicio"] = max(w["inicio"], b[0]["inicio"] - 0.3)
            w["fin"] = max(w["fin"], w["inicio"] + 0.01)
            if b[0].get("acento"):
                w.update(acento=True, chica=True)
        b[:0] = pasa
    return [g for g in grupos if g]


def agrupar(palabras: list[dict], max_palabras=3, max_letras=18, pausa_corte=0.35, duracion=None) -> list[dict]:
    grupos, actual = [], []
    palabras = con_criterio(palabras)
    for i, w in enumerate(palabras):
        if actual and actual[-1].get("acento") != w.get("acento"):
            grupos.append(actual)  # una frase de acento va sola en pantalla
            actual = []
        if actual and w.get("acento"):
            actual.append(w)
            continue
        if actual:
            letras = sum(len(x["texto"]) + 1 for x in actual) + len(w["texto"])
            pausa = w["inicio"] - actual[-1]["fin"]
            cierre = actual[-1]["texto"][-1:] in ".,;:!?…"
            otra_parte = actual[-1].get("parte") != w.get("parte")  # no juntar partes del guion
            corta = pausa > pausa_corte or cierre or otra_parte
            if len(actual) >= max_palabras or letras > max_letras or corta:
                pasa = []                    # «que», «y muy»… se van con lo que sigue: nunca cierran un renglón
                while not corta and len(actual) > 1 and _clave(actual[-1]["texto"]) in ENLACES:
                    pasa.insert(0, actual.pop())
                grupos.append(actual)
                actual = pasa
        actual.append(w)
    if actual:
        grupos.append(actual)
    grupos = _sin_fugaces(_sin_colgantes(grupos, max_letras + 4), max_letras + 6, pausa_corte)
    out = []
    for i, g in enumerate(grupos):
        fin = g[-1]["fin"] + 0.35
        if g[0].get("acento"):               # la palabra grande se queda si después hay una pausa
            fin = max(fin, next((w["inicio"] for w in g if not w.get("chica")), g[0]["inicio"]) + MIN_ACENTO)
        if i + 1 < len(grupos):
            fin = min(fin, grupos[i + 1][0]["inicio"])
        if duracion:
            fin = min(fin, duracion)
        out.append({"inicio": g[0]["inicio"], "fin": round(max(fin, g[-1]["fin"]), 3),
                    "acento": bool(g[0].get("acento")),
                    "palabras": [{k: w[k] for k in ("texto", "inicio", "fin", "chica", "abajo") if k in w} for w in g]})
    return acentos_completos(out, duracion)


ESCRIBE, ESCRIBE_MIN = (0.6, 1.15), 0.45     # lo que tarda en escribirse la palabra grande; con prisa, el mínimo
LEIDA = 0.8                                  # ya escrita del todo, se queda quieta al menos esto antes de empezar a irse
SALE = 0.22                                  # lo que tarda en irse (igual en SubtitulosMano.tsx y SubtitulosCine.tsx)
CABE = 0.45                                  # menos que esto entre terminar de escribirse y desaparecer: no va en grande
CEDE = 0.6                                   # lo más que se atrasa el renglón siguiente para dejarla terminar


def acentos_completos(grupos: list[dict], duracion: float | None = None) -> list[dict]:
    """Ninguna palabra grande se borra antes de terminar de escribirse y leerse. Deja en cada una `escribe`: [cuándo empieza, cuánto tarda].
    En orden: usa el silencio que sigue, se escribe más rápido, empieza un poco antes y, si aún falta, el renglón siguiente espera."""
    for i, g in enumerate(grupos):
        if not g.get("acento"):
            continue
        grandes = [w for w in g["palabras"] if not w.get("chica")] or g["palabras"]
        abajo = [w for w in g["palabras"] if w.get("abajo")]
        a = grandes[0]["inicio"] - 0.1
        d = min(max(grandes[-1]["fin"] - a, ESCRIBE[0]), ESCRIBE[1])
        sig = grupos[i + 1] if i + 1 < len(grupos) else None
        tope = sig["inicio"] if sig else duracion or float("inf")
        falta = lambda: max(a + d + LEIDA, abajo[-1]["inicio"] + 0.4 + 0.5 if abajo else 0) + SALE - g["fin"]
        if falta() > 0:
            g["fin"] = min(g["fin"] + falta(), max(tope, g["fin"]))
        if falta() > 0:
            d = max(ESCRIBE_MIN, d - falta())
        if falta() > 0:
            a = max(min(a, g["inicio"]), a - falta(), a - 0.25)
        if falta() > 0 and sig:
            ultimo = sig["fin"] - (MIN_ACENTO if sig.get("acento") else 0.5)
            g["fin"] = round(max(g["fin"], min(g["fin"] + min(falta(), CEDE), ultimo)), 3)
            sig["inicio"] = max(sig["inicio"], g["fin"])
        g["fin"], g["escribe"] = round(g["fin"], 3), [round(a, 3), round(d, 3)]
        if g["fin"] - a - d < CABE - 1e-6:             # ni así se alcanza a leer: mejor un renglón normal que una palabra a medias
            g["acento"] = False
            del g["escribe"]
            for w in g["palabras"]:
                w.pop("chica", None), w.pop("abajo", None)
    return grupos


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


def _buscar_local(familia: str, carpeta: str) -> list[Path]:
    """Archivos de fuente del proyecto (proyectos/<p>/fuentes/) cuyo nombre empieza por la familia."""
    if not carpeta or not Path(carpeta).is_dir():
        return []
    clave = familia.lower().replace(" ", "").replace("_", "")
    out = []
    for p in Path(carpeta).iterdir():
        if p.suffix.lower() not in EXT_FUENTES:
            continue
        # «StingerFitTrial-Bold» → familia «stingerfit» (sin «trial»), estilo «bold»
        fam = p.stem.split("-")[0].lower().replace(" ", "").replace("_", "")
        fam = re.sub(r"(trial|demo|personaluse)$", "", fam)
        if fam == clave:
            out.append(p)
    return sorted(out)


def _fuentes_publicas(familia: str, carpeta_proyecto: str = "") -> list[dict]:
    destino = REMOTION / "public" / "fuentes"
    destino.mkdir(parents=True, exist_ok=True)
    locales = _buscar_local(familia, carpeta_proyecto)
    if locales:
        out = []
        for f in locales:
            n = f.stem.split("-", 1)[1].lower() if "-" in f.stem else "regular"
            if "italic" in n:
                continue
            shutil.copy(f, destino / f.name)
            # el peso se deduce del nombre del archivo (Bold, Black…); si no dice, «normal»
            peso = next((v for k, v in (("thin", 100), ("extralight", 200), ("light", 300), ("medium", 500),
                                        ("semibold", 600), ("extrabold", 800), ("black", 900), ("heavy", 900),
                                        ("bold", 700)) if k in n), 400)
            out.append({"familia": familia, "peso": str(peso), "archivo": f"fuentes/{f.name}"})
        return out
    from ..fuentes import descargar
    try:
        archivos = descargar(familia)
    except SystemExit:
        raise SystemExit(f"No encuentro la fuente «{familia}». Pon el archivo (.otf, .ttf o .woff2) en "
                         f"{carpeta_proyecto or 'proyectos/<proyecto>/fuentes/'}")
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


def publico_minimo(archivos: list[str]) -> Path:
    """Carpeta pública solo con esos archivos: Remotion copia la suya entera en cada dibujo y la de las piezas pesa gigas."""
    d = Path.home() / ".cache" / "hofman" / "publico_base"
    d.mkdir(parents=True, exist_ok=True)
    for f in archivos:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REMOTION / "public" / f, d / f)
    return d


def frases_de_acento(grupos: list[dict]) -> list[str]:
    return [" ".join(w["texto"] for w in g["palabras"]) for g in grupos if g.get("acento")]


def asignar_imagenes_canva(grupos: list[dict], carpeta: Path) -> list[dict]:
    """Cada grupo de acento n (1, 2…) usa carpeta/acentos/n.png: 1080x1920 transparente, texto centrado."""
    destino = REMOTION / "public" / "acentos"
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    faltan = []
    for n, g in enumerate((g for g in grupos if g.get("acento")), start=1):
        png = carpeta / "acentos" / f"{n}.png"
        if not png.exists():
            faltan.append(f"  {png}  ←  «{' '.join(w['texto'] for w in g['palabras'])}»")
            continue
        shutil.copy(png, destino / f"{n}.png")
        g["imagen"] = f"acentos/{n}.png"
    if faltan:
        raise SystemExit("Faltan los acentos hechos en Canva (PNG 1080x1920, fondo transparente, texto centrado):\n"
                         + "\n".join(faltan))
    return grupos


def trazos_js(texto: str, js: str, track: float, peso: float) -> list[dict]:
    """El camino de la mano en cada letra (`X:{w:88,d:'M…'}`, mayúscula de 100): [{d, x, largo}] en el orden en que se escribe.
    Si la letra de la marca no viene hecha de trazos, lista vacía y la palabra se descubre de una pasada."""
    import re
    g = {a.strip("'"): (float(w), d) for a, w, d in re.findall(r"^\s*('?.'?):\{w:([\d.]+),d:'([^']*)'", js, re.M)}
    tilde = {a: (b, d) for a, b, d in re.findall(r"'(.)':\['(.)','([^']*)'\]", js)}
    out, x = [], 0.0
    for c in texto:
        letra, extra = tilde.get(c, (c, ""))
        if letra not in g:
            if c != " " and not c.isspace():
                return []
            w, d = g.get(" ", (34.0, ""))
        else:
            w, d = g[letra]
        for sub in re.findall(r"M[^M]*", f"{d} {extra}"):
            n = [float(q) for q in re.findall(r"-?\d+(?:\.\d+)?", sub)]
            out.append({"d": sub.strip(), "x": round(x + peso / 2, 1), "largo": round(max(25.0, sum(abs(n[i + 2] - n[i]) + abs(n[i + 3] - n[i + 1]) for i in range(0, len(n) - 3, 2))), 1)})
        x += w + peso + (0 if c == " " else track)
    return out


def letra_de_marca(grupos: list[dict], estilo: dict) -> list[dict]:
    """Con `acento_js` en la marca, la palabra grande se dibuja con su letra propia (ver detras.tinta_js), en mayúsculas."""
    con = [g for g in grupos if g.get("acento")] if estilo.get("acento_js") else []
    if not con:
        return grupos
    from PIL import Image

    from .detras import tinta_js
    textos = [re.sub(r"[.,;:]$", "", " ".join(w["texto"] for w in g["palabras"] if not w.get("chica"))).upper() for g in con]
    hechas = tinta_js(textos, Path(estilo["_carpeta_fuentes"]) / estilo["acento_js"], estilo["acento_nombre"], 1080,
                      estilo.get("acento_ancho", 0.8), estilo.get("acento_opciones"), estilo.get("acento_tope", 118), doble=True)
    a_mano = estilo.get("animacion") in ("poema", "tinta", "pelicula")
    js = (Path(estilo["_carpeta_fuentes"]) / estilo["acento_js"]).read_text(encoding="utf-8") if a_mano else ""
    for g, t, (tinta, cap) in zip(con, textos, hechas):
        f = f"acentos/js_{hashlib.sha1((t + estilo['color'] + str(cap) + str(estilo.get('acento_opciones'))).encode()).hexdigest()[:14]}.png"
        (REMOTION / "public" / f).parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGBA", tinta.size, estilo["color"])
        im.putalpha(tinta)
        im.save(REMOTION / "public" / f)
        g["letra"] = {"archivo": f, "w": tinta.width / 2, "h": tinta.height / 2, "cap": round(cap, 2), "texto": t}
        if a_mano:
            op = estilo.get("acento_opciones") or {}
            g["letra"]["trazos"] = trazos_js(t, js, op.get("track", 24), op.get("weight", 16))
    return grupos


def renderizar_capa(grupos: list[dict], estilo: dict, ancho: int, alto: int, fps: float,
                    duracion: float, salida: Path) -> Path:
    """Capa transparente (ProRes 4444 con alfa) con los subtítulos."""
    _preparar_remotion()
    letra_de_marca(grupos, estilo)
    fuentes = _fuentes_publicas(estilo["fuente"], estilo.get("_carpeta_fuentes", ""))
    hay_acentos = any(g.get("acento") for g in grupos)
    if hay_acentos and estilo.get("acento_origen") != "canva":
        if not estilo.get("acento_fuente"):
            raise SystemExit("Hay acentos pero la marca no tiene tipografía de acento: añade "
                             "acento = \"Nombre\" en [tipografia] de marca.toml.")
        fuentes += _fuentes_publicas(estilo["acento_fuente"], estilo.get("_carpeta_fuentes", ""))
    props = {
        "fuentes": fuentes,
        "ancho": ancho, "alto": alto, "fps": fps, "duracion_s": duracion,
        "estilo": {k: estilo[k] for k in ("fuente", "peso", "tamano", "color", "color_activo", "fondo_activo",
                                          "borde_color", "borde", "sombra", "sombra_fuerza", "velo", "posicion_y", "mayusculas", "animacion", "trazo",
                                          "acento_fuente", "acento_peso", "acento_color", "acento_escala",
                                          "acento_mayusculas")},
        "grupos": grupos,
    }
    salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_props = salida.with_suffix(".json")
    ruta_props.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = ["npx", "remotion", "render", "src/index.ts", "Subtitulos", str(salida.resolve()),
           f"--props={ruta_props.resolve()}", "--codec=prores", "--prores-profile=4444",
           "--pixel-format=yuva444p10le", "--image-format=png", "--log=error",
           f"--public-dir={publico_minimo([f['archivo'] for f in fuentes] + [g['imagen'] for g in grupos if g.get('imagen')] + [g['letra']['archivo'] for g in grupos if g.get('letra')])}"]
    nav = _navegador()
    if nav:
        cmd.append(f"--browser-executable={nav}")
    subprocess.run(cmd, cwd=REMOTION, check=True)
    return salida
