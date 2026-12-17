"""Motor de cortes: decide qué partes del video quedan.

Quita silencios largos, muletillas, sonidos sin palabras y tomas repetidas (deja la última),
y coloca cada corte en el valle de energía más cercano.
"""
import re
import unicodedata

from .energia import MapaEnergia

MULETILLAS = {"eh", "ehh", "ehhh", "em", "emm", "mm", "mmm", "hmm", "ah", "ahh", "este", "esteee", "o sea", "osea"}
SIEMPRE_MULETILLA = {"eh", "ehh", "ehhh", "em", "emm", "mm", "mmm", "hmm", "ah", "ahh"}


# Frases dirigidas al camarógrafo o a uno mismo: la frase que las contiene se descarta
AL_CAMAROGRAFO = [
    "espera", "esperá", "espérate", "otra vez", "de nuevo", "otra toma", "repito", "lo repito", "vuelvo",
    "quedo", "quedó", "salio bien", "salió bien", "se grabo", "se grabó", "esta grabando", "está grabando",
    "me equivoque", "me equivoqué", "perdon", "perdón", "ay no", "no no no", "mierda", "uy", "ya va",
    "desde el principio", "arranco de nuevo", "empiezo otra vez",
]
# Palabras clave: todo lo dicho en el bloque anterior (hasta la última pausa larga) se descarta
PALABRAS_CORTE = ["corte", "corta", "cortá"]
# Reinicio total: se descarta todo lo anterior
REINICIO_TOTAL = ["desde el principio", "desde cero"]


def normal(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", "", t).strip()


def _es_muletilla(palabras, i) -> bool:
    w = normal(palabras[i]["texto"])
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


def tartamudeos(palabras: list[dict]) -> list[int]:
    """Índices a quitar: palabra repetida seguida ("que que") o sílaba cortada ("ca- casa")."""
    fuera = []
    for i in range(len(palabras) - 1):
        a, b = normal(palabras[i]["texto"]), normal(palabras[i + 1]["texto"])
        if not a:
            continue
        pegadas = palabras[i + 1]["inicio"] - palabras[i]["fin"] < 0.6
        if pegadas and (a == b or (len(a) <= 3 and b.startswith(a) and len(b) > len(a))
                        or palabras[i]["texto"].rstrip().endswith("-")):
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


def _inicio_del_intento(palabras: list[dict], m: int, clave: set, bls: list[list[int]]) -> int:
    """Desde qué palabra empezó el intento que se descarta con la marca en m.

    1) Si después de la marca se repite el comienzo del intento (lo normal al volver a empezar),
       el intento empieza donde se dijeron esas mismas palabras por última vez antes de la marca.
    2) Si no, desde la última pausa larga.
    """
    despues = [normal(p["texto"]) for p in palabras[m + 1: m + 6] if normal(p["texto"]) not in clave]
    antes = [normal(p["texto"]) for p in palabras[: m]]
    for n in (3, 2):
        if len(despues) < n:
            continue
        clave_n = despues[:n]
        for j in range(m - n, -1, -1):
            if antes[j: j + n] == clave_n:
                return j
    bloque = next(b for b in bls if m in b)
    return bloque[0]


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


def planificar(palabras: list[dict], mapa: MapaEnergia | None = None, *, aire: float = 0.08,
               pausa_max: float = 0.30, quitar_muletillas: bool = True, quitar_repetidas: bool = True,
               duracion_total: float | None = None, palabras_corte: list[str] | None = None,
               palmadas: list[float] | None = None) -> dict:
    """Devuelve el plan de edición: tramos a conservar (en segundos del video original) y lo descartado."""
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

    # 1) Reinicio total ("desde el principio"): fuera todo lo anterior
    texto_idx = [(i, normal(p["texto"])) for i, p in enumerate(palabras)]
    for i in range(len(palabras)):
        ventana = " ".join(t for _, t in texto_idx[i:i + 3])
        if _contiene(ventana, REINICIO_TOTAL) and ventana.startswith(normal(palabras[i]["texto"])):
            quitar(list(range(0, min(i + 3, len(palabras)))), "reinicio: «desde el principio»")

    # 2) Palabra clave «corte» o palmada: fuera el bloque donde se dijo (el intento fallido)
    clave = {normal(c) for c in (palabras_corte or PALABRAS_CORTE)}
    bls = bloques(palabras)
    marcas = [i for i, p in enumerate(palabras) if normal(p["texto"]) in clave]
    for t in palmadas or []:
        anteriores = [i for i, p in enumerate(palabras) if p["fin"] <= t]
        if anteriores:
            marcas.append(anteriores[-1])
    for m in sorted(set(marcas)):
        motivo = "palmada: intento descartado" if normal(palabras[m]["texto"]) not in clave else "palabra clave «corte»"
        inicio = _inicio_del_intento(palabras, m, clave, bls)
        quitar(list(range(inicio, m + 1)), motivo)

    # 3) Frases dirigidas al camarógrafo
    for g in frases(palabras):
        f = _contiene(" ".join(normal(palabras[i]["texto"]) for i in g), AL_CAMAROGRAFO)
        # una palabra suelta («quedó», «espera») solo cuenta en frases cortas: «¿quedó?», «espera, espera»
        if f and len(f.split()) == 1:
            primera = normal(palabras[g[0]]["texto"])
            pregunta = palabras[g[-1]]["texto"].rstrip().endswith("?")
            if len(g) > 4 or not (primera == normal(f) or pregunta):
                f = None
        if f:
            quitar(g, f"hablando al camarógrafo («{f}»)")

    # 4) Tartamudeos
    for i in tartamudeos(palabras):
        quitar([i], "tartamudeo")
    if quitar_muletillas:
        for i in range(len(palabras)):
            if quedan[i] and _es_muletilla(palabras, i):
                quitar([i], "muletilla")
    if quitar_repetidas:
        gs = frases(palabras)
        for g, h in zip(gs, gs[1:]):
            a = [normal(palabras[i]["texto"]) for i in g if quedan[i]]
            b = [normal(palabras[i]["texto"]) for i in h if quedan[i]]
            if _repetida(a, b):
                if len(a) < len(b):  # intento cortado y luego completo: se quita seguro
                    quitar(g, "toma repetida (se deja la última)")
                else:  # dos frases completas parecidas: que lo decida Claude o Jose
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
            ruido_suelto = mapa is not None and hueco > 0.2 and mapa.hay_sonido(palabras[previo]["fin"] + 0.05,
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
        ini = max(t["inicio_palabra"] - aire, izq_lim)
        fin = t["fin_palabra"] + aire
        if der_lim is not None:
            fin = min(fin, der_lim)
        if duracion_total is not None:
            fin = min(fin, duracion_total)
        if mapa is not None:
            ini = mapa.valle(ini, 0.06, limite_izq=izq_lim, limite_der=t["inicio_palabra"])
            fin = mapa.valle(fin, 0.06, limite_izq=t["fin_palabra"], limite_der=der_lim)
        plan.append({"inicio": round(ini, 3), "fin": round(fin, 3),
                     "texto": " ".join(palabras[i]["texto"] for i in t["palabras"])})

    # Fusiona tramos que quedaron solapados o pegados
    final = []
    for s in plan:
        if final and s["inicio"] <= final[-1]["fin"] + 0.01:
            final[-1]["fin"] = max(final[-1]["fin"], s["fin"])
            final[-1]["texto"] += " " + s["texto"]
        else:
            final.append(s)
    dur_orig = duracion_total or (palabras[-1]["fin"] if palabras else 0)
    dur_final = sum(s["fin"] - s["inicio"] for s in final)
    descartes.sort(key=lambda d: d["inicio"])
    return {"tramos": final, "descartes": descartes, "revisar": revisar,
            "duracion_original_s": round(dur_orig, 2), "duracion_final_s": round(dur_final, 2)}
