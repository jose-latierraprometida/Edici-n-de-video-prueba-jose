"""Qué cámara se ve en cada momento, con dos o más cámaras y plano general.

Pinta la línea de tiempo del bloque en pasos de 0,1 s, quita los cortes y después acomoda los planos:
- habla una persona: su cámara; monólogo largo: planos cortos de quien escucha;
- hablan o ríen varias a la vez, comienzo, final y respiros: plano general;
- cada corte de contenido se tapa cambiando de cámara: no se ve el salto;
- si una cámara no estaba grabando, entra otra. Nunca un cuadro negro.
"""
from __future__ import annotations

import numpy as np

from .multicam import HABLA, PASO, PLANO_MIN, boca_quieta, personas_de, planos

APERTURA = 5.0            # s de general al comenzar
CIERRE = 4.0
RESPIRO_CADA = 80.0       # sin general por este tiempo: entra en el siguiente cambio de turno
RESPIRO_DUR = 4.0
JUNTAS_MIN = 1.6          # hablan o ríen las dos
PLANO_MAX = 42.0          # ningún plano pasa de aquí: respira con general o con quien escucha
TAPA = 2.6                # plano que tapa un corte
UNION = 0.1               # s: dos archivos de una cámara más cerca que esto son la misma toma partida
FUERA_MIN = 1.5           # s hablando alguien sin cámara propia para pasar al general


def cobertura(clips: list[dict], ncam: dict, n: int) -> np.ndarray:
    """cams x pasos: ¿esa cámara grababa? Con margen para no llegar al último cuadro."""
    C = np.zeros((len(ncam), n), bool)
    for f in clips:
        a, b = int(np.ceil((f["pos"] + 0.1) / PASO)), int((f["pos"] + f["duracion"] - 0.2) / PASO)
        g = _sigue(f, clips)
        if g:                 # la cámara partió la toma en dos archivos: entre uno y otro no se deja margen
            b = int(np.ceil((g["pos"] + 0.1) / PASO))
        C[ncam[f["camara"]], max(a, 0):max(b, 0)] = True
    return C


def _sigue(f: dict, clips: list[dict]) -> dict | None:
    """El archivo de la misma cámara que empieza justo donde acaba este."""
    fin = f["pos"] + f["duracion"]
    return next((g for g in clips if g is not f and g["camara"] == f["camara"] and g["pos"] > f["pos"]
                 and abs(g["pos"] - fin) <= UNION and g["pos"] + g["duracion"] > fin), None)


def quitar_huecos(tr: list[tuple[float, float]], clips: list[dict], minimo: float = 0.6) -> list[tuple[float, float]]:
    """Saca de los tramos los ratos en que NINGUNA cámara grababa (se paró y volvió a arrancar): ahí no hay imagen
    posible. Va antes de `a_cuadros`. Si no hay huecos devuelve los mismos tramos."""
    huecos, fin = [], None
    for a, b in sorted((f["pos"], f["pos"] + f["duracion"]) for f in clips):
        if fin is not None and a - fin > UNION:
            huecos.append((fin - 0.3, a + 0.2))          # los mismos márgenes de `cobertura`
        fin = b if fin is None else max(fin, b)
    if not huecos:
        return tr
    out = []
    for a, b in tr:
        trozos = [(a, b)]
        for x, y in huecos:
            trozos = [t for p, q in trozos for t in ([(p, q)] if q <= x or p >= y else
                                                     [t for t in ((p, x), (y, q)) if t[1] - t[0] >= minimo])]
        out += trozos
    return out


def con_archivo(pl: list[dict], clips: list[dict], cams: list[int], generales: list[int]) -> list[dict]:
    """A cada plano, el archivo del que sale ("clip" y "camara"). Si cruza dos archivos de la misma cámara se parte
    justo en la unión, que no se ve. cams[i] = cámara del índice i; clip None = no hay imagen de nadie."""
    def en(c, a, b):
        ok = [f for f in clips if f["camara"] == c and f["pos"] <= a + 1e-3 and f["pos"] + f["duracion"] >= b - 0.05]
        return max(ok, key=lambda f: f["duracion"]) if ok else None

    def cadena(c, a, b):
        """[(archivo, a, b)…] de una sola cámara, seguidos, o None."""
        out = []
        while True:
            f = en(c, a, a + 0.05)
            if f is None:
                return None
            g = _sigue(f, clips)
            if f["pos"] + f["duracion"] >= b - 0.05:
                return out + [(f, a, b)]
            if g is None or g["pos"] <= a + 1e-3:
                return None
            out.append((f, a, g["pos"]))
            a = g["pos"]

    out = []
    for p in pl:
        a, b = p["inicio"], p["fin"]
        propia = [cams[p["cam"]]] if p["cam"] >= 0 else []
        otras = [cams[k] for k in generales] + list(cams)
        f = next((f for c in propia if (f := en(c, a, b))), None)
        if f is None and (partes := next((x for c in propia if (x := cadena(c, a, b))), None)):
            for k, (f, x, y) in enumerate(partes):
                q = {**p, "inicio": x, "fin": y, "clip": f, "camara": f["camara"]}
                if k:                     # la segunda parte sigue a la primera: no es un corte
                    q.pop("salto", None), q.pop("tapa", None)
                    q["sigue"] = True
                out.append(q)
            continue
        f = f or next((f for c in otras if (f := en(c, a, b))), None)
        if f is None and (partes := next((x for c in otras if (x := cadena(c, a, b))), None)):
            out += [{**p, "inicio": x, "fin": y, "clip": f, "camara": f["camara"], **({"sigue": True} if k else {})}
                    for k, (f, x, y) in enumerate(partes)]
            continue
        out.append({**p, "clip": f, "camara": f["camara"] if f else None})
    return out


def juntas(movs: list[np.ndarray], voz: np.ndarray) -> list[tuple[int, int]]:
    if len(movs) < 2:
        return []
    M = np.nan_to_num(np.vstack(movs), nan=0.0)
    k = np.ones(9) / 9
    dos = (np.sort(M, axis=0)[-2] > 0.9 * HABLA) & voz
    dos = np.convolve(dos.astype(float), k, "same") > 0.55
    d = np.diff(np.concatenate([[0], dos.astype(int), [0]]))
    return [(a, b) for a, b in zip(np.where(d > 0)[0], np.where(d < 0)[0]) if (b - a) * PASO >= JUNTAS_MIN]


def pintar(quien: np.ndarray, movs: list, voz: np.ndarray, personas: list[int], generales: list[int],
           C: np.ndarray, desde: float = 0.0, hasta: float | None = None) -> np.ndarray:
    """Cámara (índice de C) por paso. personas[i] = cámara de la persona i de `quien`/`movs`."""
    n = C.shape[1]
    cam = np.full(n, -1)
    angulos = {}                               # cámara principal de una persona -> todas las que la ven
    if len(personas) > 1 and len(movs) == len(personas) and len(gr := personas_de(movs, voz)) < len(personas):
        de = {c: k for k, g in enumerate(gr) for c in g}
        quien = np.array([de.get(int(q), -1) for q in quien])
        movs = [np.fmax.reduce([np.asarray(movs[c], float) for c in g]) for g in gr]
        angulos = {personas[g[0]]: [personas[c] for c in g] for g in gr if len(g) > 1}
        personas = [personas[g[0]] for g in gr]
    if personas:
        for p in planos(quien, reacciones=len(personas) > 1, movs=movs):
            cam[int(round(p["inicio"] / PASO)): int(round(p["fin"] / PASO))] = personas[p["cam"]]
        cam[cam < 0] = personas[0]
        for c, varias in angulos.items():      # la misma persona desde varios ángulos: se turnan
            d = np.diff(np.concatenate([[0], (cam == c).astype(int), [0]]))
            for a, b in zip(np.where(d > 0)[0], np.where(d < 0)[0]):
                if (b - a) * PASO > ROTA_FUERTE:
                    cam[a:b] = rotar(voz, C, varias, a * PASO, b * PASO)[a:b]
    elif len(generales) > 1:
        cam = rotar(voz, C, generales, desde, hasta or n * PASO)
    elif generales:
        cam[:] = generales[0]
    if generales and personas:
        g = generales[0]
        i0, i1 = int(desde / PASO), int((hasta or n * PASO) / PASO)
        cam[: i0 + int(APERTURA / PASO)] = g
        cam[max(i1 - int(CIERRE / PASO), 0):] = g
        for a, b in juntas(movs, voz):
            cam[max(a - 2, 0): max(b + 4, a + int(3 / PASO))] = g
        if len(personas) == 1 and len(movs) == 1:      # habla alguien sin cámara propia: no se deja a quien calla
            q = boca_quieta(movs[0], voz) & (np.asarray(quien[:len(voz)]) < 0)
            d = np.diff(np.concatenate([[0], q.astype(int), [0]]))
            for a, b in zip(np.where(d > 0)[0], np.where(d < 0)[0]):
                if (b - a) * PASO >= FUERA_MIN:
                    cam[max(a - 2, 0): max(b, a + int(PLANO_MIN / PASO))] = g
        ult = i0
        cambios = [i for i in range(1, n) if cam[i] != cam[i - 1]]
        for i in cambios:
            if cam[i - 1] == g or cam[i] == g:
                ult = i
            elif (i - ult) * PASO > RESPIRO_CADA:
                cam[i: i + int(RESPIRO_DUR / PASO)] = g
                ult = i + int(RESPIRO_DUR / PASO)
    return _respirar(cubrir(cam, C, generales), voz, C, generales, desde, hasta or n * PASO)


ROTA_FUERTE, ROTA_OTRA = 13.0, 6.5     # s: la cámara más cercana manda, las otras dan aire


def rotar(voz: np.ndarray, C: np.ndarray, orden: list[int], desde: float, hasta: float) -> np.ndarray:
    """Todas las cámaras ven a todos (cocina, mesa): la primera de `orden` (la más cercana) es la principal y las
    demás entran por turnos. Se cambia en una pausa de quien habla; abre y cierra con un plano abierto."""
    n = C.shape[1]
    cam = np.full(n, orden[0])
    i, fin, k = int(desde / PASO), min(int(hasta / PASO), n), 0
    otras = orden[1:] or orden
    while i < fin:
        c = otras[(k // 2) % len(otras)] if k % 2 == 0 else orden[0]
        j = i + int((ROTA_OTRA if k % 2 == 0 else ROTA_FUERTE) / PASO)
        mudos = [q for q in range(max(j - 25, i + 30), min(j + 35, fin)) if not voz[q]]
        j = min(mudos, key=lambda q: abs(q - j)) if mudos else j
        if fin - j < 30:
            j = fin
        cam[i:j] = c
        i, k = j, k + 1
    return cam


def _respirar(cam: np.ndarray, voz: np.ndarray, C: np.ndarray, generales: list[int], desde: float, hasta: float) -> np.ndarray:
    """Parte los planos eternos con otro ángulo, entrando en una pausa de quien habla."""
    cam = cam.copy()
    lar, dur, fin = int(PLANO_MAX / PASO), int(3.4 / PASO), int(hasta / PASO)
    ini, usa = int(desde / PASO), 0
    for i in range(ini + 1, fin):
        if cam[i] != cam[i - 1]:
            ini = i
        elif i - ini >= lar and (cam[i:min(i + dur + int(PLANO_MIN / PASO), fin)] == cam[i]).all() and fin - i > dur + 25:
            zona = range(max(i - int(12 / PASO), ini + 60), i)
            mudos = [k for k in zona if not voz[k]]
            k = mudos[-1] if mudos else i
            otras = generales + [c for c in range(len(C)) if c not in generales]
            if len(otras) > 2:                       # alterna general y quien escucha
                otras = otras[usa % 2:] + otras[:usa % 2]
            o = next((c for c in otras if c != cam[k] and C[c, k:k + dur].all()), None)
            if o is not None:
                cam[k:k + dur] = o
                usa += 1
                ini = k + dur
    return cam


def cubrir(cam: np.ndarray, C: np.ndarray, generales: list[int]) -> np.ndarray:
    cam = cam.copy()
    orden = list(generales) + [i for i in range(len(C)) if i not in generales]
    for i in np.where(~C[cam, np.arange(len(cam))])[0]:
        cam[i] = next((c for c in orden if C[c, i]), -1)
    return cam


def armar(cam: np.ndarray, tr: list[tuple[float, float]], C: np.ndarray, generales: list[int],
          visibles: set[int] | None = None) -> list[dict]:
    """Planos [{cam, inicio, fin}] en tiempo del bloque, ya sin los tramos cortados.
    `visibles`: índices de tr cuyo comienzo es un corte que se notaría (hay que taparlo)."""
    pl: list[dict] = []
    n = C.shape[1]

    def cubre(c, a, b):
        i, j = int(a / PASO), min(int(np.ceil(b / PASO)), n)
        return j > i and C[c, i:j].all()

    for k, (a, b) in enumerate(tr):
        i, trozo = a, []
        while i < b - 1e-6:
            q = min(int(i / PASO + 1e-6), n - 1)
            j = q
            while j < n and cam[j] == cam[q]:
                j += 1
            fin = min(max(j * PASO, i + 1e-3), b) if j < n else b
            trozo.append({"cam": int(cam[q]), "inicio": i, "fin": fin, "tramo": k})
            i = fin
        # corte a la vista: que el primer plano de este tramo sea de otra cámara
        if pl and trozo and trozo[0]["cam"] == pl[-1]["cam"] and (visibles is None or k in visibles):
            p = trozo[0]
            f = min(p["inicio"] + TAPA, b)
            if p["fin"] - f < 1.2:
                f = p["fin"]
            otras = [c for c in generales + [c for c in range(len(C)) if c not in generales] if c != p["cam"]]
            o = next((c for c in otras if cubre(c, p["inicio"], f)), None)
            if o is not None:
                nuevo = [{"cam": o, "inicio": p["inicio"], "fin": f, "tramo": k, "tapa": True}]
                if f < p["fin"] - 1e-6:
                    nuevo.append({**p, "inicio": f})
                trozo = nuevo + trozo[1:]
            else:
                p["salto"] = True
        pl += trozo
    return _sin_cortos(pl, cubre)


def _sin_cortos(pl: list[dict], cubre, minimo: float = 1.5) -> list[dict]:
    """Funde los planos muy cortos con un vecino del mismo tramo, si esa cámara tiene imagen ahí."""
    cambio = True
    while cambio:
        cambio = False
        for i, p in enumerate(pl):
            if p["fin"] - p["inicio"] >= minimo or p.get("final"):
                continue
            hecho = False
            for v in (i - 1, i + 1):
                if 0 <= v < len(pl) and pl[v]["tramo"] == p["tramo"] and cubre(pl[v]["cam"], p["inicio"], p["fin"]):
                    q = pl[v]
                    q["inicio"], q["fin"] = min(q["inicio"], p["inicio"]), max(q["fin"], p["fin"])
                    pl.pop(i)
                    hecho = cambio = True
                    break
            if hecho:
                break
            p["final"] = True
        # dos seguidos iguales y continuos son un solo plano
        k = 1
        while k < len(pl):
            a, b = pl[k - 1], pl[k]
            if a["cam"] == b["cam"] and abs(a["fin"] - b["inicio"]) < 1e-6:
                a["fin"] = b["fin"]
                pl.pop(k)
                cambio = True
            else:
                k += 1
    for p in pl:
        p.pop("final", None)
    return pl


def a_cuadros(tr: list[tuple[float, float]], fps: float) -> list[tuple[float, float]]:
    """Cada tramo dura un número entero de cuadros: imagen y sonido suman exactamente lo mismo."""
    return [(a, a + max(round((b - a) * fps), 1) / fps) for a, b in tr]


def ventana(tr: list[tuple[float, float]], T: float) -> float | None:
    """Tiempo del bloque -> tiempo del montaje (None si se cortó)."""
    s = 0.0
    for a, b in tr:
        if a <= T < b:
            return s + T - a
        s += b - a
    return None
