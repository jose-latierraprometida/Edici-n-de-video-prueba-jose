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
        # «ca- casa» es sílaba cortada, pero «a alguien» o «de decir» son palabras reales: no se tocan
        cortada = len(a) <= 3 and b.startswith(a) and len(b) > len(a) and a not in VACIAS
        if pegadas and (a == b or cortada or palabras[i]["texto"].rstrip().endswith("-")):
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


def analizar_intento(palabras: list[dict], m: int, clave: set, bls: list[list[int]], desde_min: int = 0) -> dict:
    """Dónde empezó el intento descartado por la marca en m, con varias pistas y una confianza.

    Pistas: «marca» dicha antes · repetición literal · mismo contenido dicho distinto ·
    turno de quien habla (con dos micrófonos) · última pausa larga.
    """
    marcas_ini = {normal(x) for x in PALABRAS_MARCA}
    pistas = {}
    # a) «marca» explícita antes del corte
    for j in range(m - 1, desde_min - 1, -1):
        if normal(palabras[j]["texto"]) in marcas_ini:
            pistas["marca"] = j
            break
    # b) repetición literal del comienzo
    despues_idx = [i for i in range(m + 1, min(m + 16, len(palabras))) if normal(palabras[i]["texto"]) not in clave]
    despues = [normal(palabras[i]["texto"]) for i in despues_idx[:5]]
    antes = [normal(p["texto"]) for p in palabras[:m]]
    for n in (3, 2):
        if "repeticion" in pistas or len(despues) < n:
            continue
        for j in range(m - n, desde_min - 1, -1):
            if antes[j: j + n] == despues[:n]:
                pistas["repeticion"] = j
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
    return {"inicio": inicio, "confianza": conf, "fuente": fuente, "pistas": pistas}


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


def planificar(palabras: list[dict], mapa: MapaEnergia | None = None, *, aire: float | None = None,
               pausa_max: float = PAUSA_MAX, quitar_muletillas: bool = True, quitar_repetidas: bool = True,
               duracion_total: float | None = None, palabras_corte: list[str] | None = None,
               palmadas: list[float] | None = None, largo: bool = False,
               decisiones: dict | None = None) -> dict:
    """Devuelve el plan de edición: tramos a conservar (en segundos del video original) y lo descartado.

    largo=True (podcast/conversación): un «corte» solo se aplica solo si la confianza es alta;
    los demás van a la lista «revisar» con su contexto. `decisiones` aplica lo decidido en esa lista:
    {"<segundo de la marca>": "aceptar" | "rechazar" | <segundo de inicio>}.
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
    def ctx(i0, i1):
        return " ".join(p["texto"] for p in palabras[max(i0, 0):max(min(i1, len(palabras)), 0)])

    marca_ini = {normal(x) for x in PALABRAS_MARCA}
    ultimo = 0
    for n_m, m in enumerate(sorted(set(marcas)), 1):
        es_palmada = normal(palabras[m]["texto"]) not in clave
        motivo = "palmada: intento descartado" if es_palmada else "palabra clave «corte»"
        r = analizar_intento(palabras, m, clave, bls, desde_min=ultimo)
        llave = f"{palabras[m]['fin']:.2f}"
        decision = decisiones.get(llave)
        inicio = r["inicio"]
        if isinstance(decision, (int, float)):
            inicio = next((i for i, p in enumerate(palabras) if p["inicio"] >= decision - 0.05), r["inicio"])
        aplicar = decision in ("aceptar",) or isinstance(decision, (int, float)) or \
            (decision is None and (not largo or r["confianza"] == "alta"))
        if decision == "rechazar":
            aplicar = False
            quitar([m], motivo + " (solo la marca)") if not es_palmada else None
        if aplicar:
            quitar(list(range(inicio, m + 1)), f"{motivo} · confianza {r['confianza']} ({r['fuente']})")
        if decision is None and r["confianza"] != "alta":
            revisar.append({
                "id": llave, "tipo": "corte", "confianza": r["confianza"], "fuente": r["fuente"],
                "aplicado": aplicar, "marca_s": palabras[m]["fin"],
                "sugerencia": {"inicio": palabras[inicio]["inicio"], "fin": palabras[m]["fin"]},
                "se_quitaria": ctx(inicio, m + 1),
                "contexto_antes": ctx(inicio - 25, inicio),
                "contexto_despues": ctx(m + 1, m + 20),
                "alternativas": {k: {"inicio": palabras[v]["inicio"], "desde": ctx(v, v + 8)}
                                 for k, v in r["pistas"].items() if v != inicio},
            })
        ultimo = m + 1
    # la palabra «marca» nunca queda en el video
    for i, p in enumerate(palabras):
        if normal(p["texto"]) in marca_ini:
            quitar([i], "palabra «marca»")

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
    for s in final:
        s.pop("palabras", None)
    dur_orig = duracion_total or (palabras[-1]["fin"] if palabras else 0)
    dur_final = sum(s["fin"] - s["inicio"] for s in final)
    descartes.sort(key=lambda d: d["inicio"])
    return {"tramos": final, "descartes": descartes, "revisar": revisar,
            "duracion_original_s": round(dur_orig, 2), "duracion_final_s": round(dur_final, 2)}
