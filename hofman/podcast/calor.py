"""Mapa de calor del podcast: dónde están los mejores momentos para sacar reels.

Cada segundo recibe una "temperatura" con señales medibles:
- energía: la voz sube por encima de su nivel típico (emoción, énfasis);
- expresión: la voz varía mucho (no es plana);
- ritmo: palabras por segundo por encima de lo normal;
- palabras gancho: confesiones, historias, verdades, preguntas;
- intercambio: las dos personas se responden (conversación viva).

Luego se arman candidatos de reel que empiezan y terminan en frase completa (20 a 60 s) y se
ordenan por temperatura. La puntuación es una guía, no un veredicto: los candidatos se leen
antes de editarlos.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np

from ..reels.energia import MapaEnergia

DUR_MIN, DUR_MAX = 20.0, 60.0

# Palabras y giros que suelen anunciar un buen momento (minúsculas, sin tildes).
GANCHOS = [
    r"\bnunca\b", r"\bsiempre\b", r"\bsecreto", r"\bverdad\b", r"\bmiedo", r"\bamor\b", r"\bdolor",
    r"\bsan(ar|acion|e)\b", r"\bherida", r"\baprendi\b", r"\bdescubri\b", r"\bentendi\b",
    r"\bme di cuenta\b", r"\bcambio mi vida\b", r"\bcambio\b", r"\bnadie\b", r"\bla clave\b",
    r"\bel problema\b", r"\blo mas\b", r"\bme dolio\b", r"\blllore\b", r"\bllor", r"\bmama\b",
    r"\bpapa\b", r"\bhijo", r"\bperdon", r"\bgracias\b", r"\bdios\b", r"\balma\b", r"\bcorazon",
    r"\bsueno\b", r"\bfelicidad\b", r"\bfeliz\b", r"\bsoledad\b", r"\bsola\b", r"\bsolo\b",
    r"\bcuerpo\b", r"\bmedicina\b", r"\bproceso\b", r"\bpor que\b", r"\bque pasa\b",
    r"\bimaginate\b", r"\bte cuento\b", r"\bresulta que\b", r"\bfue cuando\b", r"\bese dia\b",
]


# Muletillas y charla de producción: bajan la temperatura (no sirven para un reel).
MULETILLAS = [
    r"\bo sea\b", r"\bno se\b", r"\bcomo\b", r"\bsi me entiendes\b", r"\bsi me entendeis\b",
    r"\bbueno\b", r"\bdigamos\b", r"\bmarica\b", r"\bentonces\b", r"\bpor ejemplo\b",
    r"\bcortar\b", r"\bepisodio\b", r"\bpodcast\b", r"\bgrabar\b", r"\bcamara\b",
    r"\bcerremos\b", r"\btransicion\b", r"\b[0-9], [0-9]\b",
]


def _plano(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _z(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    return (x - np.nanmean(x)) / (np.nanstd(x) + 1e-9)


def _suave(x: np.ndarray, seg: int) -> np.ndarray:
    k = np.ones(seg) / seg
    return np.convolve(np.nan_to_num(x), k, mode="same")


def senales(audio: Path, transcripcion: dict, quien: list[int] | None = None,
            paso_quien: float = 0.1) -> dict:
    """Señales por segundo."""
    m = MapaEnergia.desde_audio(audio)
    n = int(len(m.db) * 0.01)
    db = m.db[: n * 100].reshape(n, 100)
    umbral = m.ruido + 0.35 * (m.voz - m.ruido)
    voz = (db > umbral).mean(axis=1)
    energia = np.where(voz > 0.2, np.nanpercentile(np.where(db > umbral, db, np.nan), 75, axis=1), np.nan)
    expresion = np.where(voz > 0.2, np.nanstd(np.where(db > umbral, db, np.nan), axis=1), np.nan)

    ritmo = np.zeros(n)
    gancho = np.zeros(n)
    for p in transcripcion["palabras"]:
        i = int(p["inicio"])
        if 0 <= i < n:
            ritmo[i] += 1
    claridad = np.zeros(n)
    for f in transcripcion["frases"]:
        t = _plano(f["texto"])
        hits = sum(1 for g in GANCHOS if re.search(g, t)) + (0.5 if "?" in f["texto"] else 0)
        palabras = max(len(t.split()), 1)
        relleno = sum(len(re.findall(g, t)) for g in MULETILLAS)
        a, b = int(f["inicio"]), max(int(f["fin"]), int(f["inicio"]) + 1)
        gancho[a:min(b, n)] += hits / max(b - a, 1) * 3
        # frases largas y con poco relleno = idea clara; frases de 1-3 palabras = titubeo
        claridad[a:min(b, n)] = min(palabras, 25) / 25 - relleno / palabras * 2

    intercambio = np.zeros(n)
    if quien is not None:
        q = np.array(quien)
        k = int(round(1 / paso_quien))
        qs = q[: (len(q) // k) * k].reshape(-1, k)
        dom = np.array([np.bincount(r[r >= 0]).argmax() if (r >= 0).any() else -1 for r in qs])
        cambios = np.zeros(len(dom))
        ult = -1
        for i, d in enumerate(dom):
            if d >= 0:
                if ult >= 0 and d != ult:
                    cambios[i] = 1
                ult = d
        intercambio[: min(n, len(cambios))] = cambios[:n]

    calor = (1.0 * _z(_suave(np.nan_to_num(energia, nan=np.nanmin(energia)), 5))
             + 0.7 * _z(_suave(np.nan_to_num(expresion, nan=0), 5))
             + 0.5 * _z(_suave(ritmo, 5))
             + 1.0 * _z(_suave(gancho, 8))
             + 0.4 * _z(_suave(intercambio, 15))
             + 1.2 * _z(_suave(claridad, 10)))
    calor = np.where(_suave(voz, 3) > 0.15, calor, calor - 1.5)
    return {"n": n, "voz": voz, "energia": energia, "expresion": expresion, "ritmo": ritmo,
            "gancho": gancho, "claridad": claridad, "intercambio": intercambio, "calor": calor}


def _cierres(fr: list[dict], pausa: float = 0.6) -> list[bool]:
    """¿Termina una idea en la frase i? Punto final o una pausa clara antes de la siguiente
    (Whisper no siempre pone puntos)."""
    out = []
    for i, f in enumerate(fr):
        sig = fr[i + 1]["inicio"] if i + 1 < len(fr) else None
        out.append(f["texto"].rstrip().endswith((".", "?", "!", "…")) or sig is None
                   or sig - f["fin"] >= pausa)
    return out


def candidatos(transcripcion: dict, calor: np.ndarray, cuantos: int = 8) -> list[dict]:
    """Tramos de frases completas de 20 a 60 s, los más calientes sin pisarse."""
    fr = transcripcion["frases"]
    cierra = _cierres(fr)
    cand = []
    for i in range(len(fr)):
        # empezar donde empieza una idea: tras una frase cerrada (o al inicio)
        if i > 0 and not cierra[i - 1]:
            continue
        for j in range(i, len(fr)):
            d = fr[j]["fin"] - fr[i]["inicio"]
            if d > DUR_MAX:
                break
            if d < DUR_MIN or not cierra[j]:
                continue
            a, b = int(fr[i]["inicio"]), int(np.ceil(fr[j]["fin"]))
            tramo = calor[a:b]
            # promedio + los picos + que arranque fuerte (los 3 primeros segundos)
            p = float(np.mean(tramo) + 0.5 * np.percentile(tramo, 90) + 0.5 * np.mean(calor[a:a + 3]))
            cand.append({"inicio": round(fr[i]["inicio"], 2), "fin": round(fr[j]["fin"], 2),
                         "duracion": round(d, 1), "puntaje": round(p, 2),
                         "texto": " ".join(f["texto"] for f in fr[i:j + 1])})
    cand.sort(key=lambda c: -c["puntaje"])
    elegidos = []
    for c in cand:
        if all(c["fin"] <= e["inicio"] or c["inicio"] >= e["fin"] for e in elegidos):
            elegidos.append(c)
        if len(elegidos) >= cuantos:
            break
    return elegidos


def _hms(t: float) -> str:
    t = int(round(t))
    return f"{t // 60}:{t % 60:02d}"


def dibujar(s: dict, elegidos: list[dict], salida: Path, quien: list[int] | None = None,
            nombres: list[str] | None = None, titulo: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    n = s["n"]
    calor = _suave(s["calor"], 5)
    mapa = LinearSegmentedColormap.from_list("calor", ["#1b1b1b", "#3b2a4a", "#a33b3b", "#f08a24", "#ffe08a"])
    alto_q = 1 if quien is not None else 0
    fig, ejes = plt.subplots(2 + alto_q, 1, figsize=(16, 4.2 + 0.8 * alto_q),
                             gridspec_kw={"height_ratios": [1.2] + ([0.35] if quien is not None else []) + [2.2]},
                             facecolor="#111")
    ax0 = ejes[0]
    ax0.imshow(calor[None, :], aspect="auto", cmap=mapa, extent=[0, n, 0, 1])
    ax0.set_yticks([])
    ax0.set_title(titulo or "Mapa de calor", color="#eee", loc="left", fontsize=13)
    for k, e in enumerate(elegidos, 1):
        ax0.add_patch(plt.Rectangle((e["inicio"], 0.02), e["fin"] - e["inicio"], 0.96, fill=False,
                                    ec="#fff", lw=1.6))
        ax0.text(e["inicio"] + 1, 0.82, str(k), color="#fff", fontsize=11, weight="bold")
    if quien is not None:
        axq = ejes[1]
        q = np.array(quien)
        cols = np.array([[0.18, 0.18, 0.18], [0.36, 0.62, 0.85], [0.93, 0.55, 0.62], [0.6, 0.8, 0.5]])
        img = cols[np.clip(q + 1, 0, 3)][None, :, :]
        axq.imshow(img, aspect="auto", extent=[0, len(q) * 0.1, 0, 1])
        axq.set_yticks([])
        if nombres:
            et = "   ".join(f"{'■'} {nm}" for nm in nombres)
            axq.set_title(f"Quién habla — azul: {nombres[0]} · rosa: {nombres[1] if len(nombres) > 1 else ''}",
                          color="#bbb", loc="left", fontsize=9)
    ax = ejes[-1]
    t = np.arange(n)
    ax.fill_between(t, calor, calor.min(), color="#f08a24", alpha=0.35)
    ax.plot(t, calor, color="#f08a24", lw=1)
    for k, e in enumerate(elegidos, 1):
        ax.axvspan(e["inicio"], e["fin"], color="#fff", alpha=0.08)
    ax.set_xlim(0, n)
    marcas = np.arange(0, n, 60)
    for a in ejes:
        a.set_xlim(0, n)
        a.set_facecolor("#111")
        a.tick_params(colors="#999")
        for sp in a.spines.values():
            sp.set_visible(False)
        a.set_xticks(marcas)
        a.set_xticklabels([_hms(m) for m in marcas], fontsize=8)
    ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(salida, dpi=110, facecolor="#111")
    plt.close(fig)
    return salida


def mapa(audio: Path, carpeta: Path, cuantos: int = 8, nombres: list[str] | None = None,
         titulo: str = "") -> dict:
    tr = json.loads((carpeta / "transcripcion.json").read_text(encoding="utf-8"))
    hj = carpeta / "hablantes.json"
    quien = json.loads(hj.read_text())["quien"] if hj.exists() else None
    s = senales(audio, tr, quien)
    el = candidatos(tr, s["calor"], cuantos)
    dibujar(s, el, carpeta / "mapa_calor.png", quien, nombres, titulo)
    res = {"momentos": el, "calor_por_segundo": [round(float(x), 2) for x in s["calor"]]}
    (carpeta / "momentos.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res
