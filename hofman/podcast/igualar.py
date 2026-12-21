"""Igualar el color de las cámaras del podcast antes del look.

Se buscan las zonas casi neutras de cada cámara (pared, sofá, ropa clara), se mide su tinte en
luz lineal y se calcula la temperatura y el tinte que llevan a todas al mismo blanco, apenas cálido.
También se acerca el brillo, con un tope pequeño para no quemar ventanas.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from ..color import transfer as tf
from ..color.look import LUMA, Look

OBJETIVO = (1.07, 0.84)   # rojo/verde y azul/verde del blanco común (apenas cálido)
MUESTRAS = 9
ANCHO, ALTO = 320, 180
EXPO_MAX = 0.25           # pasos


def _cuadro(video: Path, t: float) -> np.ndarray | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={ANCHO}:{ALTO}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if len(r.stdout) != ANCHO * ALTO * 3:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, 3) / 255.0


def neutro(v: np.ndarray) -> np.ndarray | None:
    """Color lineal (RGB) de las zonas casi neutras; None si casi no hay."""
    y = v @ LUMA
    mx, mn = v.max(axis=1), v.min(axis=1)
    m = ((mx - mn) / (mx + 1e-6) < 0.3) & (y > 0.35) & (y < 0.88) & (mx < 0.95)
    if m.mean() < 0.05:
        return None
    return np.median(tf.rec709_a_lineal(v[m]), axis=0)


def ajuste(n: np.ndarray, objetivo=OBJETIVO) -> tuple[float, float]:
    """Temperatura y tinte de Look que llevan el neutro `n` al objetivo."""
    rg, bg = objetivo[0] / (n[0] / n[1]), objetivo[1] / (n[2] / n[1])
    x = (rg + bg - 2) / (1 + rg + bg)            # 0,06 * tinte
    return (rg - bg) * (1 - x) / 0.2, x / 0.06


def igualar(videos: list[Path], look: Look) -> list[Look]:
    """El mismo look para todas, cada una con su corrección previa."""
    from .multicam import _duracion
    neutros = []
    for v in videos:
        d = _duracion(Path(v))
        ns = [neutro(c) for t in np.linspace(0.08, 0.92, MUESTRAS) * d
              if (c := _cuadro(Path(v), t)) is not None]
        ns = [x for x in ns if x is not None]
        neutros.append(np.median(ns, axis=0) if ns else None)
    brillos = [np.log2(n @ LUMA) for n in neutros if n is not None]
    out = []
    for i, n in enumerate(neutros):
        if n is None:
            print(f"  ⚠ {Path(videos[i]).name}: sin zonas neutras, no se iguala")
            out.append(look)
            continue
        t, m = ajuste(n)
        e = float(np.clip(np.mean(brillos) - np.log2(n @ LUMA), -EXPO_MAX, EXPO_MAX))
        out.append(look.con(nombre=f"{look.nombre}-cam{i}", exposicion=look.exposicion + e,
                            temperatura=look.temperatura + t, tinte=look.tinte + m))
    return out


# --- Episodio con varias cámaras distintas ---------------------------------------------------------

def _muestras(video: Path, dur: float) -> np.ndarray:
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        return np.concatenate([c for c in ex.map(lambda t: _cuadro(video, t), np.linspace(0.08, 0.92, MUESTRAS) * dur)
                               if c is not None])


def niveles(v, n: dict):
    """Imagen gris (Log sin LUT oficial): lleva negros, blancos, brillo y color a su lugar."""
    x = np.clip((v - n["negro"]) / (n["blanco"] - n["negro"]), 0, 1) ** n["gama"]
    y = (x @ LUMA)[..., None]
    return np.clip(y + n["sat"] * (x - y), 0, 1)


def es_gris(v: np.ndarray) -> bool:
    """¿Se ve lavada, como un Log sin convertir? Negros altos y poco color."""
    y = v @ LUMA
    sat = np.mean(v.max(axis=1) - v.min(axis=1))
    return bool(np.percentile(y, 1) > 0.075 and sat < 0.10)


VERSION = 3               # cambia cuando cambia lo que se mide: obliga a medir otra vez
CADA = 20.0               # s entre medidas de color a lo largo de cada video


class Colorista:
    """Color que sigue a la cámara: el iPhone cambia solo su balance de blancos y su brillo durante la toma.

    Se mide el blanco de cada video cada CADA segundos y cada plano recibe la corrección de SU momento,
    así la pared es la misma del primer minuto al último y entre todas las cámaras."""

    def __init__(self, look: Look, carpeta: Path, datos: dict):
        self.look, self.carpeta, self.d, self._hechos = look, carpeta / "luts", datos, {}
        self.carpeta.mkdir(parents=True, exist_ok=True)

    @classmethod
    def medir(cls, clips: list[dict], look: Look, carpeta: Path, tipos: dict, avisar=print) -> "Colorista":
        c = cls._medir(clips, look, carpeta, tipos, avisar)
        c._personas(clips, tipos)
        return c

    def _personas(self, clips: list[dict], tipos: dict):
        """A qué color va cada rostro: el SUYO. Cada persona conserva su piel; solo se iguala consigo misma entre cámaras.
        Su claridad natural se lee contra la pared, que es la misma para todos (así no depende de la exposición)."""
        from ..color import piel
        from ..color.look import _balance
        suyo = {}
        for f in clips:
            k, p, s = self.d["camaras"].get(str(f["camara"])), self.d.get("pieles", {}).get(f["nombre"]), self.d["series"].get(f["nombre"])
            if not k or not p or not s or k["niveles"]:        # a una imagen gris no se le puede leer el color de nadie
                continue
            n = np.median(np.array(s["n"]), axis=0)
            te, ti = ajuste(n)
            pared = float(np.clip((n @ LUMA) * self.d.get("paredes", {}).get(f["nombre"], 1.0), 0.05, 1))
            lin = tf.rec709_a_lineal(np.array(p)[None]) * (0.407 / pared)          # 0,407 = la pared en su sitio (Lab 70)
            lab = piel.a_lab(np.clip(tf.lineal_a_rec709(np.clip(_balance(lin, Look(temperatura=te, tinte=ti)), 0, 1)), 0, 1))[0]
            suyo[f["nombre"]] = lab, f["camara"], (f.get("tipo") or tipos.get(f["camara"])) == "persona"
        todos = [x for x, _, solo in suyo.values() if solo] or [x for x, _, _ in suyo.values()]
        comun = np.mean(todos, axis=0) if todos else None
        self.rostros = {}
        for f in clips:
            propios = [x for x, c, solo in suyo.values() if solo and c == f["camara"]]
            es_de_uno = (f.get("tipo") or tipos.get(f["camara"])) == "persona"
            self.rostros[f["nombre"]] = piel.objetivo(np.median(propios, axis=0) if es_de_uno and propios else comun)

    @classmethod
    def _medir(cls, clips: list[dict], look: Look, carpeta: Path, tipos: dict, avisar=print) -> "Colorista":
        import json
        from concurrent.futures import ThreadPoolExecutor

        from ..color.aplicar import OFICIALES
        from ..color.lut import leer_cube
        from ..medios import detectar_entrada, resumen
        cache = carpeta / "color.json"
        firma = sorted(f["nombre"] for f in clips)
        if cache.exists() and (d := json.loads(cache.read_text())).get("version") == VERSION and set(firma) <= set(d["firma"]):
            return cls(look, carpeta, d)
        cams, series = {}, {}
        for c in sorted({f["camara"] for f in clips}):
            f = max((f for f in clips if f["camara"] == c), key=lambda f: f["duracion"])
            v = _muestras(Path(f["archivo"]), f["duracion"])
            ent = detectar_entrada(resumen(Path(f["archivo"])))[0]
            k = {"entrada": ent, "niveles": None, "tecnico": None}
            if ent != "rec709":
                avisar(f"  ⚠ cámara {c + 1} en {ent}: lleva el look, pero no se iguala con las otras")
            elif es_gris(v):
                of = next(iter(sorted(OFICIALES.glob("*[Dd]-*[Ll]og*[Mm]*.cube"))), None) if f["modelo"] == "DJI" else None
                if of:
                    k["tecnico"] = str(of)
                else:
                    y = v @ LUMA
                    k["niveles"] = {"negro": float(np.percentile(y, 0.5)) * 0.85, "blanco": min(float(np.percentile(y, 99.7)), 1.0),
                                    "gama": 1.0, "sat": 1.3}
                    avisar(f"  cámara {c + 1}: imagen gris (parece Log); se recupera midiendo la imagen. "
                           "Con el LUT oficial de DJI en luts/oficiales/ quedaría exacta.")
            cams[c] = k

        def serie(f):
            k = cams[f["camara"]]
            if k["entrada"] != "rec709":
                return f["nombre"], None
            ts = np.linspace(1, max(f["duracion"] - 1, 1.5), max(int(f["duracion"] / CADA), 3))
            tab = leer_cube(Path(k["tecnico"])) if k["tecnico"] else None
            ns = []
            for t in ts:
                q = _cuadro(Path(f["archivo"]), float(t))
                if q is not None and tab:
                    q = _aplicar_cube(q, *tab)
                if q is not None and k["niveles"]:
                    q = niveles(q, k["niveles"])
                ns.append(None if q is None else neutro(q))
            ok = [(t, n) for t, n in zip(ts, ns) if n is not None]
            if len(ok) < 2:
                return f["nombre"], None
            N = np.array([n for _, n in ok])
            m = 2                         # mediana de 5 medidas: un gesto o una manga no cambian el color
            N = np.array([np.median(N[max(i - m, 0): i + m + 1], axis=0) for i in range(len(N))])
            return f["nombre"], {"t": [round(float(t), 1) for t, _ in ok], "n": np.round(N, 5).tolist()}

        with ThreadPoolExecutor(6) as ex:
            series = dict(ex.map(serie, clips))
        pieles = {}
        for f in clips:                   # el rostro de cada video, tal como lo grabó su cámara
            if cams[f["camara"]]["entrada"] == "rec709" and (p := cls._piel(f, cams[f["camara"]]["tecnico"])) is not None:
                pieles[f["nombre"]] = p
        with ThreadPoolExecutor(3) as ex:
            paredes = dict(zip([f["nombre"] for f in clips], ex.map(lambda f: cls._pared(f, cams[f["camara"]]), clips)))
        # brillo de referencia: cámaras de personas en color normal
        def brillos(cs):
            return [float(np.median(np.array(series[f["nombre"]]["n"]) @ LUMA)) for f in clips
                    if f["camara"] in cs and series[f["nombre"]]]
        sanas = [c for c, k in cams.items() if k["entrada"] == "rec709" and not k["niveles"]]
        b = brillos([c for c in sanas if tipos.get(c) == "persona"]) or brillos(sanas)
        d = {"firma": firma, "camaras": {str(c): k for c, k in cams.items()}, "series": series, "pieles": pieles, "paredes": paredes, "version": VERSION,
             "meta": float(np.median(b)) if b else 0.30}
        cache.write_text(json.dumps(d))
        return cls(look, carpeta, d)

    @staticmethod
    def _piel(f: dict, tecnico: str | None) -> list | None:
        from ..color import piel
        from ..color.lut import leer_cube
        from . import vista
        porc = []
        for im, cs in vista.caras_en(f["archivo"], np.linspace(0.08, 0.92, 8) * f["duracion"], con_imagen=True):
            im = im / 255.0
            for c in cs:
                if (m := piel.muestra(im, c)) is not None:
                    porc.append(m)
        if len(porc) < 4:
            return None
        m = np.median(porc, axis=0)
        return (_aplicar_cube(m[None], *leer_cube(Path(tecnico)))[0] if tecnico else m).tolist()

    @staticmethod
    def _pared(f: dict, k: dict) -> float:
        """Cuánto más clara es la pared que el gris típico del video (que puede ser el sofá en sombra)."""
        from ..color.lut import leer_cube
        rs = []
        for t in np.linspace(0.1, 0.9, 5) * f["duracion"]:
            q = _cuadro(Path(f["archivo"]), float(t))
            if q is None or k["entrada"] != "rec709":
                continue
            if k["tecnico"]:
                q = _aplicar_cube(q, *leer_cube(Path(k["tecnico"])))
            if k["niveles"]:
                q = niveles(q, k["niveles"])
            y, mx = q @ LUMA, q.max(axis=1)
            m = ((mx - q.min(axis=1)) / (mx + 1e-6) < 0.3) & (y > 0.35) & (y < 0.88) & (mx < 0.95)
            if m.mean() > 0.05:
                rs.append((np.percentile(y[m], 78) / np.median(y[m])) ** tf.GAMMA_PANTALLA)
        return float(np.clip(np.median(rs), 1, 2.2)) if rs else 1.0

    def _con_rostro(self, f: dict, n, niv, g) -> np.ndarray:
        """Cámara -> blanco común -> rostro común -> look."""
        from ..color import piel
        from ..color.look import _balance, aplicar_look
        s = self.d["series"][f["nombre"]]
        p = np.array(self.d["pieles"][f["nombre"]])
        # si la cámara cambió su exposición o su blanco en este momento, el rostro cambió igual
        p = np.clip(p ** tf.GAMMA_PANTALLA * np.clip(n / np.median(np.array(s["n"]), axis=0), .5, 2), 0, 1) ** (1 / tf.GAMMA_PANTALLA)
        te, ti = ajuste(n)
        blanco = Look(temperatura=te, tinte=ti)

        def base(v, sat=None):
            if niv:
                v = niveles(v, niv | ({"sat": sat} if sat else {}))
            return np.clip(tf.lineal_a_rec709(_balance(tf.rec709_a_lineal(v), blanco)), 0, 1)

        sat = None
        if niv:                           # cuánto color le falta a la imagen gris: el que le falta a la piel
            ops = np.linspace(1.0, 3.0, 41)
            c = [np.hypot(*piel.a_lab(piel.brillo(base(p, o), base(p, o)))[1:]) for o in ops]
            sat = float(ops[int(np.argmin(np.abs(np.array(c) - piel.CROMA)))])
        v, q = base(g, sat), base(p, sat)
        w = np.clip(np.asarray(n) * self.d.get("paredes", {}).get(f["nombre"], 1.0), 0, 1) ** (1 / tf.GAMMA_PANTALLA)      # la pared, ya medida con los niveles puestos
        w = np.clip(tf.lineal_a_rec709(_balance(tf.rec709_a_lineal(w), blanco)), 0, 1)
        L, croma, hacia = getattr(self, "rostros", {}).get(f["nombre"]) or piel.objetivo(None)
        v, q = piel.brillo(v, q, w, L), piel.brillo(q, q, w, L)
        v = np.clip(piel.limpiar_grises(piel.apagar_verdes(piel.tono(v, q, croma, hacia))), 0, 1)
        l = self.look
        v = np.clip(tf.lineal_a_rec709(_balance(tf.rec709_a_lineal(v), l)), 0, 1)
        return aplicar_look(v, l)

    def esperado(self, clips: list[dict]) -> dict:
        """{cámara: Lab del rostro que debe salir} para el control final."""
        out = {}
        for f in clips:
            L, c, h = self.rostros[f["nombre"]]
            out.setdefault(f["camara"], []).append([L, c * np.cos(np.radians(h)), c * np.sin(np.radians(h))])
        return {c: np.mean(v, axis=0) for c, v in out.items()}

    def neutro_en(self, f: dict, t: float) -> np.ndarray | None:
        s = self.d["series"].get(f["nombre"])
        if not s:                         # toma de apoyo: se mide ella misma, una vez
            if f["camara"] < 0 or self.d["camaras"][str(f["camara"])]["entrada"] != "rec709":
                return None
            ns = [x for q in (_cuadro(Path(f["archivo"]), k * f["duracion"]) for k in (.2, .5, .8)) if q is not None and (x := neutro(q)) is not None]
            s = self.d["series"][f["nombre"]] = {"t": [0.0], "n": [np.median(ns, axis=0).tolist()]} if len(ns) > 1 else None
        if not s:
            return None
        return np.array([np.interp(t, s["t"], np.array(s["n"])[:, i]) for i in range(3)])

    def lut(self, f: dict, t: float) -> list[Path]:
        from ..color.look import transformar
        from ..color.lut import escribir_cube, rejilla
        if f["camara"] < 0:               # intro y cierre ya vienen terminados
            return []
        k, n, l = self.d["camaras"][str(f["camara"])], self.neutro_en(f, t), self.look
        g = rejilla(33)
        niv = dict(k["niveles"]) if k["niveles"] else None
        clave = (f["camara"], None if n is None else tuple(np.round(n, 2)))
        if clave in self._hechos:
            return self._hechos[clave]
        if n is not None and f["nombre"] in self.d.get("pieles", {}):
            clave += (f["nombre"],)
            if clave in self._hechos:
                return self._hechos[clave]
            v = self._con_rostro(f, n, niv, g)
        elif n is not None:
            if niv:                       # el brillo de una imagen gris se lleva con la curva, no con exposición
                a = float((n @ LUMA) ** (1 / tf.GAMMA_PANTALLA))
                gam = float(np.clip(np.log(self.d["meta"] ** (1 / tf.GAMMA_PANTALLA)) / np.log(a), 0.6, 1.3))
                niv["gama"] = gam
                n = n ** gam
            te, ti = ajuste(n)
            e = float(np.clip(np.log2(self.d["meta"] / (n @ LUMA)), -0.5, 0.5))
            l = l.con(exposicion=l.exposicion + e, temperatura=l.temperatura + te, tinte=l.tinte + ti)
            v = transformar(niveles(g, niv) if niv else g, k["entrada"], l)
        else:
            v = transformar(niveles(g, niv) if niv else g, k["entrada"], l)
        ruta = self.carpeta / f"cam{f['camara'] + 1}_{len(self._hechos):03d}.cube"
        out = ([Path(k["tecnico"])] if k["tecnico"] else []) + [escribir_cube(ruta, v, 33, self.look.nombre)]
        self._hechos[clave] = out
        return out


def _aplicar_cube(v, n, tabla):
    i = np.clip(np.round(v * (n - 1)).astype(int), 0, n - 1)
    return tabla[i[:, 2] * n * n + i[:, 1] * n + i[:, 0]]
