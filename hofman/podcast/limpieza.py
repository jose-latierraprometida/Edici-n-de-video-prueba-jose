"""Errores del podcast: qué se quita solo, qué se pregunta y qué se deja.

Regla de oro: ante la duda, el contenido SE QUEDA y se marca. Usa las piezas del motor de reels
(frases, intentos, valle de energía), pero con otro criterio: en una conversación «perdón», «espera»
o «no, no, no» son parte de lo que se cuenta. Las muletillas y las pausas naturales no se tocan.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import numpy as np

from ..reels.cortes import _contenido, frases, normal
from ..reels.energia import MapaEnergia

SILENCIO_MAX = 2.0        # pausas más largas se acortan; las demás son parte de la conversación
SILENCIO_QUEDA = 0.9
REPETIDA_VENTANA = 45.0   # s para buscar la misma frase dicha otra vez

# Solo se dicen fuera de la conversación
SEGURAS = [
    "esta grabando", "estas grabando", "estamos grabando", "sigue grabando", "quedo grabando", "dejo de grabar",
    "otra toma", "la toma", "repitamos", "repitelo", "repetilo", "lo repito", "lo repetimos", "volvamos a empezar",
    "arranquemos de nuevo", "arranco de nuevo", "empecemos de nuevo", "empiezo otra vez", "vuelvo a empezar",
    "me equivoque diciendo", "esto lo cortas", "eso lo cortas", "eso lo cortamos", "esto lo editas", "eso lo editas",
    "lo quitas en edicion", "en edicion", "el microfono", "la camara", "las camaras", "se apago", "se descargo",
    "la bateria", "la memoria esta", "mira a la camara", "no mires a la camara", "tres dos uno", "3 2 1",
    "cuando quieras", "cuando quieran", "cuando digas", "listo dale", "dale pues", "silencio por favor",
    "hazte mas", "hacete mas", "correte", "acomodate", "se ve bien", "se oye bien", "se escucha bien", "probando",
]
# Pueden ser parte de lo que se cuenta: solo suman si hay otra pista
DUDOSAS = ["espera", "esperame", "esperate", "perdon", "me equivoque", "otra vez", "de nuevo", "ay no", "se me fue",
           "como era", "que iba a decir", "en que iba", "me perdi", "corte", "corta", "listo", "ya"]
# Quien habla se perdió: casi siempre viene charla fuera del episodio. Se marca para leer, nunca se quita solo
PERDIDAS = ["se me fue la idea", "en que ibamos", "en que iba", "me perdi", "que iba a decir", "no me hice entender", "me enrede"]


def _tiene(texto: str, lista) -> str | None:
    return next((f for f in lista if re.search(rf"\b{re.escape(f)}\b", texto)), None)


def _txt(palabras, idx) -> str:
    return " ".join(palabras[i]["texto"] for i in idx)


def frases_de(palabras: list[dict]) -> list[dict]:
    out = []
    for g in frases(palabras, pausa=0.6):
        q = [palabras[i].get("quien", -1) for i in g]
        q = [x for x in q if x >= 0]
        out.append({"idx": g, "inicio": palabras[g[0]]["inicio"], "fin": palabras[g[-1]]["fin"],
                    "texto": _txt(palabras, g), "norm": " ".join(normal(palabras[i]["texto"]) for i in g).strip(),
                    "quien": max(set(q), key=q.count) if q else -1})
    return out


def voz_fuera(movs: list, voz: np.ndarray, quieta: float = 0.45, paso: float = 0.1, minimo: float = 1.2) -> list[tuple]:
    """Tramos donde se oye voz y TODAS las bocas se ven quietas: habla alguien detrás de cámara."""
    if len(movs) < 2:
        return []
    from .multicam import HABLA
    M = np.vstack(movs)[:, : len(voz)]
    q = voz[: M.shape[1]] & ~np.isnan(M).any(axis=0) & (np.nan_to_num(M, nan=9).max(axis=0) < quieta * HABLA)
    k = 4
    q = np.convolve(q.astype(float), np.ones(2 * k + 1) / (2 * k + 1), "same") > 0.6
    d = np.diff(np.concatenate([[0], q.astype(int), [0]]))
    return [(a * paso, b * paso) for a, b in zip(np.where(d > 0)[0], np.where(d < 0)[0]) if (b - a) * paso >= minimo]


def proponer(palabras: list[dict], mapa: MapaEnergia, dur: float, fuera_cam: list[tuple] = ()) -> list[dict]:
    """Lista de cortes {inicio, fin, motivo, confianza (0-1), texto}. 1 = seguro."""
    fr = frases_de(palabras)
    out = []

    def pon(a, b, motivo, conf, texto):
        out.append({"inicio": a, "fin": b, "motivo": motivo, "confianza": round(conf, 2), "texto": texto})

    # 1) alguien detrás de cámara / indicaciones de grabación
    for i, f in enumerate(fr):
        d = f["fin"] - f["inicio"]
        n = len(f["idx"])
        cubre = sum(max(0, min(f["fin"], b) - max(f["inicio"], a)) for a, b in fuera_cam) / max(d, 0.1)
        seg, dud = _tiene(f["norm"], SEGURAS), _tiene(f["norm"], DUDOSAS)
        if seg and n > 8 and cubre < 0.5:      # frase larga dicha por quien está en cámara: es conversación
            seg, dud = None, seg
        solo_corte = f["norm"] in ("corte", "corta", "corten") and n == 1
        c = 0.0
        c += 0.55 if seg else 0.2 if dud else 0
        c += 0.35 if cubre > 0.6 else 0
        c += 0.15 if seg and n <= 7 else 0
        c = 0.9 if solo_corte and cubre > 0.3 else 0.6 if solo_corte else c
        f["prod"] = c
        if c >= 0.35 and (seg or solo_corte or (dud and cubre > 0.6) or (cubre > 0.75 and d > 1.2)):
            pon(f["inicio"], f["fin"], "charla de producción" + (f" («{seg}»)" if seg else ""), min(c, 0.95), f["texto"])

    for f in fr:
        if (x := _tiene(f["norm"], PERDIDAS)) and f["prod"] < 0.35:
            pon(f["inicio"], f["fin"], f"se perdió el hilo («{x}»)", 0.5, f["texto"])

    # 1b) arranque verdadero: la última cuenta («3, 2, 1») o el último saludo repetido del comienzo.
    #     Todo lo de antes son intentos y charla de cámara.
    ini = arranque(palabras, fr, dur)
    if ini:
        ant = max([p["fin"] for p in palabras if p["fin"] <= ini[0]], default=0.0)      # que no se cuele el «uno» del conteo
        pon(0.0, max(ini[0] - 0.25, min(ant + 0.08, ini[0] - 0.05), 0), "antes de empezar", ini[1], _txt(palabras, [i for i, p in enumerate(palabras) if p["fin"] <= ini[0]]))
    fin = despedida(palabras, fr, dur)
    if fin:
        pon(fin + 0.8, dur, "después de la despedida", 0.7, _txt(palabras, [i for i, p in enumerate(palabras) if p["inicio"] >= fin]))

    # 2) la misma frase dicha otra vez: se queda la última
    for i, f in enumerate(fr):
        if ini and f["inicio"] < ini[0]:      # los intentos de antes ya salieron; no se pueden comer el saludo bueno
            continue
        a = _contenido(palabras, f["idx"])
        na = f["norm"].split()
        if len(na) < 5 or len(set(a)) < 3:
            continue
        for j in range(i + 1, len(fr)):
            g = fr[j]
            if g["inicio"] - f["fin"] > REPETIDA_VENTANA:
                break
            if f["quien"] != g["quien"] and -1 not in (f["quien"], g["quien"]):
                continue
            nb = g["norm"].split()
            if len(nb) < 5:
                continue
            m = min(len(na), len(nb))
            igual = SequenceMatcher(None, na[:m], nb[:m]).ratio()
            arranca = na[:4] == nb[:4]
            if igual < 0.72 and not (arranca and igual > 0.55):
                continue
            entre = fr[i + 1:j]
            marca = any(x["prod"] >= 0.35 or _tiene(x["norm"], DUDOSAS) for x in entre)
            corta = not re.search(r"[.!?…]$", f["texto"].strip()) and len(na) < len(nb)
            c = 0.45 + 0.3 * igual * (igual > 0.8) + (0.25 if marca else 0) + (0.1 if corta else 0)
            # si entre las dos se dijo algo distinto y largo, no fue un segundo intento
            medio = sum(len(x["idx"]) for x in entre if x["prod"] < 0.35)
            c -= 0.25 if medio > 12 else 0
            if c >= 0.45:
                pon(f["inicio"], g["inicio"], "frase repetida (se deja la última)", min(c, 0.95), _txt(palabras, range(f["idx"][0], g["idx"][0])))
            break

    # 3) silencios largos de verdad: sin palabras y sin sonido (una risa no es silencio)
    puntos = [(0.0, 0.0)] + [(p["inicio"], p["fin"]) for p in palabras] + [(dur, dur)]
    for k, ((_, a), (b, _)) in enumerate(zip(puntos, puntos[1:])):
        borde = k == 0 or k == len(puntos) - 2
        if b - a <= (0.6 if borde else SILENCIO_MAX):
            continue
        islas = [] if borde else mapa.islas_de_voz(a + 0.15, b - 0.15, unir=0.3, minimo=0.25)
        lim = [a] + [x for i in islas for x in i] + [b]
        for x, y in zip(lim[::2], lim[1::2]):
            if k == 0:
                pon(0.0, max(b - 0.25, 0), "antes de empezar", 1.0, "")
            elif k == len(puntos) - 2:
                pon(min(a + 0.8, dur), dur, "después de terminar", 1.0, "")
            elif y - x > SILENCIO_MAX:
                pon(x + SILENCIO_QUEDA * 0.55, y - SILENCIO_QUEDA * 0.45, "silencio largo", 1.0, "")
    antes = [c for c in out if c["motivo"] == "antes de empezar" and c["confianza"] >= AUTO]
    for c in sorted(antes, key=lambda c: c["fin"])[-1:]:
        out = [x for x in out if x is c or x["fin"] > c["fin"] + 0.3]
        for x in out:
            if x is not c and x["inicio"] < c["fin"]:
                x["inicio"] = c["fin"]
    out.sort(key=lambda c: (c["inicio"], -c["fin"]))
    return _numerar(_unir(out))


SALUDO = r"\b(hola|bienvenid\w*|buenos dias|buenas tardes|buenas noches)\b"
NUM = {"3": "tres", "2": "dos", "1": "uno"}


def arranque(palabras: list[dict], fr: list[dict], dur: float) -> tuple[float, float] | None:
    """(segundo donde empieza de verdad, confianza), si antes hubo intentos."""
    lim = min(max(dur * 0.25, 120), 480)
    ws = [NUM.get(normal(p["texto"]), normal(p["texto"])) for p in palabras]
    cuentas = [i for i in range(len(ws) - 2) if ws[i:i + 3] == ["tres", "dos", "uno"] and palabras[i]["inicio"] < lim]
    if cuentas:
        k = cuentas[-1] + 3
        if k < len(ws):
            sigue = " ".join(ws[k:k + 14])
            return palabras[k]["inicio"], 0.95 if re.search(SALUDO, sigue) else 0.75
    saludos = [f for f in fr if f["inicio"] < lim and re.search(SALUDO, " ".join(f["norm"].split()[:4]))]
    for f in reversed(saludos):
        previos = [g for g in saludos if g["inicio"] < f["inicio"] - 4 and
                   SequenceMatcher(None, g["norm"].split()[:8], f["norm"].split()[:8]).ratio() > 0.6]
        if previos:
            return f["inicio"], 0.88
    return None


def despedida(palabras, fr, dur) -> float | None:
    """Fin de la última despedida, si después de ella siguieron hablando."""
    cola = [f for f in fr if f["inicio"] > dur - min(max(dur * 0.12, 60), 240)]
    for f in reversed(cola):
        if re.search("chao|hasta la proxima|nos vemos en|hasta el proximo|nos escuchamos", f["norm"]):
            sig = [g for g in fr if g["inicio"] > f["fin"] + 0.1]
            return f["fin"] if sum(len(g["idx"]) for g in sig) >= 4 else None
    return None


def _unir(cs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for c in cs:
        if out and c["inicio"] < out[-1]["fin"] + 0.05 and c["motivo"] != "silencio largo" and out[-1]["motivo"] != "silencio largo":
            o = out[-1]
            if c["fin"] > o["fin"]:
                o["fin"] = c["fin"]
                o["texto"] = (o["texto"] + " " + c["texto"]).strip()
            if c["motivo"] not in o["motivo"]:
                o["motivo"] += " + " + c["motivo"]
                o["confianza"] = round(min(1 - (1 - o["confianza"]) * (1 - c["confianza"]), 0.97), 2)
        else:
            out.append(dict(c))
    return out


def _numerar(cs):
    n = 0
    for c in cs:
        if c["confianza"] < 1:
            n += 1
            c["id"] = f"c{n}"
    return cs


AUTO = 0.85               # de aquí para arriba se quita solo


def decidir(cortes: list[dict], decisiones: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(cortes que se aplican, dudas). `decisiones`: lo que ya resolvió Claude al leer, o Jose:
    {"quitar": [{"inicio","fin","motivo"}], "aceptar": [ids], "dejar": [ids], "preguntar": [{"id" | "inicio","fin","pregunta"}]}"""
    d = decisiones or {}
    aplicar, dudas = [], []
    preg = {p.get("id"): p for p in d.get("preguntar", []) if p.get("id")}
    for c in cortes:
        i = c.get("id")
        if i in d.get("dejar", []):
            continue
        if i in preg:
            dudas.append({**c, "pregunta": preg[i].get("pregunta", "¿Quito esto?")})
        elif c["confianza"] >= AUTO or i in d.get("aceptar", []):
            aplicar.append(c)
        elif not d.get("leido"):
            dudas.append({**c, "pregunta": "¿Quito esto?"})
    aplicar += [{"confianza": 1.0, "texto": "", **q} for q in d.get("quitar", [])]
    dudas += [{"confianza": 0.5, "texto": "", "motivo": "criterio", **p} for p in d.get("preguntar", []) if not p.get("id")]
    return sorted(aplicar, key=lambda c: c["inicio"]), sorted(dudas, key=lambda c: c["inicio"])


def tramos(cortes: list[dict], dur: float, palabras: list[dict], mapa: MapaEnergia, minimo: float = 0.6) -> list[tuple[float, float]]:
    """Lo que queda. Cada borde se acomoda al valle de energía sin morder la palabra vecina, dejando aire."""
    ini = np.array([p["inicio"] for p in palabras])
    fin = np.array([p["fin"] for p in palabras])
    out, t = [], 0.0
    for c in cortes:
        a, b = c["inicio"], c["fin"]
        if c["motivo"] not in ("silencio largo", "antes de empezar", "después de terminar", "después de la despedida"):
            # a: después de la última palabra que se queda; b: antes de la primera que vuelve
            prev = fin[ini < a - 0.02]
            sig = ini[ini >= b - 0.02]
            pa = float(prev.max()) if len(prev) else 0.0
            sb = float(sig.min()) if len(sig) else dur
            a = mapa.valle(min(pa + 0.25, a), 0.12, limite_izq=pa, limite_der=max(a, pa))
            b = mapa.valle(max(sb - 0.18, b - 0.18), 0.10, limite_izq=max(b - 0.3, a), limite_der=sb)
        if a - t >= minimo:
            out.append((t, a))
        t = max(t, b)
    if dur - t >= minimo:
        out.append((t, dur))
    return out
