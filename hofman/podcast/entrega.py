"""Paquete de entrega: subtítulos (.srt), capítulos para YouTube y la transcripción con nombres."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .multicam import PASO

LINEA, LARGO, DURA = 42, 84, 6.0        # letras por renglón, letras por subtítulo y segundos máximos


def _t(s: float, coma: str = ",") -> str:
    ms = int(round(max(s, 0) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{coma}{ms % 1000:03d}"


def _dos(texto: str) -> str:
    """Parte en dos renglones parejos, sin dejar una palabra sola."""
    if len(texto) <= LINEA:
        return texto
    cortes = [i for i, c in enumerate(texto) if c == " "]
    k = min(cortes, key=lambda i: abs(i - len(texto) / 2), default=None)
    return texto if k is None else texto[:k] + "\n" + texto[k + 1:]


def corregir(palabras: list[dict], pares: dict[str, str]) -> list[dict]:
    """Lo que el transcriptor oyó mal, frase por frase ({"mal": "bien"}), sin perder los tiempos."""
    limpia = lambda t: re.sub(r"[^\wáéíóúüñ]", "", t.lower())
    out = list(palabras)
    for mal, bien in pares.items():
        busca, pone = [limpia(x) for x in mal.split()], bien.split()
        i = 0
        while busca and i <= len(out) - len(busca):
            tramo = out[i:i + len(busca)]
            if [limpia(w["texto"]) for w in tramo] == busca:
                a, b = tramo[0]["inicio"], tramo[-1]["fin"]
                largo = sum(map(len, pone)) or 1
                nuevas, t = [], a
                for x in pone:
                    f = t + (b - a) * len(x) / largo
                    nuevas.append({**tramo[0], "texto": x, "inicio": round(t, 3), "fin": round(f, 3)})
                    t = f
                out[i:i + len(busca)] = nuevas
                i += len(nuevas)
            else:
                i += 1
    return out


def quien_en(quien: list[int], a: float, b: float) -> int:
    q = [x for x in quien[int(a / PASO): max(int(b / PASO), int(a / PASO) + 1)] if x >= 0]
    return max(set(q), key=q.count) if q else -1


def grupos(palabras: list[dict], quien: list[int] | None = None) -> list[dict]:
    """Palabras -> subtítulos: cortan al terminar la idea, en una pausa o cuando cambia la persona."""
    out, g, habla = [], [], None

    def cierra():
        nonlocal g
        if g:
            out.append({"inicio": g[0]["inicio"], "fin": g[-1]["fin"], "texto": " ".join(w["texto"].strip() for w in g), "quien": habla})
        g = []

    for w in palabras:
        q = quien_en(quien, w["inicio"], w["fin"]) if quien else -1
        q = habla if q < 0 and g else q
        if g:
            texto = " ".join(x["texto"].strip() for x in g)
            fin_idea = texto[-1:] in ".?!…"
            pausa = w["inicio"] - g[-1]["fin"]
            # una sola palabra atribuida a la otra persona suele ser ruido: solo cambia si hubo pausa o terminó la idea
            cambia = q != habla and (fin_idea or pausa > 0.25)
            if (cambia or pausa > 0.9 or len(texto) + 1 + len(w["texto"].strip()) > LARGO or w["fin"] - g[0]["inicio"] > DURA
                    or fin_idea and len(texto) > 24 or texto[-1:] == "," and len(texto) > 60):
                cierra()
        if not g:
            habla = q
        g.append(w)
    cierra()
    for a, b in zip(out, out[1:] + [None]):          # que alcance a leerse, sin pisar el siguiente
        tope = b["inicio"] - 0.04 if b else a["fin"] + 1
        a["fin"] = max(min(max(a["fin"] + 0.25, a["inicio"] + len(a["texto"]) / 20), tope), a["inicio"] + 0.2)
    return out


def srt(gs: list[dict]) -> str:
    return "\n".join(f"{i}\n{_t(g['inicio'])} --> {_t(g['fin'])}\n{_dos(g['texto'])}\n" for i, g in enumerate(gs, 1))


def capitulos(caps: list[dict]) -> str:
    """Formato de YouTube: empieza en 0:00, en orden y con mínimo 10 segundos cada uno."""
    out = []
    for c in sorted(caps, key=lambda c: c["t"]):
        if out and c["t"] - out[-1]["t"] < 10:
            continue
        out.append(c)
    f = lambda t: f"{int(t) // 3600}:{int(t) // 60 % 60:02d}:{int(t) % 60:02d}" if t >= 3600 else f"{int(t) // 60}:{int(t) % 60:02d}"
    return "\n".join(f"{f(c['t'])} {c['titulo']}" for c in out) + "\n"


def preparar(trabajo: Path, carpeta: Path, nombre: str) -> list[Path]:
    lee = lambda n: json.loads((trabajo / n).read_text(encoding="utf-8"))
    r, palabras = lee("resumen.json"), lee("transcripcion.json")["palabras"]
    quien = lee("hablantes.json")["quien"]
    dec = lee("decisiones.json") if (trabajo / "decisiones.json").exists() else {}
    palabras = corregir(palabras, dec.get("correcciones", {}))
    personas = {}
    for b in r["bloques"]:
        for k, c in enumerate(json.loads((trabajo / f"bloque_{b['bloque']}" / "preparado.json").read_text(encoding="utf-8"))["personas"]):
            personas.setdefault(k, dec.get("nombres", {}).get(str(c + 1), f"Persona {k + 1}"))
    gs = grupos(palabras, quien)
    carpeta.mkdir(parents=True, exist_ok=True)
    texto, antes = [], None
    for g in gs:
        n = personas.get(g["quien"], "") if g["quien"] is not None else ""
        if n and n != antes:
            texto.append(f"\n[{_t(g['inicio'])[:8]}] {n}:")
            antes = n
        texto.append(g["texto"])
    salidas = {f"{nombre}.srt": srt(gs), f"{nombre}_capitulos.txt": capitulos(r["capitulos"]),
               f"{nombre}_transcripcion.txt": "\n".join(texto).strip() + "\n"}
    for k, v in salidas.items():
        (carpeta / k).write_text(v, encoding="utf-8")
    return [carpeta / k for k in salidas]
