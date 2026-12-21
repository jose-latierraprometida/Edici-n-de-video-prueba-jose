"""Motor de cortes: decide qué partes del video quedan.

Quita silencios largos, muletillas, sonidos sin palabras y tomas repetidas (deja la mejor),
y coloca cada corte en el valle de energía más cercano.

Regla mayor: una frase normal NUNCA se borra porque contenga una palabra de orden. «Empecé desde cero»,
«la vida es corta», «tu marca» u «otra vez volví a intentarlo» son contenido. Una orden se reconoce porque
va sola, con pausa a los lados; si hay duda, no se borra nada y va a la lista para revisar.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .energia import MapaEnergia

MULETILLAS = {"eh", "ehh", "ehhh", "em", "emm", "mm", "mmm", "hmm", "ah", "ahh", "este", "esteee", "o sea", "osea"}
SIEMPRE_MULETILLA = {"eh", "ehh", "ehhh", "em", "emm", "mm", "mmm", "hmm", "ah", "ahh"}


# Muletillas de otros idiomas (con --idioma distinto de es no se usan las listas ni las órdenes en español)
MULETILLAS_OTROS = {"um", "umm", "uh", "uhm", "uhh", "er", "hmm", "mm", "mmm", "eh", "ah"}

# Frases dirigidas al camarógrafo o a uno mismo: se descartan solo si van solas (ver ORDEN)
AL_CAMAROGRAFO = [
    "espera", "esperá", "espérate", "otra vez", "de nuevo", "otra toma", "repito", "lo repito", "vuelvo",
    "quedo", "quedó", "salio bien", "salió bien", "se grabo", "se grabó", "esta grabando", "está grabando",
    "me equivoque", "me equivoqué", "perdon", "perdón", "ay no", "no no no", "mierda", "uy", "ya va",
    "arranco de nuevo", "empiezo otra vez",
]
# Estas también se dicen de verdad («Me equivoqué. Pensé que…»): solo se quitan si después repite lo dicho
AMBIGUAS = {"me equivoque", "perdon", "ay no", "no no no", "mierda", "uy"}
# Hablan del rodaje aunque la frase traiga más palabras: no se borra, pero se avisa
DE_RODAJE = {"otra toma", "se grabo", "esta grabando", "arranco de nuevo", "empiezo otra vez"}
# Una orden está hecha solo de estas palabras; con cualquier otra, la frase es contenido
ORDEN = set("""corte corta corten otra otro vez de nuevo toma desde el la lo principio cero inicio arranco arranca
arranquemos empiezo empieza empezamos empecemos vuelvo vuelve volvamos vamos va ya voy repito repite repitamos
perdon espera esperate esperame un momento segundo quedo bien salio se grabo grabando esta estamos me equivoque
ay no uy mierda si listo ok dale bueno eh em mm mmm ah y a que pues entonces ahora""".split())
PAUSA_ORDEN = 0.4        # silencio mínimo a cada lado de una orden
INTENTO_MAX = 15.0       # sin más pistas que la pausa, nunca se borra solo un bloque más largo que esto
# Palabras que piden otra detrás: «un corte», «muy corta», «mi primer corte» son parte de la frase
ENLACES = set("""un una el la los las este esta ese esa aquel aquella mi tu su mis tus sus nuestro nuestra otro otra
cada primer segundo tercer ultimo nuevo buen gran mejor peor mismo algun ningun cualquier de del con sin por para en a al
es era fue son ser sea esta estaba muy mas tan bien demasiado poco que como hace hacer hago hizo""".split())
# Palabras clave: todo lo dicho en el bloque anterior (hasta la última pausa larga) se descarta
PALABRAS_CORTE = ["corte", "corta", "cortá"]
# Reinicio total: se descarta todo lo anterior
REINICIO_TOTAL = ["desde el principio", "desde cero"]


def normal(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", "", t).strip()


def _es_muletilla(palabras, i, idioma: str = "es") -> bool:
    w = normal(palabras[i]["texto"])
    if idioma != "es":
        return w in MULETILLAS_OTROS
    if w in SIEMPRE_MULETILLA:
        return True
    if w in MULETILLAS:  # "este", "o sea": solo si está aislada entre pausas
        antes = palabras[i]["inicio"] - (palabras[i - 1]["fin"] if i else 0)
        despues = (palabras[i + 1]["inicio"] if i + 1 < len(palabras) else 1e9) - palabras[i]["fin"]
        return antes > 0.25 and despues > 0.25
    return False


def _contiene(texto_norm: str, lista) -> str | None:
    for f in lista:
        if re.search(rf"\b{re.escape(normal(f))}\b", texto_norm):
            return f
    return None


# Repetidas a propósito: «muy muy lindo», «no, no lo creo»
ENFASIS = set("""muy no si mas tan nunca siempre jamas mucho mucha poco poquito ya bien todo todos toda todas super nada
solo ahora hoy rapido lento very really so no yes never""".split())


def tartamudeos(palabras: list[dict]) -> list[int]:
    """Índices a quitar: palabra repetida seguida ("que que") o sílaba cortada ("ca- casa")."""
    fuera = []
    for i in range(len(palabras) - 1):
        a, b = normal(palabras[i]["texto"]), normal(palabras[i + 1]["texto"])
        if not a:
            continue
        pegadas = palabras[i + 1]["inicio"] - palabras[i]["fin"] < 0.6
        t = palabras[i]["texto"].rstrip()
        # con coma o punto en medio es repetición a propósito, salvo en palabras vacías («que, que»)
        repetida = a == b and a not in ENFASIS and (a in VACIAS or t[-1:] not in ",.;:!?…")
        # «ca- casa» es sílaba cortada, pero «a alguien» o «el mar Marta» son palabras reales: sin guion,
        # solo cuenta si Whisper tampoco está seguro de haber oído esa palabra
        cortada = (len(a) <= 3 and b.startswith(a) and len(b) > len(a) and a not in VACIAS
                   and palabras[i].get("prob", 1.0) < 0.5)
        if pegadas and (repetida or cortada or t.endswith("-")):
            fuera.append(i)
    return fuera


def bloques(palabras: list[dict], pausa: float = 1.0) -> list[list[int]]:
    """Bloques de habla separados por pausas largas (cada intento suele ser un bloque)."""
    out = []
    for i, p in enumerate(palabras):
        if not out or p["inicio"] - palabras[out[-1][-1]]["fin"] > pausa:
            out.append([])
        out[-1].append(i)
    return out


PALABRAS_MARCA = ["marca"]
VACIAS = set("""a al algo como con de del el ella en es esa ese eso esta este esto fue ha la las le les lo los
me mi mis muy no nos o para pero por que se si sin su sus te tu un una uno y ya yo""".split())


def _raiz(w: str) -> str:
    return w[:5]


def _contenido(palabras, idx) -> list[str]:
    return [_raiz(w) for w in (normal(palabras[i]["texto"]) for i in idx) if w and w not in VACIAS]


def _hueco_antes(palabras, i) -> float:
    return palabras[i]["inicio"] - palabras[i - 1]["fin"] if i > 0 else 1e9


def _hueco_despues(palabras, i) -> float:
    return palabras[i + 1]["inicio"] - palabras[i]["fin"] if i + 1 < len(palabras) else 1e9


def _cierra_frase(palabras, i) -> bool:
    return i < 0 or palabras[i]["texto"].rstrip()[-1:] in (".", "?", "!", "…")


def _entre_pausas(palabras, i) -> list[int]:
    """Las palabras dichas de un tirón alrededor de i, entre dos silencios."""
    a = b = i
    while a > 0 and _hueco_antes(palabras, a) <= PAUSA_ORDEN:
        a -= 1
    while b + 1 < len(palabras) and _hueco_despues(palabras, b) <= PAUSA_ORDEN:
        b += 1
    return list(range(a, b + 1))


def _solo_orden(palabras, g) -> bool:
    return len(g) <= 7 and all(normal(palabras[i]["texto"]) in ORDEN for i in g)


def _retoma(palabras, a: int, b: int, atras: int = 60) -> bool:
    """¿Lo que sigue después de b repite algo dicho poco antes de a? (señal de que era un intento fallido)"""
    desp = [normal(p["texto"]) for p in palabras[b + 1:b + 5]]
    antes = [normal(p["texto"]) for p in palabras[max(0, a - atras):a]]
    for n in (3, 2):
        for k in range(min(2, max(len(desp) - n + 1, 0))):  # puede empezar con un «bueno» o «entonces»
            x = desp[k:k + n]
            contenido = sum(w not in VACIAS for w in x)
            if contenido >= n - 1 and any(antes[j:j + n] == x for j in range(len(antes) - n + 1)):
                return True
    return False


def _titubeo(palabras, m: int) -> bool:
    """¿Se estaba enredando justo antes? («eh», «no sé», palabra a medias)"""
    prev = palabras[max(0, m - 4):m]
    ws = [normal(p["texto"]) for p in prev]
    return (any(w in SIEMPRE_MULETILLA for w in ws) or ("no", "se") in zip(ws, ws[1:])
            or any(p["texto"].rstrip().endswith("-") for p in prev))


def clase_de_marca(palabras: list[dict], m: int, r: dict) -> str:
    """¿El «corte» de la posición m es una orden? «segura», «dudosa» (va a revisar) o «no» (es contenido)."""
    w = normal(palabras[m]["texto"])
    previa = normal(palabras[m - 1]["texto"]) if m else ""
    ligada = previa in ENLACES and not _cierra_frase(palabras, m - 1)
    fuerte = (r["fuente"] in ("marca", "contenido+turno") or r.get("n_repetidas", 0) >= 3 or _titubeo(palabras, m))
    g = _entre_pausas(palabras, m)
    if _solo_orden(palabras, g):  # va sola, con silencio a los dos lados
        # «la vida es… corta»: hay pausa, pero la frase quedó abierta
        abierta = g[0] > 0 and normal(palabras[g[0] - 1]["texto"]) in ENLACES and not _cierra_frase(palabras, g[0] - 1)
        # un intento cortado también queda abierto («y la idea es… corte»), pero ahí la pausa es más larga
        abierta = abierta and (w not in ("corte", "corten") or _hueco_antes(palabras, g[0]) < 0.6)
        return "dudosa" if abierta and not fuerte and r["fuente"] != "contenido" else "segura"
    if w not in ("corte", "corten") or ligada:
        return "no"
    if _hueco_despues(palabras, m) <= PAUSA_ORDEN:
        sigue = normal(palabras[m + 1]["texto"])
        return "no" if sigue in VACIAS else "dudosa"
    return "segura" if fuerte else "dudosa"


def analizar_intento(palabras: list[dict], m: int, clave: set, bls: list[list[int]], desde_min: int = 0) -> dict:
    """Dónde empezó el intento descartado por la marca en m, con varias pistas y una confianza.

    Pistas: «marca» dicha antes · repetición literal · mismo contenido dicho distinto ·
    turno de quien habla (con dos micrófonos) · última pausa larga.
    """
    marcas_ini = {normal(x) for x in PALABRAS_MARCA}
    pistas = {}
    # a) «marca» explícita antes del corte
    for j in range(m - 1, desde_min - 1, -1):
        # «marca» como orden abre frase; «tu marca» o «la marca» son contenido
        if normal(palabras[j]["texto"]) in marcas_ini and (_cierra_frase(palabras, j - 1)
                                                           or _hueco_antes(palabras, j) > PAUSA_ORDEN):
            pistas["marca"] = j
            break
    # b) repetición literal del comienzo
    despues_idx = [i for i in range(m + 1, min(m + 16, len(palabras))) if normal(palabras[i]["texto"]) not in clave]
    despues = [normal(palabras[i]["texto"]) for i in despues_idx[:5]]
    antes = [normal(p["texto"]) for p in palabras[:m]]
    n_repetidas = 0
    for n in (3, 2):
        # «de la», «que no» se repiten en cualquier conversación: hace falta una palabra con contenido
        if "repeticion" in pistas or len(despues) < n or all(w in VACIAS for w in despues[:n]):
            continue
        for j in range(m - n, desde_min - 1, -1):
            if antes[j: j + n] == despues[:n]:
                pistas["repeticion"], n_repetidas = j, n
                break
    # c) mismo contenido dicho con otras palabras
    nuevo = _contenido(palabras, despues_idx[:14])
    if len(nuevo) >= 3:
        mejor, mejor_j = 0.0, None
        lim = max(desde_min, m - 120)
        for j in range(m - 1, lim - 1, -1):
            viejo = _contenido(palabras, range(j, m))
            if not viejo:
                continue
            comun = len(set(viejo) & set(nuevo))
            score = comun / max(len(set(nuevo)), 1)
            if score > mejor + 0.05:
                mejor, mejor_j = score, j
        if mejor_j is not None and mejor >= 0.4:
            # el intento empieza en la primera palabra con contenido compartido desde mejor_j
            j = mejor_j
            while j < m and (_raiz(normal(palabras[j]["texto"])) not in set(nuevo)):
                j += 1
            pistas["contenido"] = j
    # d) turno de quien habla
    quien = palabras[m].get("hablante")
    if quien:
        j = m
        otro_seguidas = 0
        while j - 1 >= desde_min:
            h = palabras[j - 1].get("hablante")
            if h != quien:
                otro_seguidas += 1
                if otro_seguidas > 2:  # más que un «ajá» del otro: ahí empezó el turno
                    break
            else:
                otro_seguidas = 0
            j -= 1
        while j < m and palabras[j].get("hablante") != quien:
            j += 1
        pistas["turno"] = j
    # e) última pausa larga
    pistas["pausa"] = max(next(b for b in bls if m in b)[0], desde_min)

    if "marca" in pistas:
        inicio, conf, fuente = pistas["marca"], "alta", "marca"
    elif "repeticion" in pistas:
        inicio, conf, fuente = pistas["repeticion"], "alta", "repeticion"
    elif "contenido" in pistas and "turno" in pistas and pistas["turno"] <= pistas["contenido"] <= pistas["turno"] + 6:
        # lo dicho de nuevo coincide con el comienzo del turno: el intento empezó con el turno
        inicio, conf, fuente = pistas["turno"], "alta", "contenido+turno"
    elif "contenido" in pistas:
        inicio, conf, fuente = pistas["contenido"], "media", "contenido"
    elif "turno" in pistas:
        inicio, conf, fuente = pistas["turno"], "media", "turno"
    else:
        inicio, conf, fuente = pistas["pausa"], "baja", "pausa"
    return {"inicio": inicio, "confianza": conf, "fuente": fuente, "pistas": pistas, "n_repetidas": n_repetidas}


def frases(palabras: list[dict], pausa: float = 0.45) -> list[list[int]]:
    """Agrupa índices de palabras en frases, separadas por pausas o puntuación final."""
    grupos, actual = [], []
    for i, p in enumerate(palabras):
        if actual and (p["inicio"] - palabras[actual[-1]]["fin"] > pausa):
            grupos.append(actual)
            actual = []
        actual.append(i)
        if p["texto"].rstrip().endswith((".", "?", "!", "…")):
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)
    return grupos


def _repetida(a: list[str], b: list[str]) -> bool:
    """¿La frase a es un intento fallido de b? (b vuelve a empezar igual)."""
    if not a or not b:
        return False
    k = min(3, len(a), len(b))
    if a[:k] == b[:k]:
        return True
    # a contenida casi entera al inicio de b
    comunes = sum(1 for x, y in zip(a, b) if x == y)
    return len(a) >= 2 and comunes / len(a) >= 0.7


# ---- Tomas repetidas: cuál se queda ----
# Al comparar dos tomas solo se ignoran estas palabras: «no», «mi», «sin»… cambian el sentido
IGUAL_SIN = set("""el la los las lo un una y a de que es pues bueno entonces eh em mm mmm ah the an and""".split())
PAUSA_TOMA = 0.6         # entre dos intentos hay al menos esta pausa (o una orden)
MARGEN_EMPATE = 1.0      # diferencia de puntos que no se nota: gana la última


def _palabra_igual(a: str, b: str) -> bool:
    return a == b or (_raiz(a) == _raiz(b) and SequenceMatcher(None, a, b).ratio() >= 0.75)


def _mismo_texto(a: list[str], b: list[str], minimo: int = 3) -> str | None:
    """«igual», «a» (a quedó a medias), «b» (b quedó a medias) o None si dicen cosas distintas."""
    n = min(len(a), len(b))
    if n < minimo or not all(_palabra_igual(x, y) for x, y in zip(a, b)):
        return None
    return "igual" if len(a) == len(b) else "a" if len(a) < len(b) else "b"


def tomas_repetidas(palabras: list[dict], quedan: list[bool], idioma: str = "es") -> list[list[list[int]]]:
    """Grupos de intentos seguidos de lo mismo: [[toma 1, toma 2, …], …], cada toma con sus índices.
    Una toma puede tener varias frases (Whisper no siempre puntúa igual cada intento)."""
    gs = [g for g in frases(palabras) if any(quedan[i] for i in g)]

    def texto(g):
        return [w for w in (normal(palabras[i]["texto"]) for i in g
                            if quedan[i] and not _es_muletilla(palabras, i, idioma)) if w and w not in IGUAL_SIN]
    ct = [texto(g) for g in gs]
    pregunta = [palabras[g[-1]]["texto"].rstrip().endswith("?") for g in gs]

    def siguiente(i, j):
        """Con la toma gs[i:j], ¿dónde termina la que sigue si dice lo mismo?"""
        if j >= len(gs):
            return None
        a, b, corto = sum(ct[i:j], []), [], None
        # si en medio hubo una orden («me equivoqué»), bastan dos palabras para saber que es otro intento
        minimo = 2 if gs[j][0] - gs[j - 1][-1] > 1 else 3
        for e in range(j, min(j + 6, len(gs))):
            b = b + ct[e]
            rel = _mismo_texto(a, b, minimo)
            if rel in ("igual", "a"):
                return e + 1 if pregunta[j - 1] == pregunta[e] else None
            if rel is None and len(b) >= minimo:
                break
            if rel == "b":
                corto = e + 1
        return corto

    out, i = [], 0
    while i < len(gs):
        tomas = []
        for largo in range(1, 5):
            j = i + largo
            if j >= len(gs):
                break
            a, b = i, j
            while (e := siguiente(a, b)) is not None:
                tomas = tomas or [(a, b)]
                tomas.append((b, e))
                a, b = b, e
            if tomas:
                break
        if tomas:
            out.append([[k for g in gs[a:b] for k in range(g[0], g[-1] + 1)] for a, b in tomas])
            i = tomas[-1][1]
        else:
            i += 1
    return out


def puntuar_toma(palabras: list[dict], g: list[int], quitadas: set, mapa: MapaEnergia | None, ritmo: float,
                 idioma: str = "es") -> dict:
    """Defectos de una toma (menos es mejor): tropiezos, pausas largas, ritmo raro y volumen disparejo."""
    ws = [palabras[i] for i in g]
    tropiezos = sum(1 for i in g if i in quitadas or _es_muletilla(palabras, i, idioma))
    pausas = sum(1 for a, b in zip(ws, ws[1:]) if b["inicio"] - a["fin"] > PAUSA_TOMA)
    v = len(ws) / max(ws[-1]["fin"] - ws[0]["inicio"], 0.1)
    x = {"tropiezos": tropiezos, "pausas": pausas, "ritmo": round(3 * max(abs(v / ritmo - 1) - 0.2, 0), 2), "volumen": 0.0}
    if mapa is not None and len(ws) >= 3:
        nivel = []
        for w in ws:
            tr = mapa.db[mapa._i(w["inicio"]):mapa._i(w["fin"]) + 1]
            nivel.append(float(tr.max()))
        media = sum(nivel) / len(nivel)
        disparejo = (sum((n - media) ** 2 for n in nivel) / len(nivel)) ** 0.5
        # hasta 5 dB de vaivén es hablar normal; una toma mucho más baja que la voz del video también resta
        x["volumen"] = round(0.3 * max(disparejo - 5, 0) + 0.2 * max(mapa.voz - media - 6, 0), 2)
    x["total"] = round(1.5 * tropiezos + pausas + x["ritmo"] + x["volumen"], 2)
    return x


def elegir_toma(palabras: list[dict], tomas: list[list[int]], quedan: list[bool], mapa: MapaEnergia | None = None,
                idioma: str = "es") -> dict:
    """La mejor toma: primero que diga todo; entre las completas, la de menos defectos; si empatan, la última."""
    def dice(g):
        return sum(1 for i in g if quedan[i] and normal(palabras[i]["texto"]) not in IGUAL_SIN)
    quitadas = {i for g in tomas for i in g if not quedan[i]}
    vel = sorted(len(b) / max(palabras[b[-1]]["fin"] - palabras[b[0]]["inicio"], 0.1)
                 for b in bloques(palabras, PAUSA_TOMA) if len(b) >= 4)
    ritmo = vel[len(vel) // 2] if vel else 2.8  # el ritmo habitual de quien habla
    puntos = [puntuar_toma(palabras, g, quitadas, mapa, ritmo, idioma) for g in tomas]
    todo = max(dice(g) for g in tomas)
    completas = [k for k, g in enumerate(tomas) if dice(g) == todo]
    minimo = min(puntos[k]["total"] for k in completas)
    k = max(k for k in completas if puntos[k]["total"] <= minimo + MARGEN_EMPATE)
    if len(completas) == 1:
        razon = "es la única completa"
    elif max(puntos[j]["total"] for j in completas) <= minimo + MARGEN_EMPATE:
        razon = "quedaron parejas y se prefiere la última"
    else:
        peor = max(completas, key=lambda j: puntos[j]["total"])
        dif = {c: puntos[peor][c] - puntos[k][c] for c in ("tropiezos", "pausas", "ritmo", "volumen")}
        razon = {"tropiezos": "tiene menos tropiezos", "pausas": "tiene menos pausas largas",
                 "ritmo": "suena más fluida", "volumen": "tiene la voz más pareja"}[max(dif, key=dif.get)]
    return {"elegida": k, "puntos": puntos, "razon": razon}


# Cortes ORGÁNICOS (regla de Jose, 17-dic-2026): Hofman es orgánico y cinematográfico.
# - Las pausas naturales al hablar (hasta PAUSA_MAX) y las respiraciones dentro de ellas se quedan.
# - Una pausa más larga se acorta, no se borra: queda AIRE_ANTES antes de la palabra y AIRE_DESPUES
#   después (medianas medidas en los reels de Coloreando Corazones hechos a mano en CapCut).
# - Un corte que solo quita silencio y ahorra menos de AHORRO_MIN no se hace: no gana tiempo y
#   vuelve el video brusco.
PAUSA_MAX = 0.9
AIRE_ANTES = 0.15
AIRE_DESPUES = 0.20
AHORRO_MIN = 0.5


def anotar_palabras(tramos: list[dict], total: int, ids: list[int] | None = None):
    """Deja en cada tramo qué palabras de la transcripción suenan en él, para que los subtítulos digan
    exactamente eso. «de» guarda los bordes: si alguien mueve el tramo a mano, la lista ya no vale."""
    for t in tramos:
        x = t.get("palabras") or []
        n = x["i"] if isinstance(x, dict) else [ids[k] for k in x] if ids else list(x)
        t["palabras"] = {"i": n, "de": [t["inicio"], t["fin"]], "total": total}


def planificar(palabras: list[dict], mapa: MapaEnergia | None = None, *, aire: float | None = None,
               pausa_max: float = PAUSA_MAX, quitar_muletillas: bool = True, quitar_repetidas: bool = True,
               duracion_total: float | None = None, palabras_corte: list[str] | None = None,
               palmadas: list[float] | None = None, largo: bool = False,
               decisiones: dict | None = None, idioma: str = "es") -> dict:
    """Devuelve el plan de edición: tramos a conservar (en segundos del video original) y lo descartado.

    largo=True (podcast/conversación): un «corte» solo se aplica solo si la confianza es alta;
    los demás van a la lista «revisar» con su contexto. `decisiones` aplica lo decidido en esa lista:
    {"<segundo de la marca>": "aceptar" | "rechazar" | <segundo de inicio>} y, para tomas repetidas,
    {"toma-<segundo>": "rechazar" (se quedan todas) | <número de la toma que se queda>}.
    idioma distinto de «es»: no hay órdenes habladas (las listas están en español), lo demás igual.
    """
    decisiones = decisiones or {}
    descartes, revisar = [], []
    quedan = [True] * len(palabras)

    def quitar(indices, motivo):
        indices = [i for i in indices if quedan[i]]
        if not indices:
            return
        for i in indices:
            quedan[i] = False
        descartes.append({"motivo": motivo, "texto": " ".join(palabras[i]["texto"] for i in indices),
                          "inicio": palabras[indices[0]]["inicio"], "fin": palabras[indices[-1]]["fin"]})

    def ctx(i0, i1):
        return " ".join(p["texto"] for p in palabras[max(i0, 0):max(min(i1, len(palabras)), 0)])

    def a_revisar(llave, orden, r, inicio, m, aplicado):
        revisar.append({
            "id": llave, "tipo": "corte", "orden": orden, "confianza": r["confianza"], "fuente": r["fuente"],
            "aplicado": aplicado, "marca_s": palabras[m]["fin"],
            "sugerencia": {"inicio": palabras[inicio]["inicio"], "fin": palabras[m]["fin"]},
            "se_quitaria": ctx(inicio, m + 1),
            "contexto_antes": ctx(inicio - 25, inicio),
            "contexto_despues": ctx(m + 1, m + 20),
            "alternativas": {k: {"inicio": palabras[v]["inicio"], "desde": ctx(v, v + 8)}
                             for k, v in r["pistas"].items() if v != inicio},
        })

    def desde_segundo(t, si_no):
        return next((i for i, p in enumerate(palabras) if p["inicio"] >= t - 0.05), si_no)

    es = idioma == "es"
    # 1) Reinicio total ("desde el principio"): fuera todo lo anterior. Es lo que más borra, así que pide ir
    #    solo Y que después vuelva a decir lo de antes. «Empecé desde cero» nunca borra nada.
    reinicios = set()
    for i in range(len(palabras) if es else 0):
        n = next((len(f.split()) for f in REINICIO_TOTAL
                  if [normal(p["texto"]) for p in palabras[i:i + len(f.split())]] == normal(f).split()), 0)
        if not n:
            continue
        g = _entre_pausas(palabras, i)
        llave = f"{palabras[i + n - 1]['fin']:.2f}"
        decision = decisiones.get(llave)
        if decision is None and not _solo_orden(palabras, g):
            continue
        fin = g[-1] if _solo_orden(palabras, g) else i + n - 1
        reinicios.update(g if _solo_orden(palabras, g) else range(i, i + n))
        if decision == "rechazar":
            quitar(list(range(g[0] if _solo_orden(palabras, g) else i, fin + 1)), "«desde el principio» (solo la orden)")
        elif decision is not None or _retoma(palabras, g[0], fin, len(palabras)) \
                or _contiene(" ".join(normal(palabras[x]["texto"]) for x in g), AL_CAMAROGRAFO):
            quitar(list(range(desde_segundo(decision, 0) if isinstance(decision, (int, float)) else 0, fin + 1)),
                   "reinicio: «desde el principio»")
        else:
            a_revisar(llave, " ".join(palabras[x]["texto"] for x in range(i, i + n)),
                      {"confianza": "baja", "fuente": "reinicio", "pistas": {}}, 0, fin, False)

    # 2) Palabra clave «corte» o palmada: fuera el bloque donde se dijo (el intento fallido)
    clave = {normal(c) for c in (palabras_corte or PALABRAS_CORTE)}
    bls = bloques(palabras)
    marcas = [i for i, p in enumerate(palabras) if normal(p["texto"]) in clave] if es else []
    for t in palmadas or []:
        anteriores = [i for i, p in enumerate(palabras) if p["fin"] <= t]
        if anteriores:
            marcas.append(anteriores[-1])

    marca_ini = {normal(x) for x in PALABRAS_MARCA}
    ultimo = 0
    for n_m, m in enumerate(sorted(set(marcas)), 1):
        es_palmada = normal(palabras[m]["texto"]) not in clave
        motivo = "palmada: intento descartado" if es_palmada else "palabra clave «corte»"
        r = analizar_intento(palabras, m, clave, bls, desde_min=ultimo)
        llave = f"{palabras[m]['fin']:.2f}"
        decision = decisiones.get(llave)
        clase = "segura" if es_palmada or palabras_corte else clase_de_marca(palabras, m, r)
        if clase == "no" and decision is None:
            continue  # «la vida es corta», «un corte de pelo»: es contenido
        inicio = r["inicio"]
        if isinstance(decision, (int, float)):
            inicio = desde_segundo(decision, r["inicio"])
        largo_intento = palabras[m]["fin"] - palabras[inicio]["inicio"]
        aplicar = decision in ("aceptar",) or isinstance(decision, (int, float)) or \
            (decision is None and clase == "segura" and (not largo or r["confianza"] == "alta")
             and (r["confianza"] != "baja" or largo_intento <= INTENTO_MAX))
        if decision == "rechazar":
            aplicar = False
            quitar([m], motivo + " (solo la marca)") if not es_palmada else None
        if aplicar:
            quitar(list(range(inicio, m + 1)), f"{motivo} · confianza {r['confianza']} ({r['fuente']})")
        if decision is None and (r["confianza"] != "alta" or not aplicar):
            a_revisar(llave, "palmada" if es_palmada else palabras[m]["texto"], r, inicio, m, aplicar)
        ultimo = m + 1
    # «marca» dicha sola, entre pausas, es una señal y no queda en el video; «tu marca» es contenido
    for i, p in enumerate(palabras):
        if es and normal(p["texto"]) in marca_ini and len(_entre_pausas(palabras, i)) == 1:
            quitar([i], "palabra «marca»")

    # 3) Frases dirigidas al camarógrafo: solo si toda la frase es una orden y va entre pausas
    for g in frases(palabras) if es else []:
        f = _contiene(" ".join(normal(palabras[i]["texto"]) for i in g), AL_CAMAROGRAFO)
        if not f or not any(quedan[i] for i in g) or reinicios & set(g):
            continue
        sola = _hueco_antes(palabras, g[0]) > PAUSA_ORDEN and _hueco_despues(palabras, g[-1]) > PAUSA_ORDEN
        pregunta = palabras[g[-1]]["texto"].rstrip().endswith("?")
        if not _solo_orden(palabras, g):
            # «¿quedó bien ahí?» también va al camarógrafo, pero trae otras palabras: que lo decidan
            dudosa = normal(f) in DE_RODAJE or (sola and pregunta and len(g) <= 4 and len(f.split()) == 1)
        else:
            retoma = _retoma(palabras, g[0], g[-1])
            if retoma or (sola and normal(f) not in AMBIGUAS):
                quitar(g, f"hablando al camarógrafo («{f}»)")
                continue
            dudosa = True
        if dudosa:
            revisar.append({"motivo": f"¿habla con el camarógrafo? («{f}»), se dejó", "texto": ctx(g[0], g[-1] + 1),
                            "inicio": palabras[g[0]]["inicio"], "fin": palabras[g[-1]]["fin"]})

    # 4) Tartamudeos
    for i in tartamudeos(palabras):
        quitar([i], "tartamudeo")
    if quitar_muletillas:
        for i in range(len(palabras)):
            if quedan[i] and _es_muletilla(palabras, i, idioma):
                quitar([i], "muletilla")
    tomas_plan = []
    if quitar_repetidas:
        # 5) La misma frase dicha varias veces: se queda la mejor toma
        vistas = set()
        for tomas in tomas_repetidas(palabras, quedan, idioma):
            r = elegir_toma(palabras, tomas, quedan, mapa, idioma)
            llave = f"toma-{palabras[tomas[0][0]]['inicio']:.2f}"
            decision = decisiones.get(llave)
            k = r["elegida"]
            if isinstance(decision, (int, float)) and 1 <= int(decision) <= len(tomas):
                k, r["razon"] = int(decision) - 1, "así se decidió"
            # intentos de verdad: con pausa (o una orden ya quitada) entre uno y otro
            separadas = all(palabras[y[0]]["inicio"] - palabras[x[-1]]["fin"] >= PAUSA_TOMA or y[0] - x[-1] > 1
                            for x, y in zip(tomas, tomas[1:]))
            frase = ctx(tomas[k][0], min(tomas[k][-1] + 1, tomas[k][0] + 8))
            aplicar = decision != "rechazar" and (decision is not None or (separadas and not largo))
            motivo = (f"«{frase}…» se dijo {len(tomas)} veces: queda la toma {k + 1} porque {r['razon']}."
                      if aplicar else f"«{frase}…» se dijo {len(tomas)} veces y se dejaron todas; "
                                      f"la mejor parece la {k + 1} ({r['razon']}).")
            tomas_plan.append({"id": llave, "elegida": k + 1, "aplicado": aplicar, "motivo": motivo,
                               "tomas": [{"inicio": palabras[g[0]]["inicio"], "fin": palabras[g[-1]]["fin"],
                                          "texto": ctx(g[0], g[-1] + 1), "defectos": p}
                                         for g, p in zip(tomas, r["puntos"])]})
            vistas.update(i for g in tomas for i in g)
            if aplicar:
                for n, g in enumerate(tomas):
                    if n != k:
                        quitar(g, f"toma repetida (queda la {k + 1}: {r['razon']})")
            elif decision is None:
                revisar.append({"motivo": f"¿toma repetida? {motivo}", "texto": ctx(tomas[0][0], tomas[-1][-1] + 1),
                                "inicio": palabras[tomas[0][0]]["inicio"], "fin": palabras[tomas[-1][-1]]["fin"]})
        # parecidas pero no iguales (puede ser a propósito): que lo decida Claude o Jose
        gs = [g for g in frases(palabras) if any(quedan[i] for i in g)]
        for g, h in zip(gs, gs[1:]):
            if vistas & set(g) and vistas & set(h):
                continue
            a = [normal(palabras[i]["texto"]) for i in g if quedan[i]]
            b = [normal(palabras[i]["texto"]) for i in h if quedan[i]]
            if _repetida(a, b):
                revisar.append({"motivo": "¿toma repetida? frases parecidas, se dejaron las dos",
                                "texto": " / ".join(" ".join(palabras[i]["texto"] for i in x) for x in (g, h)),
                                "inicio": palabras[g[0]]["inicio"], "fin": palabras[h[-1]]["fin"]})

    # Une palabras consecutivas en tramos; corta donde hay pausa larga, palabra quitada o sonido sin palabras
    tramos = []
    previo = None
    for i, p in enumerate(palabras):
        if not quedan[i]:
            previo = None
            continue
        if previo is not None:
            hueco = p["inicio"] - palabras[previo]["fin"]
            # respiraciones y sonidos sueltos solo se quitan si la pausa ya es larga (orgánico)
            ruido_suelto = mapa is not None and hueco > pausa_max and mapa.hay_sonido(palabras[previo]["fin"] + 0.05,
                                                                                p["inicio"] - 0.05)
            if hueco <= pausa_max and not ruido_suelto:
                tramos[-1]["fin_palabra"] = p["fin"]
                tramos[-1]["palabras"].append(i)
                previo = i
                continue
            if ruido_suelto:
                descartes.append({"motivo": "sonido sin palabras (muletilla o respiración)", "texto": "",
                                  "inicio": palabras[previo]["fin"], "fin": p["inicio"]})
        tramos.append({"inicio_palabra": p["inicio"], "fin_palabra": p["fin"], "palabras": [i]})
        previo = i

    # Bordes: un poco de aire y ajuste al valle de energía, sin invadir la palabra vecina
    plan = []
    for k, t in enumerate(tramos):
        izq_lim = palabras[t["palabras"][0] - 1]["fin"] if t["palabras"][0] > 0 else 0.0
        der_lim = palabras[t["palabras"][-1] + 1]["inicio"] if t["palabras"][-1] + 1 < len(palabras) else None
        a_ini = AIRE_ANTES if aire is None else aire
        a_fin = AIRE_DESPUES if aire is None else aire
        ini = max(t["inicio_palabra"] - a_ini, izq_lim)
        fin = t["fin_palabra"] + a_fin
        if der_lim is not None:
            fin = min(fin, der_lim)
        if duracion_total is not None:
            fin = min(fin, duracion_total)
        if mapa is not None:
            ini = mapa.valle(ini, 0.06, limite_izq=izq_lim, limite_der=t["inicio_palabra"])
            fin = mapa.valle(fin, 0.06, limite_izq=t["fin_palabra"], limite_der=der_lim)
        plan.append({"inicio": round(ini, 3), "fin": round(fin, 3), "palabras": t["palabras"],
                     "texto": " ".join(palabras[i]["texto"] for i in t["palabras"])})

    # Fusiona tramos que quedaron solapados o pegados
    # y también los separados por un silencio que no vale la pena cortar (ahorra menos de AHORRO_MIN
    # y no hay ninguna palabra quitada en medio)
    final = []
    for s in plan:
        if final:
            entre = range(final[-1]["palabras"][-1] + 1, s["palabras"][0])
            solo_silencio = all(quedan[i] for i in entre)
            hueco = s["inicio"] - final[-1]["fin"]
            if hueco <= 0.01 or (solo_silencio and hueco < AHORRO_MIN):
                final[-1]["fin"] = max(final[-1]["fin"], s["fin"])
                final[-1]["texto"] += " " + s["texto"]
                final[-1]["palabras"] = final[-1]["palabras"] + s["palabras"]
                continue
        final.append(s)
    anotar_palabras(final, len(palabras), [p.get("i", k) for k, p in enumerate(palabras)])
    dur_orig = duracion_total or (palabras[-1]["fin"] if palabras else 0)
    dur_final = sum(s["fin"] - s["inicio"] for s in final)
    descartes.sort(key=lambda d: d["inicio"])
    return {"tramos": final, "descartes": descartes, "revisar": revisar, "tomas": tomas_plan,
            "duracion_original_s": round(dur_orig, 2), "duracion_final_s": round(dur_final, 2)}
