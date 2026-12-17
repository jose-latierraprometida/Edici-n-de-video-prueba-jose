"""Encuadre vertical 9:16: sigue la cara; la imagen queda quieta salvo en los zooms pedidos.

Zooms (estilo medido de los reels de Coloreando Corazones en CapCut, pocos y en momentos clave):
  golpe   sube en 0,47 s con curva suave desde la palabra elegida y se queda hasta el corte;
  empuje  sube parejo (lineal) durante todo el tramo que contiene la frase.
Se piden en zooms.txt de la carpeta del reel («golpe: sanación», «empuje: en paz»), con opciones:
  «golpe 0.8s 1.2x cine: sanación» = dura 0,8 s, llega a 1,2 y usa la curva cine.
El zoom se ancla en la cara: ese punto queda quieto, como el zoom de un lente.
Hasta 1,5 con video 4K; 1,3 con video de menor resolución, para que no se vea borroso.
`punch` (opcional, --punch 1.15) alterna un zoom fijo por tramo, sin animación.
"""
from dataclasses import dataclass, asdict

import numpy as np

SALIDA = (1080, 1920)
GOLPE = 0.467      # segundos que tarda en subir un zoom de golpe (medido en CapCut)


@dataclass
class Encuadre:
    ancho: int          # tamaño del recorte en píxeles del video original
    alto: int
    x: list             # [(t_relativo, x)] posición horizontal (esquina izquierda)
    y: list             # [(t_relativo, y)]
    zoom: float                 # zoom fijo del tramo (punch); 1 = sin zoom
    foco: tuple = (0.5, 0.4)    # cara dentro del recorte (0-1): centro del zoom animado
    duracion: float = 0.0
    fps: float = 30.0
    evento: dict | None = None  # {"tipo": "golpe"|"empuje", "t": segundo dentro del tramo, "zoom": 1.3}

    def dict(self):
        return asdict(self)


def _par(n: float) -> int:
    return int(n) // 2 * 2


def _cara_principal(muestras, a, b):
    """Muestras de la cara más grande dentro de [a, b]: lista de (t, x, y, h)."""
    out = []
    for m in muestras:
        if a - 0.25 <= m["t"] <= b + 0.25 and m["caras"]:
            c = m["caras"][0]
            out.append((m["t"], c["x"], c["y"], c["h"]))
    return out


def planificar_encuadre(tramos: list[dict], muestras: list[dict], ancho: int, alto: int, *,
                        punch: float = 1.15, altura_ojos: float = 0.40, seguir_umbral: float = 0.10,
                        fps: float = 30.0, eventos: dict | None = None) -> list[dict]:
    """eventos: {índice de tramo: {"tipo", "t", "zoom"}} con los zooms animados."""
    """Un encuadre por tramo. ancho/alto: tamaño del video original (ya rotado)."""
    if ancho / alto > 9 / 16:
        cw0, ch0 = alto * 9 / 16, alto
    else:
        cw0, ch0 = ancho, ancho * 16 / 9
    ultimo = (0.5, 0.4)
    resultado = []
    for k, t in enumerate(tramos):
        z = 1.0 if k % 2 == 0 else punch
        cw, ch = _par(cw0 / z), _par(ch0 / z)
        caras = _cara_principal(muestras, t["inicio"], t["fin"])
        if caras:
            xs = np.array([c[1] for c in caras]) * ancho
            ys = np.array([c[2] for c in caras]) * alto
            ts = np.array([c[0] for c in caras]) - t["inicio"]
            ultimo = (float(np.median(xs)) / ancho, float(np.median(ys)) / alto)
        else:
            xs = np.array([ultimo[0] * ancho]); ys = np.array([ultimo[1] * alto]); ts = np.array([0.0])

        def ajustar(cx, cy):
            return (float(np.clip(cx - cw / 2, 0, ancho - cw)), float(np.clip(cy - altura_ojos * ch, 0, alto - ch)))

        dur = t["fin"] - t["inicio"]
        if len(xs) >= 3 and (np.ptp(xs) > seguir_umbral * cw) and dur > 1.5:
            # seguir: puntos cada ~1 s, suavizados
            nodos = np.arange(0, dur + 1e-6, 1.0)
            if nodos[-1] < dur:
                nodos = np.append(nodos, dur)
            sx = np.interp(nodos, ts, xs)
            sy = np.interp(nodos, ts, ys)
            sx = np.convolve(np.pad(sx, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
            sy = np.convolve(np.pad(sy, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
            pos = [ajustar(a, b) for a, b in zip(sx, sy)]
            px = [(round(float(n), 3), round(p[0])) for n, p in zip(nodos, pos)]
            py = [(round(float(n), 3), round(p[1])) for n, p in zip(nodos, pos)]
        else:
            p = ajustar(float(np.median(xs)), float(np.median(ys)))
            px, py = [(0.0, round(p[0]))], [(0.0, round(p[1]))]
        # dónde queda la cara dentro del recorte: el zoom se centra ahí
        cx, cy = float(np.median(xs)), float(np.median(ys))
        fx = (cx - px[0][1]) / cw if len(px) == 1 else (cx - float(np.median([q[1] for q in px]))) / cw
        fy = (cy - (py[0][1] if len(py) == 1 else float(np.median([q[1] for q in py])))) / ch
        foco = (round(float(np.clip(fx, 0, 1)), 4), round(float(np.clip(fy, 0, 1)), 4))
        resultado.append(Encuadre(cw, ch, px, py, z, foco, round(dur, 3), fps, (eventos or {}).get(k)).dict())
    return resultado


def expresion(puntos: list) -> str:
    """Interpolación lineal por tramos en función de t, como expresión de ffmpeg."""
    if len(puntos) == 1:
        return str(puntos[0][1])
    expr = str(puntos[-1][1])
    for (t0, v0), (t1, v1) in reversed(list(zip(puntos, puntos[1:]))):
        tramo = f"({v0}+({v1}-{v0})*(t-{t0})/{max(t1 - t0, 1e-3)})"
        expr = f"if(lt(t\\,{t1})\\,{tramo}\\,{expr})"
    return expr


def _curva(u: str, tipo: str) -> str:
    """Curvas de 0 a 1 con u recortado: lineal, suave (smoothstep) o cine (smootherstep,
    arranca y frena más despacio, como un zoom de lente bien operado)."""
    c = f"clip({u}\\,0\\,1)"
    if tipo == "lineal":
        return c
    if tipo == "cine":
        return f"({c}*{c}*{c}*({c}*({c}*6-15)+10))"
    return f"({c}*{c}*(3-2*{c}))"


def expresion_zoom(e: dict) -> dict:
    """Esquinas del rectángulo a ampliar (en el cuadro 1080x1920), como expresiones por fotograma.

    El zoom se ancla en la cara: ese punto queda quieto en pantalla y todo lo demás se acerca
    hacia él, como el zoom de un lente. (Antes se recortaba contra el borde de arriba y el
    recorrido se torcía a mitad de camino.)
    """
    ev = e["evento"]
    fps = e.get("fps", 30.0)
    dur = max(e.get("duracion", 0.0), 1e-3)
    t = f"(in/{fps})"
    if ev["tipo"] == "empuje":
        curva = _curva(f"{t}/{dur:.3f}", ev.get("curva", "lineal"))
    else:
        curva = _curva(f"({t}-{ev['t']:.3f})/{ev.get('dur', GOLPE):.3f}", ev.get("curva", "suave"))
    z = f"(1+{ev['zoom'] - 1:.4f}*{curva})"
    fx, fy = e.get("foco", (0.5, 0.4))
    izq = f"({fx}*W*(1-1/{z}))"
    arr = f"({fy}*H*(1-1/{z}))"
    w, h = f"(W/{z})", f"(H/{z})"
    return {"x0": izq, "y0": arr, "x1": f"{izq}+{w}", "y1": arr,
            "x2": izq, "y2": f"{arr}+{h}", "x3": f"{izq}+{w}", "y3": f"{arr}+{h}"}


def filtro_encuadre(e: dict) -> str:
    base = (f"crop=w={e['ancho']}:h={e['alto']}:x='{expresion(e['x'])}':y='{expresion(e['y'])}',"
            f"scale={SALIDA[0]}:{SALIDA[1]}:flags=lanczos,setsar=1")
    if not e.get("evento"):
        return base  # imagen quieta: solo el encuadre
    esq = expresion_zoom(e)
    persp = ":".join(f"{k}='{v}'" for k, v in esq.items())
    return f"{base},perspective={persp}:interpolation=cubic:eval=frame"


def leer_zooms(ruta) -> list[dict]:
    """zooms.txt: «golpe: frase» o «empuje: frase», una por línea."""
    from pathlib import Path
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    out = []
    for n, l in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        l = l.split("#", 1)[0].strip()
        if not l:
            continue
        cabeza, _, frase = l.partition(":")
        partes = cabeza.split()
        tipo = partes[0].lower() if partes else ""
        if tipo not in ("golpe", "empuje") or not frase.strip():
            raise SystemExit(f"{ruta}:{n}: usa «golpe: frase» o «empuje: frase» "
                             "(opcional: «golpe 0.8s 1.2x cine: frase»)")
        z = {"tipo": tipo, "frase": frase.strip()}
        for x in partes[1:]:
            x = x.lower()
            if x.endswith("s"):
                z["dur"] = float(x[:-1])
            elif x.endswith("x"):
                z["zoom"] = float(x[:-1])
            elif x in ("lineal", "suave", "cine"):
                z["curva"] = x
            else:
                raise SystemExit(f"{ruta}:{n}: no entiendo «{x}» (usa 0.8s, 1.2x, lineal, suave o cine)")
        out.append(z)
    return out


def ubicar_zooms(zooms: list[dict], palabras: list[dict], tramos: list[dict], zoom: float) -> dict:
    """Busca cada frase en las palabras del reel (tiempo de salida) y devuelve {tramo: evento}."""
    import re
    clave = lambda x: re.sub(r"[^\wáéíóúüñ]", "", x.lower())
    claves = [clave(w["texto"]) for w in palabras]
    inicios, s = [], 0.0
    for t in tramos:
        inicios.append(s)
        s += t["fin"] - t["inicio"]
    eventos = {}
    for z in zooms:
        f = [clave(x) for x in z["frase"].split()]
        i = next((i for i in range(len(claves) - len(f) + 1) if claves[i:i + len(f)] == f), None)
        if i is None:
            print(f"Zoom: no encontré «{z['frase']}» en este reel; lo salto.")
            continue
        t0 = palabras[i]["inicio"]
        k = max(j for j, a in enumerate(inicios) if a <= t0 + 1e-6)
        ev = {"tipo": z["tipo"], "t": round(t0 - inicios[k], 3), "zoom": min(z.get("zoom", zoom), zoom)}
        ev.update({c: z[c] for c in ("dur", "curva") if c in z})
        eventos[k] = ev
    return eventos
