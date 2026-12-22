"""Encuadre vertical 9:16: sigue la cara, con los dos zooms de Hofman (nombres de Jose, 22-dic-2026).

  zoom fuerte  de general a cercano (hasta 1,43) en 3,6 s, curva cine: arranca y frena suave.
               Solo en las frases con más peso.
  zoom suave   zoom in y zoom out muy lentos todo el reel (1,0 a 1,05, 12 s de ida y 12 de vuelta),
               continuo a través de los cortes. El fuerte se multiplica encima.
Siempre anclados en la cara: ese punto queda quieto y el resto se acerca, como un lente.

zooms.txt en la carpeta del reel, una línea por zoom:
  fuerte: sanación
  suave no                (el suave va siempre; así se apaga en un reel)
Los nombres viejos («cuspide», «impacto») hacen un zoom fuerte, y «respira» es el suave.
También «golpe»/«empuje» con opciones («golpe 0.8s 1.2x cine: frase»).
Los golpes llegan hasta 1,5 con video 4K y 1,3 con menos resolución, para que no se vea borroso.
`punch` (opcional, --punch 1.15) alterna un zoom fijo por tramo, sin animación.
"""
from dataclasses import dataclass, asdict

import numpy as np

from .zona import CARA_MAX

SALIDA = (1080, 1920)
PELO = 0.95         # del centro de la cara al borde del pelo, en altos de cara
AIRE = 0.13         # parte del cuadro que queda por encima del pelo
GOLPE = 0.467      # segundos que tarda en subir un zoom de golpe (medido en CapCut)
TIPOS = {  # alias de zooms.txt -> evento
    n: {"tipo": "golpe", "dur": 3.6, "zoom": 1.43, "curva": "cine"} for n in ("fuerte", "cuspide", "impacto")
}
RESPIRA = {"zoom": 1.05, "periodo": 24.0}  # zoom suave (con 1,1 en 16 s Jose lo vio movido)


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
    t_salida: float = 0.0       # dónde empieza el tramo en el reel (para que «respira» siga entre cortes)
    respira: dict | None = None  # {"zoom": 1.1, "periodo": 16}

    def dict(self):
        return asdict(self)


def _par(n: float) -> int:
    return int(n) // 2 * 2


def _personas(muestras, a, b) -> list[list[tuple]]:
    """Une las caras de cada muestra en personas: una lista de (t, x, y, h, área) por cada una."""
    pistas: list[list[tuple]] = []
    for m in muestras:
        if not (a - 0.25 <= m["t"] <= b + 0.25):
            continue
        libres = list(range(len(pistas)))
        for c in m["caras"]:  # de la más grande a la más pequeña
            def lejos(k):
                q = pistas[k][-1]
                return abs(q[1] - c["x"]) + 0.5 * abs(q[2] - c["y"])
            k = min(libres, key=lejos, default=None)
            # cuánto pudo moverse desde la última vez que se vio
            paso = max(0.08, 1.2 * c["w"]) * (1 + max(m["t"] - pistas[k][-1][0] - 0.25, 0)) if k is not None else 0
            p = (m["t"], c["x"], c["y"], c["h"], c["w"] * c["h"])
            if k is not None and lejos(k) <= paso:
                pistas[k].append(p)
                libres.remove(k)
            else:
                pistas.append([p])
    # dos pistas que no se cruzan en el tiempo son la misma persona que se movió rápido o se tapó
    pistas.sort(key=lambda q: q[0][0])
    juntas: list[list[tuple]] = []
    for q in pistas:
        previa = next((j for j in juntas if j[-1][0] < q[0][0]), None)
        solapa = any(o is not q and o is not previa and o[0][0] <= q[0][0] <= o[-1][0] for o in pistas)
        if previa is not None and not solapa:
            previa.extend(q)
        else:
            juntas.append(list(q))
    return juntas


def _cara_principal(muestras, a, b, x_previa: float | None = None):
    """Muestras de UNA persona dentro de [a, b]: lista de (t, x, y, h). Con varias en cuadro, la que más se ve
    (tamaño por tiempo); si la del tramo anterior sigue ahí y pesa parecido, se queda con ella. Nunca se
    cambia de persona dentro de un tramo: el encuadre iría y vendría por el medio, donde no hay nadie."""
    ps = _personas(muestras, a, b)
    if not ps:
        return []
    peso = lambda q: sum(p[4] for p in q)
    mejor = max(ps, key=peso)
    if x_previa is not None:
        cerca = [q for q in ps if abs(float(np.median([p[1] for p in q])) - x_previa) < 0.12
                 and peso(q) >= 0.5 * peso(mejor)]
        if cerca:
            mejor = max(cerca, key=peso)
    return [p[:4] for p in mejor]


def planificar_encuadre(tramos: list[dict], muestras: list[dict], ancho: int, alto: int, *,
                        punch: float = 1.15, altura_ojos: float = 0.40, seguir_umbral: float = 0.10,
                        fps: float = 30.0, eventos: dict | None = None, respira: dict | None = None,
                        acercar: float = 1.0, abiertos=(), cara_max: float | None = CARA_MAX) -> list[dict]:
    """Un encuadre por tramo. ancho/alto: tamaño del video original (ya rotado).
    eventos: {índice de tramo: {"tipo", "t", "zoom", ...}}; respira: {"zoom", "periodo"} o None."""
    if ancho / alto > 9 / 16:
        cw0, ch0 = alto * 9 / 16, alto
    else:
        cw0, ch0 = ancho, ancho * 16 / 9
    ultimo, vista = (0.5, 0.4), False
    resultado = []
    t_salida = 0.0
    for k, t in enumerate(tramos):
        z = (1.0 if k % 2 == 0 else punch) * float(t.get("cerca", 1.0))    # `cerca`: disimula el salto de una pausa quitada
        caras = _cara_principal(muestras, t["inicio"], t["fin"], ultimo[0] if vista else None)
        ojos = altura_ojos
        if caras and acercar > 1 and k not in abiertos:       # menos cielo: el pelo queda cerca del borde de arriba
            en = [m["caras"] for m in muestras if t["inicio"] <= m["t"] <= t["fin"] and m["caras"]]
            hc = float(np.median([max(cs, key=lambda c: c["h"])["h"] for cs in en]))
            yc = float(np.median([c[2] for c in caras]))
            pelo = yc - hc * PELO                             # fila (0-1) donde empieza el pelo
            z *= float(np.clip(pelo / AIRE, 1.0, acercar))
            ojos = min(altura_ojos, AIRE + hc * PELO * alto / (ch0 / z))
        if caras and cara_max:                                # zona segura: la cinta queda sobre el pelo y los subtítulos bajo el mentón
            en = [max(m["caras"], key=lambda c: c["h"])["h"] for m in muestras if t["inicio"] <= m["t"] <= t["fin"] and m["caras"]]
            if en:
                z = max(1.0, min(z, cara_max * ch0 / (float(np.median(en)) * alto)))
            if k in abiertos:
                ojos = max(ojos, 0.47)                        # el título grande va entre la cinta y la cabeza
        cw, ch = _par(cw0 / z), _par(ch0 / z)
        if caras:
            xs = np.array([c[1] for c in caras]) * ancho
            ys = np.array([c[2] for c in caras]) * alto
            ts = np.array([c[0] for c in caras]) - t["inicio"]
            ultimo, vista = (float(np.median(xs)) / ancho, float(np.median(ys)) / alto), True
        else:
            xs = np.array([ultimo[0] * ancho]); ys = np.array([ultimo[1] * alto]); ts = np.array([0.0])

        def ajustar(cx, cy):
            return (float(np.clip(cx - cw / 2, 0, ancho - cw)), float(np.clip(cy - ojos * ch, 0, alto - ch)))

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
        resultado.append(Encuadre(cw, ch, px, py, z, foco, round(dur, 3), fps, (eventos or {}).get(k),
                                  round(t_salida, 3), respira).dict())
        t_salida += dur
    return resultado


def expresion(puntos: list) -> str:
    """Interpolación lineal por tramos en función de t, como expresión de ffmpeg."""
    if len(puntos) == 1:
        return str(puntos[0][1])
    # Como un árbol, no en cadena: ffmpeg no acepta más de ~100 «if» uno dentro de otro y un tramo de
    # dos minutos lleva 120 puntos. Así, 120 puntos son 7 niveles.
    ramas = [(t1, f"({v0}+({v1}-{v0})*(t-{t0})/{max(t1 - t0, 1e-3)})")
             for (t0, v0), (t1, v1) in zip(puntos, puntos[1:])] + [(None, str(puntos[-1][1]))]

    def arbol(a: int, b: int) -> str:
        if b - a == 1:
            return ramas[a][1]
        m = (a + b) // 2
        return f"if(lt(t\\,{ramas[m - 1][0]})\\,{arbol(a, m)}\\,{arbol(m, b)})"
    return arbol(0, len(ramas))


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
    ev = e.get("evento")
    fps = e.get("fps", 30.0)
    dur = max(e.get("duracion", 0.0), 1e-3)
    t = f"(in/{fps})"
    factores = []
    if ev:
        if ev["tipo"] == "empuje":
            curva = _curva(f"{t}/{dur:.3f}", ev.get("curva", "lineal"))
        else:
            curva = _curva(f"({t}-{ev['t']:.3f})/{ev.get('dur', GOLPE):.3f}", ev.get("curva", "suave"))
        factores.append(f"(1+{ev['zoom'] - 1:.4f}*{curva})")
    r = e.get("respira")
    if r:
        # coseno: entra y sale despacio por naturaleza; usa el tiempo del reel, así no salta en los cortes
        fase = f"2*PI*({e.get('t_salida', 0.0):.3f}+{t})/{r['periodo']:.3f}"
        factores.append(f"(1+{(r['zoom'] - 1) / 2:.4f}*(1-cos({fase})))")
    z = "*".join(factores) if factores else "1"
    z = f"({z})"
    fx, fy = e.get("foco", (0.5, 0.4))
    izq = f"({fx}*W*(1-1/{z}))"
    arr = f"({fy}*H*(1-1/{z}))"
    w, h = f"(W/{z})", f"(H/{z})"
    return {"x0": izq, "y0": arr, "x1": f"{izq}+{w}", "y1": arr,
            "x2": izq, "y2": f"{arr}+{h}", "x3": f"{izq}+{w}", "y3": f"{arr}+{h}"}


def filtro_encuadre(e: dict) -> str:
    base = (f"crop=w={e['ancho']}:h={e['alto']}:x='{expresion(e['x'])}':y='{expresion(e['y'])}',"
            f"scale={SALIDA[0]}:{SALIDA[1]}:flags=lanczos,setsar=1")
    if not e.get("evento") and not e.get("respira"):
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
        partes = (cabeza if frase or ":" in l else l).split()
        tipo = partes[0].lower() if partes else ""
        if tipo in ("suave", "respira"):
            z = {"tipo": "respira"}
            for x in partes[1:]:
                x = x.lower()
                if x == "no":
                    z["no"] = True
                elif x.endswith("s"):
                    z["periodo"] = float(x[:-1])
                elif x.endswith("x"):
                    z["zoom"] = float(x[:-1])
            out.append(z)
            continue
        if tipo in TIPOS and frase.strip():
            out.append(dict(TIPOS[tipo], frase=frase.strip(), alias=tipo))
            continue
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
        if z["tipo"] == "respira":
            continue
        f = [clave(x) for x in z["frase"].split()]
        i = next((i for i in range(len(claves) - len(f) + 1) if claves[i:i + len(f)] == f), None)
        if i is None:
            print(f"Zoom: no encontré «{z['frase']}» en este reel; lo salto.")
            continue
        t0 = palabras[i]["inicio"]
        k = max(j for j, a in enumerate(inicios) if a <= t0 + 1e-6)
        ev = {"tipo": z["tipo"], "t": round(t0 - inicios[k], 3), "zoom": min(z.get("zoom", zoom), zoom)}
        ev.update({c: z[c] for c in ("dur", "curva", "alias") if c in z})
        largo = tramos[k]["fin"] - tramos[k]["inicio"]
        if ev.get("dur", 0) > largo - ev["t"]:  # que alcance a frenar antes del corte: empieza un poco antes
            ev["t"], ev["dur"] = round(max(0.0, largo - ev["dur"]), 3), round(min(ev["dur"], largo), 3)
        eventos[k] = ev
    return eventos


def respira_de(zooms: list[dict]) -> dict | None:
    """Zoom suave: va siempre (Jose, 22-dic-2026). «suave no» en zooms.txt lo apaga en ese reel."""
    r = dict(RESPIRA)
    for z in zooms:
        if z["tipo"] == "respira":
            if z.get("no"):
                return None
            r = dict(RESPIRA)
            r.update({k: z[k] for k in ("zoom", "periodo") if k in z})
    return r
