"""Animaciones que caen en la palabra: cuando la persona dice algo, aparece una pieza de motion graphics.

    capas_plan = plan(palabras, pedidos)                          # ubica cada pedido en la voz
    listas = capas(capas_plan, marca, carpeta, 1080, 1920, 30)    # dibuja cada una (ProRes 4444 transparente)
    poner(video, listas, salida)                                  # las pone encima; el audio no se toca

`palabras`: [{"texto", "inicio", "fin"}] en el tiempo del video donde se van a poner.
Un pedido: {"cuando": "tres pasos", "aparicion": 1, "tipo": "Tarjetas", "props": {...}, "dura": s|None, "zona": "abajo"}
Los textos en pantalla vienen siempre en `props`: aquí no se redacta nada.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from .reels.subtitulos import REMOTION, _fuentes_publicas, _navegador, _preparar_remotion

ZONAS = ("arriba", "centro", "abajo", "detras")
ADELANTO = 0.4      # la capa arranca antes de la palabra: la entrada ya aterrizó cuando la palabra suena
SALIDA = 0.7        # lo que tarda en irse
MINIMO = 0.45       # segundos quieta en pantalla, como mínimo, después del último elemento
ESPERA = 14.0       # si un elemento de la lista se nombra más tarde que esto, no se le espera
PARECIDO = 0.82
FPS_REMOTION = 30   # Raiz.tsx dibuja el catálogo a 30; aquí un cuadro dibujado = un cuadro del video

COMUNES = {"texto": "", "subtexto": "", "lado": "", "velo": 1, "peso": 0, "color": "", "acento": "", "superficie": "", "piso": 0}
# valores: todo lo que acepta cada tipo, con su valor vacío (así jamás sale un texto de muestra del catálogo)
TIPOS: dict[str, dict] = {
    "PalabraGigante": {"valores": {"mayusculas": True, "eco": True, "altura": 0, "apoyo": 0, "silueta": ""}, "exige": ["texto"], "zona": "arriba"},
    "Tarjetas": {"valores": {"items": [], "numerar": True}, "exige": ["items"], "lista": "items", "zona": "abajo"},
    "Cifra": {"valores": {"valor": None, "prefijo": "", "sufijo": "", "decimales": 0}, "exige": ["valor"], "zona": "centro"},
    "Comparacion": {"valores": {"izquierda": None, "derecha": None, "entre": "", "gana": "derecha"}, "exige": ["izquierda", "derecha"], "zona": "centro"},
    "Mencion": {"valores": {"imagen": "", "ajuste": "cubrir"}, "exige": ["texto"], "zona": "abajo"},
    "Celular": {"valores": {"medio": "", "es_video": False, "desplazar": 0, "desplazar_en": None, "giro": -20}, "exige": ["medio"], "zona": "centro"},
    "Cita": {"valores": {"resaltar": [], "comillas": True}, "exige": ["texto"], "zona": "centro"},
    "Grafico": {"valores": {"forma": "barras", "datos": [], "prefijo": "", "sufijo": "", "decimales": 0, "resaltar": ""}, "exige": ["datos"], "lista": "datos", "zona": "centro"},
    "Pasos": {"valores": {"pasos": [], "numerar": True}, "exige": ["pasos"], "lista": "pasos", "zona": "centro"},
}
ALIAS = {"barra": ("Grafico", {"forma": "barras"}), "barras": ("Grafico", {"forma": "barras"}), "linea": ("Grafico", {"forma": "linea"})}
MEDIOS = ("imagen", "medio", "silueta")
VIDEO = (".mp4", ".mov", ".m4v", ".webm", ".mkv")

# ---------------------------------------------------------------- encontrar la frase

_NUM = {w: str(i) for i, w in enumerate("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
                                        "dieciseis diecisiete dieciocho diecinueve veinte".split())}
_NUM |= {"treinta": "30", "cuarenta": "40", "cincuenta": "50", "sesenta": "60", "setenta": "70", "ochenta": "80", "noventa": "90",
         "cien": "100", "mil": "1000"}
_VACIAS = set("para como este esta estos estas pero porque desde hasta sobre entre cuando donde todo toda todos todas algo "
              "mucho muy con por que los las del una uno sin".split())


def _fichas(texto: str) -> list[str]:
    """«¡Más del 20 %!» → ["mas", "del", "20", "por", "ciento"]: sin tildes, mayúsculas ni signos; números en cifras."""
    t = unicodedata.normalize("NFD", texto.lower().replace("%", " por ciento "))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", t)
    return [_NUM.get(x, x) for x in re.findall(r"[a-z0-9]+", t)]


class _Voz:
    def __init__(self, palabras: list[dict]):
        self.palabras = palabras
        self.f, self.de = [], []
        for i, w in enumerate(palabras):
            for x in _fichas(w["texto"]):
                self.f.append(x)
                self.de.append(i)

    def lugar(self, i: int, n: int) -> dict:
        a, b = self.de[i], self.de[i + n - 1]
        return {"i": i, "n": n, "inicio": float(self.palabras[a]["inicio"]), "fin": float(self.palabras[b]["fin"]),
                "texto": " ".join(w["texto"].strip() for w in self.palabras[a:b + 1])}

    def exactas(self, frase: list[str], desde: int = 0) -> list[dict]:
        n = len(frase)
        return [self.lugar(i, n) for i in range(desde, len(self.f) - n + 1) if self.f[i:i + n] == frase]

    def parecidas(self, frase: list[str], desde: int = 0, minimo: float = PARECIDO) -> list[dict]:
        """Lugares casi iguales (una letra o una palabrita de más o de menos), sin pisarse, en orden."""
        meta, n, cand = "".join(frase), len(frase), []
        for k in {max(1, n - 1), n, n + 1}:
            for i in range(desde, len(self.f) - k + 1):
                s = "".join(self.f[i:i + k])
                if abs(len(s) - len(meta)) > max(3, len(meta) * 0.5):
                    continue
                r = SequenceMatcher(None, meta, s, autojunk=False).ratio()
                if r >= minimo:
                    cand.append((r, -abs(k - n), -i, k))
        out = []
        for r, _, i, k in sorted(cand, reverse=True):
            if all(-i + k <= x["i"] or -i >= x["i"] + x["n"] for x in out):
                out.append(self.lugar(-i, k) | {"parecido": round(r, 3)})
        return sorted(out, key=lambda x: x["i"])

    def buscar(self, frase: str, desde: int = 0) -> list[dict]:
        f = _fichas(frase)
        if not f:
            return []
        out = self.exactas(f, desde)
        # con palabras muy cortas, «parecido» encuentra cualquier cosa
        return out or (self.parecidas(f, desde) if len("".join(f)) >= 5 else [])


def _seg(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}".replace(".", ",")


def encontrar(voz: _Voz, frase: str, aparicion: int = 1) -> dict:
    if not _fichas(frase or ""):
        raise SystemExit("Falta decir en qué palabras entra la animación («cuando»).")
    hallados = voz.buscar(frase)
    if aparicion < 1:
        raise SystemExit(f"«{frase}»: la aparición se cuenta desde 1.")
    if len(hallados) >= aparicion:
        return hallados[aparicion - 1]
    if hallados:
        veces = ", ".join(_seg(x["inicio"]) for x in hallados)
        raise SystemExit(f"«{frase}» solo se dice {len(hallados)} {'vez' if len(hallados) == 1 else 'veces'} ({veces}); "
                         f"pediste la {aparicion}.")
    cerca = voz.parecidas(_fichas(frase), minimo=0.3)
    mejor = max(cerca, key=lambda x: x["parecido"], default=None)
    pista = f" Lo más parecido que se oye es «{mejor['texto']}» en {_seg(mejor['inicio'])}." if mejor else ""
    raise SystemExit(f"No encuentro «{frase}» en lo que se dice.{pista}")


# ---------------------------------------------------------------- plan

def _punto(x, donde: str) -> dict:
    x = {"titulo": x} if isinstance(x, str) else dict(x or {})
    if "texto" in x and "titulo" not in x:
        x["titulo"] = x.pop("texto")
    sobra = set(x) - {"titulo", "detalle", "cuando"}
    if sobra:
        raise SystemExit(f"{donde}: no conozco {', '.join(sorted(sobra))}. Cada elemento lleva titulo, detalle y cuando.")
    if not str(x.get("titulo") or "").strip():
        raise SystemExit(f"{donde}: hay un elemento sin «titulo».")
    return x


def _dato(x, donde: str) -> dict:
    if not isinstance(x, dict) or not str(x.get("etiqueta") or "").strip() or not isinstance(x.get("valor"), (int, float)):
        raise SystemExit(f"{donde}: cada dato lleva «etiqueta» y «valor» (un número).")
    if x["valor"] < 0:
        raise SystemExit(f"{donde}: «{x['etiqueta']}» es negativo; este gráfico solo dibuja valores desde cero.")
    return dict(x)


def _validar(pedido: dict, n: int) -> tuple[str, dict, str]:
    tipo, extra = str(pedido.get("tipo") or ""), {}
    if tipo.lower() in ALIAS:
        tipo, extra = ALIAS[tipo.lower()]
    tipo = next((t for t in TIPOS if t.lower() == tipo.lower()), tipo)
    if tipo not in TIPOS:
        raise SystemExit(f"Animación {n}: no existe el tipo «{pedido.get('tipo')}». Hay: {', '.join(TIPOS)}.")
    donde, info = f"Animación {n} ({tipo})", TIPOS[tipo]
    sobra = set(pedido) - {"cuando", "aparicion", "tipo", "props", "dura", "zona"}
    if sobra:
        raise SystemExit(f"{donde}: no conozco {', '.join(sorted(sobra))} en el pedido.")
    dados = extra | dict(pedido.get("props") or {})
    vale = COMUNES | info["valores"]
    sobra = set(dados) - set(vale)
    if sobra:
        raise SystemExit(f"{donde}: no conoce {', '.join(sorted(sobra))}. Acepta: {', '.join(sorted(vale))}.")
    props = json.loads(json.dumps(vale | dados, ensure_ascii=False, default=str))
    for k in info["exige"]:
        if props[k] in (None, "", []):
            raise SystemExit(f"{donde}: falta «{k}» en props.")
    zona = pedido.get("zona") or info["zona"]
    if zona not in ZONAS:
        raise SystemExit(f"{donde}: la zona «{zona}» no existe. Hay: {', '.join(ZONAS)}.")
    if zona == "detras" and tipo != "PalabraGigante":
        raise SystemExit(f"{donde}: solo PalabraGigante va detrás de la persona.")
    if props["lado"] not in ("", "izquierda", "derecha"):
        raise SystemExit(f"{donde}: «lado» es izquierda, derecha o vacío.")
    if tipo == "Grafico":
        props["datos"] = [_dato(x, donde) for x in props["datos"]]
        if props["forma"] not in ("barras", "linea"):
            raise SystemExit(f"{donde}: «forma» es barras o linea.")
        if props["resaltar"] and props["resaltar"] not in [x["etiqueta"] for x in props["datos"]]:
            raise SystemExit(f"{donde}: «resaltar» debe ser una de las etiquetas.")
    elif info.get("lista"):
        props[info["lista"]] = [_punto(x, donde) for x in props[info["lista"]]]
    elif tipo == "Comparacion":
        props["izquierda"], props["derecha"] = (_punto(props[k], donde) for k in ("izquierda", "derecha"))
        if props["gana"] not in ("izquierda", "derecha"):
            raise SystemExit(f"{donde}: «gana» es izquierda o derecha.")
    elif tipo == "Cifra" and not isinstance(props["valor"], (int, float)):
        raise SystemExit(f"{donde}: «valor» debe ser un número (el signo y la unidad van en prefijo, sufijo y texto).")
    for k in MEDIOS:
        if props.get(k):
            ruta = Path(props[k]).expanduser()
            if not ruta.is_file():
                raise SystemExit(f"{donde}: no encuentro el archivo {ruta}")
            props[k] = str(ruta.resolve())
    if tipo == "Celular":
        props["es_video"] = Path(props["medio"]).suffix.lower() in VIDEO
    return tipo, props, zona


def _elementos(voz: _Voz, ancla: dict, items: list[dict], clave: str, limite: float) -> tuple[list[float], list[str]]:
    """Segundo en que se nombra cada elemento, en orden y después del ancla. Lo que no se oye se reparte parejo."""
    tiempos: list[float | None] = []
    avisos, desde, antes = [], ancla["i"], ancla["inicio"]
    for k, x in enumerate(items):
        frase = x.get("cuando") or str(x[clave])
        halla = next(iter(voz.buscar(frase, desde)), None)
        if halla is None and not x.get("cuando"):
            # no lo dijo igual: basta una palabra propia del elemento (la más larga)
            for w in sorted({w for w in _fichas(frase) if len(w) >= 5 and w not in _VACIAS}, key=len, reverse=True):
                halla = next(iter(voz.exactas([w], desde)), None)
                if halla:
                    break
        if halla and halla["inicio"] <= min(antes + ESPERA, limite):
            tiempos.append(halla["inicio"])
            desde, antes = halla["i"] + halla["n"], halla["inicio"]
        elif x.get("cuando"):
            raise SystemExit(f"«{x[clave]}»: no se oye «{x['cuando']}» después de «{ancla['texto']}»"
                             + (f" (se dice en {_seg(halla['inicio'])}, muy lejos)." if halla else "."))
        else:
            tiempos.append(None)
            avisos.append(f"«{x[clave]}» no se oye tal cual: entra repartido. Con «cuando» le dices en qué palabras.")
    # huecos: entre el anterior y el siguiente conocidos; al final, cada 0,7 s
    for i, t in enumerate(tiempos):
        if t is None:
            j = next((j for j in range(i, len(tiempos)) if tiempos[j] is not None), None)
            previo = tiempos[i - 1] if i else ancla["inicio"] - (0.0 if j is None else 0.0)
            if j is None:
                tiempos[i] = previo + (0.7 if i else 0.0)
            else:
                paso = (tiempos[j] - previo) / (j - i + (1 if i else 0) or 1)
                tiempos[i] = previo + (paso if i else 0.0)
    # dos elementos casi juntos se separan un poco para que se lean como dos golpes
    for i in range(1, len(tiempos)):
        tiempos[i] = max(tiempos[i], tiempos[i - 1] + 0.18)
    return [float(t) for t in tiempos], avisos


def _palabra_a_palabra(voz: _Voz, ancla: dict, texto: str) -> tuple[list[float], list[str]]:
    """Segundo de cada palabra de la cita, alineada con lo que se dice desde el ancla."""
    suyas = texto.split()
    fichas, de = [], []
    for i, w in enumerate(suyas):
        for x in _fichas(w):
            fichas.append(x)
            de.append(i)
    a = max(0, ancla["i"] - 6)
    oidas = voz.f[a:ancla["i"] + int(len(fichas) * 1.6) + 12]
    t: list[float | None] = [None] * len(suyas)
    for b in SequenceMatcher(None, fichas, oidas, autojunk=False).get_matching_blocks():
        for k in range(b.size):
            i = de[b.a + k]
            if t[i] is None:
                t[i] = float(voz.palabras[voz.de[a + b.b + k]]["inicio"])
    faltan = [suyas[i] for i, x in enumerate(t) if x is None and _fichas(suyas[i])]
    sabidos = [i for i, x in enumerate(t) if x is not None]
    if not sabidos:
        return [ancla["inicio"] + i * 0.26 for i in range(len(suyas))], ["La cita no coincide con lo que se dice: entra a ritmo parejo."]
    for i in range(len(t)):
        if t[i] is None:
            p, s = max((j for j in sabidos if j < i), default=None), min((j for j in sabidos if j > i), default=None)
            if p is None:
                t[i] = t[s] - 0.2 * (s - i)
            elif s is None:
                t[i] = t[p] + 0.26 * (i - p)
            else:
                t[i] = t[p] + (t[s] - t[p]) * (i - p) / (s - p)
    for i in range(1, len(t)):
        t[i] = max(t[i], t[i - 1] + 0.03)
    return t, ([f"En la cita hay palabras que no se oyen: {', '.join(faltan)}. Revisa que sea textual."] if faltan else [])


def _lectura(props: dict) -> float:
    """Segundos para leer con calma todo lo que hay escrito."""
    def n(v):
        if isinstance(v, str):
            return len(v.split())
        if isinstance(v, dict):
            return sum(n(v[k]) for k in ("titulo", "detalle", "etiqueta") if k in v)
        return sum(n(x) for x in v) if isinstance(v, list) else 0
    return 0.9 + 0.23 * sum(n(props.get(k)) for k in ("texto", "subtexto", "items", "pasos", "datos", "izquierda", "derecha"))


def plan(palabras: list[dict], pedidos: list[dict], duracion: float | None = None) -> list[dict]:
    """Ubica cada pedido en la voz. Devuelve las capas en orden, sin pisarse:
    {"tipo", "zona", "frase", "palabra" (s en que se dice), "inicio", "fin", "tiempos" (s de cada elemento), "props", "avisos"}."""
    if not palabras:
        raise SystemExit("La transcripción no tiene palabras.")
    voz, out = _Voz(palabras), []
    for n, pedido in enumerate(pedidos, start=1):
        # el texto de una palabra gigante es, si no se dice otro, lo mismo que se oye
        if str(pedido.get("tipo", "")).lower() == "palabragigante" and not (pedido.get("props") or {}).get("texto"):
            dicho = encontrar(voz, pedido.get("cuando", ""), int(pedido.get("aparicion") or 1))["texto"]
            pedido = pedido | {"props": dict(pedido.get("props") or {}) | {"texto": dicho.strip(" .,;:!?¡¿…\"«»")}}
        tipo, props, zona = _validar(pedido, n)
        ancla = encontrar(voz, pedido.get("cuando", ""), int(pedido.get("aparicion") or 1))
        t0, tiempos, avisos = ancla["inicio"], [], []
        dura = pedido.get("dura")
        limite = t0 + float(dura) if dura else float("inf")
        lista = TIPOS[tipo].get("lista")
        if ancla.get("parecido"):
            avisos.append(f"«{pedido['cuando']}» no está igual: usé «{ancla['texto']}» en {_seg(t0)}.")
        if lista:
            tiempos, av = _elementos(voz, ancla, props[lista], "etiqueta" if tipo == "Grafico" else "titulo", limite)
            avisos += av
            for x in props[lista]:
                x.pop("cuando", None)
        elif tipo == "Comparacion":
            tiempos, av = _elementos(voz, ancla, [props["izquierda"], props["derecha"]], "titulo", limite)
            tiempos[1] = max(tiempos[1], tiempos[0] + 0.5)
            avisos += av
            for k in ("izquierda", "derecha"):
                props[k].pop("cuando", None)
        elif tipo == "Cita":
            tiempos, av = _palabra_a_palabra(voz, ancla, props["texto"])
            avisos += av
        if tiempos and not props["texto"]:
            t0 = tiempos[0]   # sin título no hay nada que mostrar antes del primer elemento
        primero, ultimo = min([t0, *tiempos]), max([t0, *tiempos])
        inicio = max(0.0, primero - ADELANTO)
        if dura:
            fin = ancla["inicio"] + float(dura)
        else:
            fin = max(ultimo + 1.5 + SALIDA, primero + _lectura(props) + SALIDA, ancla["fin"] + 0.6 + SALIDA)
        out.append({"tipo": tipo, "zona": zona, "frase": ancla["texto"], "palabra": round(t0, 3), "inicio": round(inicio, 3), "fin": round(fin, 3),
                    "ultimo": round(ultimo, 3), "tiempos": [round(x, 3) for x in tiempos], "props": props, "avisos": avisos})
    out.sort(key=lambda c: (c["inicio"], c["palabra"]))
    for i, c in enumerate(out):
        tope = out[i + 1]["inicio"] if i + 1 < len(out) else duracion
        if tope is not None and c["fin"] > tope:
            c["fin"] = round(tope, 3)
        if duracion is not None and c["fin"] > duracion:
            c["fin"] = round(duracion, 3)
        if c["fin"] - c["ultimo"] < MINIMO + SALIDA - 1e-6:
            if i + 1 < len(out) and tope == c["fin"]:
                s = out[i + 1]
                raise SystemExit(f"{c['tipo']} («{c['frase']}», {_seg(c['palabra'])}) y {s['tipo']} («{s['frase']}», {_seg(s['palabra'])}) "
                                 "se pisan: la primera no alcanza a leerse. Quita una o cambia en qué palabra entra.")
            raise SystemExit(f"{c['tipo']} («{c['frase']}», {_seg(c['palabra'])}) no alcanza a leerse: necesita al menos "
                             f"{MINIMO + SALIDA:.1f} s después de su último elemento".replace(".", ",") + ".")
    return out


# ---------------------------------------------------------------- dibujar

def _brillo(hexa: str) -> float:
    c = [int(hexa.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def estilo_marca(marca: dict, vertical: bool) -> dict:
    """Colores y letra de la marca. Todo se puede fijar en [animaciones] de marca.toml:
    color, acento, superficie, fuente, fuente_titulos, peso."""
    a, sub, tipo = marca.get("animaciones") or {}, marca.get("subtitulos") or {}, marca.get("tipografia") or {}
    col = {k: v for k, v in (marca.get("colores") or {}).items() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v))}
    claros = [v for v in col.values() if _brillo(v) > 0.8]
    oscuros = sorted((v for v in col.values() if _brillo(v) < 0.13 and v.lower() != "#000000"), key=_brillo)
    acento = a.get("acento") or col.get("durazno") or col.get("acento") or sub.get("color_activo") or col.get("principal") or "#F4D3B4"
    if _brillo(acento) < 0.3 and not a.get("acento"):   # sobre video y tarjetas oscuras no se leería
        acento = next(iter(claros), "#F4D3B4")
    color = a.get("color") or col.get("crema") or col.get("marfil") or next(iter(claros), "#FFFFFF")
    out = {"color": color, "acento": acento, "superficie": a.get("superficie") or col.get("oscuro") or next(iter(oscuros), "#15110F"),
           "familia": a.get("fuente") or tipo.get("cuerpo") or "Archivo", "peso": a.get("peso") or 0, "piso": 0}
    out["titulos"] = a.get("fuente_titulos") or tipo.get("titulos") or out["familia"]
    if vertical and sub.get("posicion_y"):
        out["piso"] = round(max(0.5, float(sub["posicion_y"]) - 0.055), 3)   # encima de los subtítulos
    return out


def _huella(*partes: bytes) -> str:
    h = hashlib.sha256()
    for p in partes:
        h.update(hashlib.sha256(p).digest())
    return h.hexdigest()[:16]


def _firma(ruta: Path) -> str:
    """Huella del contenido de un medio (tamaño, principio, mitad y final): no cambia al moverlo o renombrarlo."""
    trozo, tam = 1 << 18, Path(ruta).stat().st_size
    with open(ruta, "rb") as f:
        partes = [str(tam).encode()]
        for d in (0, max(tam // 2, 0), max(tam - trozo, 0)):
            f.seek(d)
            partes.append(f.read(trozo))
    return _huella(*partes)


def _codigo(tipo: str = "") -> bytes:
    """El código que decide cómo se ve: de un tipo de animación o, sin tipo, de todo Remotion."""
    src = REMOTION / "src"
    archivos = [src / "mg" / f"{tipo}.tsx", src / "mg" / "lienzo.tsx", src / "piezas" / "comun.tsx"] if tipo else sorted(src.rglob("*.ts*"))
    archivos.append(REMOTION / "package.json")
    return b"".join(p.name.encode() + p.read_bytes() for p in archivos)


def _paquete(carpeta: Path) -> Path:
    """Remotion compilado una sola vez (y otra solo si cambia su código): dibujar cada capa arranca enseguida.
    Se compila con una carpeta pública vacía; las fuentes y los medios de cada capa se copian aparte."""
    destino = carpeta / f"paquete_{_huella(_codigo())}"
    if (destino / "index.html").exists():
        return destino
    for viejo in carpeta.glob("paquete_*"):
        shutil.rmtree(viejo, ignore_errors=True)
    vacia, tmp = carpeta / "publico_vacio", carpeta / ".paquete_tmp"
    vacia.mkdir(exist_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run(["npx", "remotion", "bundle", "src/index.ts", f"--out-dir={tmp.resolve()}", f"--public-dir={vacia.resolve()}", "--log=error"],
                   cwd=REMOTION, check=True, stdout=subprocess.DEVNULL)
    vacia.rmdir()
    tmp.rename(destino)
    return destino


def _copiar(origen: Path, publico: Path, nombre: str) -> str:
    destino = publico / nombre
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(f".{destino.name}.tmp")
        shutil.copy(origen, tmp)
        tmp.replace(destino)
    return nombre


def capas(plan: list[dict], marca: dict, carpeta: Path, ancho: int, alto: int, fps: float, carpeta_fuentes: str = "",
          escala: float = 1.0, procesos: int | None = None) -> list[dict]:
    """Dibuja cada capa del plan (ProRes 4444 con transparencia). Lo que ya está dibujado igual no se repite.
    Devuelve el plan con "archivo", "cuadro" (dónde entra) y "cuadros" (cuánto dura)."""
    if not plan:
        return []
    _preparar_remotion()
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    e = estilo_marca(marca, alto > ancho)
    fuentes = _fuentes_publicas(e["familia"], carpeta_fuentes)
    if e["titulos"] != e["familia"]:
        fuentes += _fuentes_publicas(e["titulos"], carpeta_fuentes)
    paquete = _paquete(carpeta)
    publico = paquete / "public"
    for f in fuentes:
        _copiar(REMOTION / "public" / f["archivo"], publico, f["archivo"])
    out = []
    for n, c in enumerate(plan, start=1):
        cuadro = max(0, int(c["inicio"] * fps + 1e-6))
        cuadros = max(2, round(c["fin"] * fps) - cuadro)
        t0 = cuadro / fps
        props = dict(c["props"])
        for k in MEDIOS:
            if props.get(k):
                ruta = Path(props[k])
                props[k] = _copiar(ruta, publico, f"medios/{_firma(ruta)}{ruta.suffix.lower()}")
        propios = {k: props.pop(k) or e[k] for k in ("color", "acento", "superficie", "peso", "piso")}
        propios = {k: v for k, v in propios.items() if v}   # vacío = el valor de cada componente
        props |= propios | {
            "zona": c["zona"], "fondo": "", "fuentes": fuentes, "fps_real": fps, "golpe": round(c["palabra"] - t0, 4),
            "tiempos": [round(x - t0, 4) for x in c["tiempos"]], "duracion_s": (cuadros - 0.5) / FPS_REMOTION,
            "fuente": f'"{e["familia"]}", "Helvetica Neue", sans-serif', "fuente_titulos": f'"{e["titulos"]}", "Helvetica Neue", sans-serif'}
        for k in ("altura", "desplazar_en"):
            if not props.get(k):
                props.pop(k, None)
        if not c["tiempos"]:
            props.pop("tiempos")
        texto = json.dumps(props, ensure_ascii=False, sort_keys=True)
        destino = carpeta / f"{c['tipo']}_{_huella(texto.encode(), _codigo(c['tipo']), f'{ancho}x{alto}@{fps}*{escala}'.encode())}.mov"
        if not destino.exists():
            print(f"Animación {n} de {len(plan)}: {c['tipo']} en {_seg(c['palabra'])} («{c['frase']}»)…", flush=True)
            pj, crudo, tmp = destino.with_suffix(".json"), destino.with_suffix(".crudo.mov"), destino.with_suffix(".tmp.mov")
            pj.write_text(texto, encoding="utf-8")
            cmd = ["npx", "remotion", "render", str(paquete.resolve()), f"MG-{c['tipo']}", str(crudo.resolve()), f"--props={pj.resolve()}",
                   f"--width={ancho}", f"--height={alto}", "--codec=prores", "--prores-profile=4444", "--pixel-format=yuva444p10le",
                   "--image-format=png", "--color-space=bt709", "--muted", f"--scale={escala}", "--log=error"]
            if procesos:
                cmd.append(f"--concurrency={procesos}")
            if _navegador():
                cmd.append(f"--browser-executable={_navegador()}")
            try:
                subprocess.run(cmd, cwd=REMOTION, check=True, stdout=subprocess.DEVNULL)
                # el catálogo se dibuja a 30: aquí cada cuadro pasa a durar lo que dura en el video
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-itsscale", f"{FPS_REMOTION / fps:.9f}", "-i", str(crudo), "-c", "copy", str(tmp)], check=True)
                tmp.replace(destino)
            finally:
                for x in (crudo, tmp):
                    x.unlink(missing_ok=True)
        out.append(c | {"archivo": str(destino), "cuadro": cuadro, "cuadros": cuadros})
    return out


# ---------------------------------------------------------------- detrás de la persona

def apoyar_detras(plan: list[dict], video: Path, carpeta: Path) -> list[dict]:
    """Para las capas «detras»: recorta a la persona en ese momento y apoya la palabra justo detrás de su cabeza."""
    from .color.mascara import persona
    from .medios import resumen, tamano
    from .reels.detras import techo_persona
    out, info = [], None
    for c in plan:
        if c["zona"] != "detras" or c["props"].get("silueta"):
            out.append(c)
            continue
        info = info or resumen(video)
        w, h = tamano(info["video"])
        Path(carpeta).mkdir(parents=True, exist_ok=True)
        m = persona(Path(video), info, c["inicio"], c["fin"], Path(carpeta) / f"persona_{_firma(video)}_{c['inicio']:.2f}_{c['fin']:.2f}.mkv")
        techo = techo_persona(m, 0, c["fin"] - c["inicio"], "null", w // 8 * 4, h // 8 * 4) / (h // 8 * 4)
        c = c | {"mascara": str(m), "props": dict(c["props"]), "avisos": list(c["avisos"])}
        if not c["props"].get("altura"):
            c["props"]["apoyo"] = round(techo, 4)
        if techo < 0.2:
            c["avisos"].append("La cabeza está muy arriba: la persona tapará buena parte de la palabra. Mejor zona «arriba» o «abajo».")
        out.append(c)
    return out


# ---------------------------------------------------------------- poner

def poner(video: Path, plan: list[dict], salida: Path, borrador: bool = False) -> Path:
    """Pone las capas (las que devuelve `capas`) sobre un video terminado. El audio se copia sin tocarlo."""
    from .color.proceso import codificador
    from .medios import exigir, tamano
    video, salida = Path(video), Path(salida)
    if salida.exists() and salida.resolve() == video.resolve():
        raise SystemExit("La salida no puede ser el mismo video.")
    if not plan:
        raise SystemExit("No hay animaciones para poner.")
    v = exigir(video, audio=False)["video"]
    w, h = tamano(v)
    from fractions import Fraction
    from .medios import sondear
    fps = Fraction(next(s for s in sondear(video)["streams"] if s["codec_type"] == "video")["avg_frame_rate"])
    entradas, partes, fuente = ["-i", str(video)], ["[0:v:0]setpts=PTS,format=yuv444p10le[b0]"], "b0"
    k = 1
    for n, c in enumerate(plan, start=1):
        if not c.get("archivo") or not Path(c["archivo"]).exists():
            raise SystemExit(f"Falta dibujar la animación {n} ({c['tipo']}): primero `capas`.")
        # un cuarto de cuadro antes: así ningún redondeo de tiempos la corre un cuadro
        reloj = f"setpts=({c['cuadro']}+N-0.25)/({fps})/TB"
        a, b = (c["cuadro"] - 0.5) / fps, (c["cuadro"] + c["cuadros"] - 0.5) / fps
        activa = f"enable='between(t,{float(a):.5f},{float(b):.5f})'"
        entradas += ["-i", c["archivo"]]
        partes.append(f"[{k}:v]{reloj},scale={w}:{h}:flags=bicubic,format=yuva444p10le[c{n}]")
        k += 1
        if c.get("mascara"):
            entradas += ["-i", c["mascara"]]
            partes += [f"[{fuente}]split[f{n}][p{n}]",
                       f"[{k}:v]{reloj},scale={w}:{h}:flags=bicubic,format=gray,erosion,erosion,gblur=sigma=0.8,format=gray10le[m{n}]",  # borde hacia adentro: sin halo
                       f"[p{n}][m{n}]alphamerge[g{n}]",
                       f"[f{n}][c{n}]overlay=0:0:format=yuv444p10:eof_action=repeat:{activa}[x{n}]",
                       f"[x{n}][g{n}]overlay=0:0:format=yuv444p10:eof_action=repeat:{activa}[b{n}]"]
            k += 1
        else:
            partes.append(f"[{fuente}][c{n}]overlay=0:0:format=yuv444p10:eof_action=repeat:{activa}[b{n}]")
        fuente = f"b{n}"
    pix = "yuv420p" if borrador else "yuv420p10le"
    partes.append(f"[{fuente}]format={pix}[vo]")
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"] if borrador else codificador()
    salida.parent.mkdir(parents=True, exist_ok=True)
    tmp = salida.with_name(f".{salida.stem}.tmp{salida.suffix}")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *entradas, "-filter_complex", ";".join(partes), "-map", "[vo]", "-map", "0:a?",
           *enc, "-fps_mode", "passthrough", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "copy", str(tmp)]
    try:
        subprocess.run(cmd, check=True)
        tmp.replace(salida)
    finally:
        tmp.unlink(missing_ok=True)
    return salida
