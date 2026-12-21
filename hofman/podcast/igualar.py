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
        import json
        from concurrent.futures import ThreadPoolExecutor

        from ..color.aplicar import OFICIALES
        from ..color.lut import leer_cube
        from ..medios import detectar_entrada, resumen
        cache = carpeta / "color.json"
        firma = sorted(f["nombre"] for f in clips)
        if cache.exists() and (d := json.loads(cache.read_text()))["firma"] == firma:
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
        # brillo de referencia: cámaras de personas en color normal
        def brillos(cs):
            return [float(np.median(np.array(series[f["nombre"]]["n"]) @ LUMA)) for f in clips
                    if f["camara"] in cs and series[f["nombre"]]]
        sanas = [c for c, k in cams.items() if k["entrada"] == "rec709" and not k["niveles"]]
        b = brillos([c for c in sanas if tipos.get(c) == "persona"]) or brillos(sanas)
        d = {"firma": firma, "camaras": {str(c): k for c, k in cams.items()}, "series": series,
             "meta": float(np.median(b)) if b else 0.30}
        cache.write_text(json.dumps(d))
        return cls(look, carpeta, d)

    def neutro_en(self, f: dict, t: float) -> np.ndarray | None:
        s = self.d["series"].get(f["nombre"])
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
        if n is not None:
            if niv:                       # el brillo de una imagen gris se lleva con la curva, no con exposición
                a = float((n @ LUMA) ** (1 / tf.GAMMA_PANTALLA))
                gam = float(np.clip(np.log(self.d["meta"] ** (1 / tf.GAMMA_PANTALLA)) / np.log(a), 0.6, 1.3))
                niv["gama"] = gam
                n = n ** gam
            te, ti = ajuste(n)
            e = float(np.clip(np.log2(self.d["meta"] / (n @ LUMA)), -0.5, 0.5))
            l = l.con(exposicion=l.exposicion + e, temperatura=l.temperatura + te, tinte=l.tinte + ti)
        v = transformar(niveles(g, niv) if niv else g, k["entrada"], l)
        ruta = self.carpeta / f"cam{f['camara'] + 1}_{len(self._hechos):03d}.cube"
        out = ([Path(k["tecnico"])] if k["tecnico"] else []) + [escribir_cube(ruta, v, 33, self.look.nombre)]
        self._hechos[clave] = out
        return out


def _aplicar_cube(v, n, tabla):
    i = np.clip(np.round(v * (n - 1)).astype(int), 0, n - 1)
    return tabla[i[:, 2] * n * n + i[:, 1] * n + i[:, 0]]
