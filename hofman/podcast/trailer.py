"""Piezas animadas del podcast con las tomas reales: tráiler, entrada con el logo y paso entre escenas.

Se escriben como un guion corto (JSON) y todo cae al golpe de la música: el tiempo se cuenta en
pulsos de cuadros enteros. Hofman saca cada toma ya con el color del episodio, arma la voz, compone
el sonido a la medida y Remotion dibuja.

guion = {"pulso": 15, "escenas": [
  {"negro": 2, "texto": "A Solaz presenta"},                       # pulsos en negro (texto pequeño, opcional)
  {"voz": [bloque, inicio, fin], "camara": 3, "cerca": 1.5, "golpe": true, "palabra": "GOBIERNO",
   "tapas": [{"desde": s, "camara": 2, "cerca": 1.6}]},            # la voz sigue y cambia la imagen
  {"carta": "Hay cosas|que en la familia|no se dicen", "pulsos": 4},
  {"rafaga": [{"bloque": 3, "camara": 1, "t": 500, "cerca": 1.3} | {"archivo": "x.MOV", "t": 2}], "pulsos": 1},
  {"calma": 2},                                                     # silencio total antes del remate
  {"fuego": true}, {"fin": true}]}                                  # marca dónde arranca / cierra la música grande
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

from ..reels.subtitulos import REMOTION, _navegador, _preparar_remotion
from ..sonido import cine as sc
from ..sonido.sintesis import SR
from . import episodio as ep
from . import vista
from . import voz as sonido
from .carpeta import t_video

FPS = ep.FPS
PUBLICO = REMOTION / "public" / "piezas"


# ---------------------------------------------------------------- tomas

class Tomas:
    """Saca pedazos del episodio (o de tomas sueltas) ya con color, y los deja donde Remotion los lee."""

    def __init__(self, trabajo: Path, look, avisar=print):
        self.trabajo, self.avisar, self.planos, self.nombres = trabajo, avisar, [], []
        self.r = {}
        for d in sorted(trabajo.glob("bloque_*")):
            self.r[int(d.name.split("_")[1])] = ep._leer(d / "preparado.json")
        self.vis = {}
        for i in self.r:
            self.vis.update(ep._leer(trabajo / f"bloque_{i}" / "vista.json"))
        self.franja = 0.0                    # parte del cuadro que tapan las franjas negras, arriba y abajo
        self.dir = trabajo / "piezas"
        self.dir.mkdir(exist_ok=True)
        if (trabajo / "color.json").exists() and not (self.dir / "color.json").exists():
            shutil.copy(trabajo / "color.json", self.dir / "color.json")
        from .igualar import Colorista
        clips = [f for r in self.r.values() for f in r["clips"]]
        tipos = {int(k): v for r in self.r.values() for k, v in r["tipos"].items()}
        self.color = Colorista.medir(clips, look, self.dir, tipos, avisar)      # sus LUT van aparte de los del episodio

    def marco(self, f: dict, cerca: float, cara: int | None = None, centro=None) -> list[int]:
        """Recorte 16:9 acercado `cerca` veces, con los ojos en el tercio de arriba."""
        W, H = f["ancho"], f["alto"]
        w0, h0, x0, y0 = self.vis.get(f["nombre"], {}).get("recorte") or [W, W * 9 // 16, 0, (H - W * 9 // 16) // 2]
        w, h = w0 / cerca, h0 / cerca
        cs = self.vis.get(f["nombre"], {}).get("caras", [])
        if centro:
            cx, cy = centro[0] * W, centro[1] * H
        elif cs:
            c = cs[cara] if cara is not None else None
            cx = (c[0] if c else np.mean([z[0] for z in cs])) * W
            cy = (c[1] if c else np.mean([z[1] for z in cs])) * H + h * .06
        else:
            cx, cy = x0 + w0 / 2, y0 + h0 / 2
        x = float(np.clip(cx - w / 2, 0, W - w))
        y = float(np.clip(cy - h / 2, 0, H - h))
        return [int(v) // 2 * 2 for v in (w, h, x, y)]

    def _con_cabezas(self, f: dict, z: dict, t: float, dur: float) -> list[int] | None:
        """Recorte con las cabezas enteras y centradas en ese instante, contando franjas y zoom. None = no hay nadie."""
        if z.get("centro"):
            return None
        W, H = f["ancho"], f["alto"]
        ts = np.linspace(t + .02, t + dur - .06, int(np.clip(dur / .5, 2, 7)))
        por = vista.cabezas(f["archivo"], [t_video(f, x) for x in ts], W, H)
        todas = [c for cs in por for c in cs]
        if len([cs for cs in por if cs]) < max(len(por) / 2, 1):
            return None
        zm = max(*z.get("zoom", [1.0, 1.09]), 1.07)
        ve = (.5 - .5 / zm + .008, .42 - (.42 - self.franja) / zm + .012, .5 + .5 / zm - .008, .42 + (.58 - self.franja) / zm - .012)
        w = (self.vis.get(f["nombre"], {}).get("recorte") or [W])[0] / z.get("cerca", 1.0)
        fijas = self.vis.get(f["nombre"], {}).get("caras", [])
        if z.get("cara") is not None and fijas:
            quien = fijas[z["cara"]][0] * W
            suyas = [min(cs, key=lambda c: abs((c[0] + c[2]) / 2 - quien)) for cs in por if cs]
            r = vista.encuadrar(vista.juntar(suyas), W, H, w, ve=ve)
            otros = [c for cs in por for c in cs if c not in suyas]
            cortada = lambda c: any(c[0] < b < c[2] for b in (r[2], r[2] + r[0]))
            if not any(cortada(c) for c in otros):
                return r
        return vista.encuadrar(vista.juntar(todas), W, H, w, ve=ve)

    def pedir(self, z: dict, t: float, cuadros: int) -> str:
        """z: {"bloque","camara"} o {"archivo"}; t = segundo del bloque o del archivo. Devuelve el nombre de la toma."""
        if z.get("archivo"):
            from .carpeta import ficha
            f = ficha(Path(z["archivo"]).expanduser())
            if not f:
                raise SystemExit(f"No se puede leer {z['archivo']}")
            f.update(pos=0.0, ppm=0.0, camara=z.get("camara", 2) - 1)
        else:
            f = ep._clip_de(self.r[z["bloque"]]["clips"], z["camara"] - 1, t, t + cuadros / FPS)
            if not f:
                raise SystemExit(f"La cámara {z['camara']} no tiene imagen en {t:.1f} s del bloque {z['bloque']}.")
        p = {"clip": f, "camara": f["camara"], "inicio": t, "fin": t + cuadros / FPS, "cuadros": cuadros,
             "recorte": self._con_cabezas(f, z, t, cuadros / FPS) or self.marco(f, z.get("cerca", 1.0), z.get("cara"), z.get("centro"))}
        self.planos.append(p)
        self.nombres.append(None)
        return f"toma:{len(self.planos) - 1}"

    def sacar(self) -> dict[str, str]:
        """Renderiza todo lo pedido. {"toma:3": "piezas/p_….mp4"} (rutas para Remotion)."""
        PUBLICO.mkdir(parents=True, exist_ok=True)
        rutas = ep._render_planos(self.planos, self.color, self.vis, self.dir / "tomas", 1080, 2)
        from . import revelado
        hechas = revelado.pasar([(r, PUBLICO / f"c_{r.name}", revelado.lut_remotion(self.dir / "luts")) for r in dict.fromkeys(rutas)], 3, 0)
        nombre = dict(zip(dict.fromkeys(rutas), hechas))
        return {f"toma:{i}": f"piezas/{nombre[r].name}" for i, r in enumerate(rutas)}

    def voz(self, b: int) -> np.ndarray:
        if not hasattr(self, "_voz"):
            self._voz = {}
        if b not in self._voz:
            self._voz[b] = sonido.leer_audio(self.trabajo / f"bloque_{b}" / "voz.wav", SR, 1)[:, 0].astype(np.float32)
        return self._voz[b]


def silueta(video: Path, cuadros: int) -> Path:
    """La persona recortada (ProRes con transparencia), para poner palabras gigantes detrás de ella."""
    from ..color.mascara import persona
    from ..medios import resumen
    out = video.with_name(video.stem + "_recorte.mov")
    if out.exists():
        return out
    m = persona(video, resumen(video), 0, cuadros / FPS, video.with_name(video.stem + "_mascara.mkv"), ancho=960)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(m), "-filter_complex",
                    "[1:v]erosion,erosion,scale=1920:1080:flags=bicubic,format=gray10le[m];[0:v]format=yuv444p10le[v];[v][m]alphamerge,format=yuva444p10le",
                    "-c:v", "prores_ks", "-profile:v", "4444", "-frames:v", str(cuadros), str(out)], check=True)
    return out


# ---------------------------------------------------------------- tráiler

def _recorte_voz(T: Tomas, b: int, a: float, z: float) -> np.ndarray:
    """La frase sola, pareja de volumen y sin chasquidos en los bordes."""
    x = T.voz(b)[int((a - .04) * SR): int((z + .07) * SR)].copy()
    n = int(.03 * SR)
    x[:n] *= np.linspace(0, 1, n)
    x[-n * 2:] *= np.linspace(1, 0, n * 2)
    e = np.sqrt(np.convolve(x ** 2, np.ones(4800) / 4800, "same"))
    act = e[e > e.max() * .2]
    return x * (10 ** (-17 / 20) / (np.median(act) + 1e-9))


def plan(guion: dict, T: Tomas) -> dict:
    """Guion -> escenas en cuadros enteros, tomas pedidas y sucesos para el sonido."""
    P = guion.get("pulso", 15)
    c, esc, voces, suc = 0, [], [], []
    al_pulso = lambda n: int(np.ceil(n / P - 1e-6)) * P
    for z in guion["escenas"]:
        if "negro" in z:
            n = int(z["negro"] * P)
            esc.append({"tipo": "negro", "desde": c, "cuadros": n, "texto": z.get("texto", "")})
        elif "calma" in z:
            n = int(z["calma"] * P)
            suc.append((c, "calma", n))
            esc.append({"tipo": "negro", "desde": c, "cuadros": n, "texto": ""})
        elif "fuego" in z or "fin" in z:
            suc.append((c, "fuego" if "fuego" in z else "fin", 0))
            continue
        elif "carta" in z:
            n = int(z.get("pulsos", 4) * P)
            esc.append({"tipo": "carta", "desde": c, "cuadros": n, "lineas": z["carta"].split("|"), "grande": z.get("grande", False)})
            suc.append((c, "carta", n))
        elif "rafaga" in z:
            k = int(z.get("pulsos", 1) * P)
            n = 0
            for q in z["rafaga"]:
                kk = int(q["pulsos"] * P) if q.get("pulsos") else k
                esc.append({"tipo": "toma", "desde": c + n, "cuadros": kk, "video": T.pedir(q, q["t"], kk), "flash": .35 if n == 0 else .16,
                            "zoom": q.get("zoom", [1.02, 1.09]), "sacudida": .5, "texto": q.get("texto", "")})
                suc.append((c + n, "corte", kk))
                n += kk
        elif "voz" in z:
            b, a, f = z["voz"]
            util = int(round((f - a + z.get("aire", .12)) * FPS))
            n = al_pulso(util + z.get("respiro", 2))
            # «oir» = dónde empieza y termina de verdad la voz: Whisper marca el final hasta 0,3 s antes de que acabe la palabra
            o = z.get("oir", [a, f])
            voces.append({"cuadro": c, "x": (b, a, f), "oir": (b, *o), "t": c / FPS + o[0] - a + z.get("corre", 0), "eco": z.get("eco", False)})
            cortes = [{"desde": a, **{k: z[k] for k in ("camara", "cerca", "cara", "zoom", "centro") if k in z}}] + z.get("tapas", [])
            for i, q in enumerate(cortes):
                i0 = int(round((q["desde"] - a) * FPS))
                i1 = int(round((cortes[i + 1]["desde"] - a) * FPS)) if i + 1 < len(cortes) else (n if z.get("lleno", True) else util)
                s = {"tipo": "toma", "desde": c + i0, "cuadros": i1 - i0, "video": T.pedir({"bloque": b, **q}, a + i0 / FPS, i1 - i0),
                     "zoom": q.get("zoom", [1.0, 1.07]), "flash": .5 if z.get("golpe") and i == 0 else 0, "sacudida": 1 if z.get("golpe") and i == 0 else 0}
                if i == 0 and z.get("palabra"):
                    s["palabra"] = z["palabra"]
                esc.append(s)
                suc.append((c + i0, "tapa", 0)) if i else None
            if z.get("golpe"):
                suc.append((c, "golpe", n))
            suc.append((c, "voz", n))
        c += n
    return {"escenas": esc, "cuadros": c, "voces": voces, "sucesos": suc, "pulso": P}


ACORDES = [(0, 3, 7), (-4, 0, 3), (-9 + 12, 7, 10), (-2, 2, 5)]       # Dm · Bb · F · C (semitonos desde re)


def musica_trailer(p: dict, tonica: float = 73.42) -> np.ndarray:
    """Tensión (corazón, colchón grave) -> golpe -> música grande -> silencio -> remate."""
    P, dur = p["pulso"], p["cuadros"] / FPS
    s = lambda q: q / FPS
    m = sc.Mezcla(dur + 1)
    suc = p["sucesos"]
    fuego = next((c for c, k, _ in suc if k == "fuego"), p["cuadros"])
    fin = next((c for c, k, _ in suc if k == "fin"), p["cuadros"])
    calmas = [(c, c + n) for c, k, n in suc if k == "calma"]
    quieto = lambda c: any(a <= c < b for a, b in calmas)
    compas = 4 * P
    r = lambda st, o=0: tonica * 2 ** (st / 12 + o)
    # tensión
    d = s(fuego)
    if d > 4:
        x = sc.cuerdas([r(0, -1), r(0), r(7, 0)], d - .15, .25, 5.0, 2)
        m.poner(x * np.linspace(.45, 1, len(x)), 0, -11, 0, .35)
        agudo = sc.cuerdas([r(0, 3), r(1, 3)], min(d * .55, 14), .7, min(d * .4, 9), 5)
        m.poner(agudo, max(d - len(agudo) / SR - .1, 0), -25, .3, .8)
    for i, q in enumerate(range(0, fuego, compas)):
        if not quieto(q):
            m.poner(sc.latido(), s(q), -5 + min(i, 6) * .5, 0, .12)
    for i, q in enumerate(range(max(fuego // 2 // compas * compas, 0), fuego - compas, P)):
        m.poner(sc.tic(i, 5200 if i % 4 else 3800), s(q), -21 if i % 4 else -17, .35 * (-1) ** i, .25)
    # sucesos
    for i, (c, k, n) in enumerate(suc):
        t = s(c)
        if k == "carta":
            m.poner(sc.impacto(seed=i), t, -4, 0, .35).poner(sc.metales(r(0, -1), min(3.2, s(n) + 1.4), .7, i), t, -9, 0, .3)
            m.poner(sc.paso(.6, i, True), t - .36, -8, 0, .2)
        elif k == "golpe":
            m.poner(sc.impacto(2.4, i), t, -7, 0, .3)
        elif k == "tapa":
            m.poner(sc.paso(.4, i, True), t - .22, -17, 0, .2)
        elif k == "corte":
            m.poner(sc.tambor(58 if i % 2 else 72, seed=i), t, -7, (-1) ** i * .25, .3).poner(sc.paso(.3, i), t - .17, -17, (-1) ** i * .4, .2)
        elif k == "calma":
            u = sc.subida(min(2.4, t))
            m.poner(u, t - len(u) / SR, -7, 0, .15)
    if d > 5 and fuego < p["cuadros"] and not any(b == fuego for _, b in calmas):
        m.poner(sc.subida(2.5), d - 2.5, -6, 0, .15)
    # música grande
    tope = min(fin, p["cuadros"])
    for i, q in enumerate(range(fuego, tope, compas)):
        if quieto(q):
            continue
        t, ac = s(q), ACORDES[i % 4]
        largo = s(min(compas, tope - q))
        m.poner(sc.metales(r(ac[0], -1), min(largo + .8, 3.2), 1.0, i), t, -7 if i % 2 == 0 else -11, 0, .25)
        m.poner(sc.cuerdas([r(z, 1) for z in ac] + [r(ac[0], 2)], largo + .5, .85, .12, i), t, -10, 0, .4)
        if i % 2 == 0:
            m.poner(sc.impacto(2.6, i), t, -5, 0, .25)
        for j in range(8):
            c = q + j * P // 2
            if c >= tope or quieto(c):
                continue
            nota = [0, 0, 1, 0, 2, 0, 1, 2][j]
            m.poner(sc.cuerda_corta(r(ac[nota], 1), vel=.9 if j % 4 == 0 else .65, seed=j), s(c), -8, -.25, .22)
            m.poner(sc.cuerda_corta(r(ac[nota], 2), vel=.7, seed=j + 9), s(c), -13, .3, .3)
            if j in (0, 3, 6):
                m.poner(sc.tambor(55, seed=j), s(c), -5, -.15, .3)
            if j in (2, 5, 7):
                m.poner(sc.tambor(92, .7, seed=j), s(c), -10, .3, .3)
            m.poner(sc.maraca(j), s(c), -17, .4, .1)
    x = m.salida(3.0)
    # los silencios son de verdad: la música se corta en seco y solo queda la sala
    g = np.ones(len(x))
    k = min(int(s(fuego) * SR), len(g)) if 0 < fuego < p["cuadros"] else 0
    g[:k] = 10 ** (np.linspace(-12, -4, k) / 20)          # empieza en susurro y va creciendo: así el golpe se siente
    for a, b in calmas:
        i, j = int(s(a) * SR), int(s(b) * SR)
        n = int(.05 * SR)
        g[i:i + n] = np.linspace(g[i], .05, n)
        g[i + n:j] = .05
    return x * g[:, None]


def voz_trailer(p: dict, T: Tomas) -> tuple[np.ndarray, np.ndarray]:
    """(voces con su eco, cuánto baja la música debajo de ellas)."""
    n = int((p["cuadros"] / FPS + 5) * SR)
    y, g = np.zeros((n, 2)), np.ones(n)
    for v in p["voces"]:
        x = _recorte_voz(T, *v["oir"])
        i = max(int((v["t"] - .04) * SR), 0)
        y[i:i + len(x)] += x[:, None]
        if v["eco"]:                           # la última palabra se queda en el aire
            k = int(.6 * SR)
            z = np.concatenate([x[-k:] * np.linspace(0, 1, k), np.zeros(int(2.6 * SR))])
            e = sc.reverb(sc.banda(z, 250, 6000), 2.6, 1.0)
            j = i + len(x) - k
            y[j:j + len(e)] += e[: n - j] * .5
        g[max(i - int(.12 * SR), 0): i + len(x)] = 10 ** (-7.5 / 20)
    k = int(.16 * SR)
    return y, np.convolve(np.pad(g, k, constant_values=1), np.ones(k) / k, "same")[k:-k]


CAMA_DB = -30.0         # cama de cuerdas en la zona que sí reproduce un celular (250-5000 Hz)


def _audible(x: np.ndarray) -> np.ndarray:
    return sc.banda(x, 250, 5000)


def cama(p: dict, tonica: float = 73.42) -> np.ndarray:
    """Cuerdas medias y suaves debajo de las voces: en las pausas nunca queda el parlante en silencio.
    Crece hasta el golpe grande, se aparta cuando entra la música y vuelve, más cálida, bajo el remate."""
    s = lambda q: q / FPS
    dur = p["cuadros"] / FPS
    fuego = s(next((c for c, k, _ in p["sucesos"] if k == "fuego"), 0))
    fin = s(next((c for c, k, _ in p["sucesos"] if k == "fin"), p["cuadros"]))
    r = lambda st, o=0: tonica * 2 ** (st / 12 + o)
    m = sc.Mezcla(dur + 1, 5)
    tramos = []                                         # (inicio, fin, notas, dB)
    primera = min((s(v["cuadro"]) for v in p["voces"]), default=0)
    t, i = max(primera - 1.0, 0), 0
    while t < fuego - .1:
        f = min(t + 7.5, fuego)
        f = fuego if fuego - f < 3 else f
        tramos.append((t, f, [(0, 7, 12, 15), (-4, 3, 8, 12), (5, 8, 12, 17), (7, 11, 14, 19)][i % 4], CAMA_DB - 2 + 4 * (t / max(fuego, 1))))
        t, i = f, i + 1
    if fin < dur - 1:
        tramos.append((fin + .3, dur + .6, (3, 7, 10, 15), CAMA_DB - 1))
    for k, (a, b, notas, db) in enumerate(tramos):
        x = sc.cuerdas([r(z, 1) for z in notas], b - a + 1.2, .55, 1.0, 20 + k)
        x = _audible(x) * np.clip((len(x) - np.arange(len(x))) / (1.2 * SR), 0, 1)
        medio = x[len(x) // 4: len(x) * 3 // 4]
        m.poner(x / (np.sqrt((medio ** 2).mean()) + 1e-9) * 10 ** (db / 20), a, 0, .25 * (-1) ** k, .25)
    y = m.salida(2.4)
    return y[: int((dur + 1) * SR)]


def palabras_cortadas(T, voces: list[dict], cerca: float = 14.0) -> list[tuple[float, str, float]]:
    """Cortes que caen con la voz todavía sonando: [(segundo del tráiler, «inicio»|«final», dB bajo el nivel de la frase)]."""
    h, out = int(.03 * SR), []
    db = lambda x, t: 20 * np.log10(np.sqrt((x[max(int(t * SR), 0):][:h] ** 2).mean()) + 1e-6)
    for v in voces:
        b, a, z = v["oir"]
        x = T.voz(b)
        nivel = np.percentile([db(x, t) for t in np.arange(a, z, .03)], 80)
        for lado, t, donde in (("inicio", a - .05, v["t"]), ("final", z + .05, v["t"] + z - a)):
            d = nivel - db(x, t)
            if d < cerca:
                out.append((round(donde, 2), lado, round(float(d), 1)))
    return out


def huecos(audio: np.ndarray, voces: list[dict], piso: float = -44.0, largo: float = .25) -> list[tuple[float, float]]:
    """Momentos dentro de una frase en que un parlante pequeño se quedaría callado: [(segundo, cuánto dura)]."""
    x, h, out = _audible(audio.mean(1)), int(.05 * SR), []
    for v in voces:
        a = v["t"]
        b = a + v["oir"][2] - v["oir"][1]
        n = 0
        for i in range(int(a * SR), int(b * SR) + h, h):
            q = x[i:i + h]
            callado = i < int(b * SR) and len(q) and 20 * np.log10(np.sqrt((q ** 2).mean()) + 1e-9) < piso
            if callado:
                n += 1
                continue
            if n * .05 >= largo:
                out.append((round(i / SR - n * .05, 2), round(n * .05, 2)))
            n = 0
    return out


def balance(x: np.ndarray, graves: float = -5.0, aire: float = 3.5) -> np.ndarray:
    """Menos sótano y más aire (dB): que se oiga igual de bien en el celular que en unos parlantes."""
    X, f = np.fft.rfft(x, axis=0), np.fft.rfftfreq(len(x), 1 / SR)
    db = graves / (1 + (f / 130) ** 3) + aire / (1 + (1700 / np.maximum(f, 1)) ** 2)
    return np.fft.irfft(X * 10 ** (db / 20)[:, None], len(x), axis=0)


def cerrar_mezcla(x: np.ndarray, dur: float, lufs: float = -14.0) -> np.ndarray:
    """Volumen final con techo suave (sin recortes duros)."""
    x = x[: int(round(dur * SR))]
    x = sc.banda(x, 28, None)
    for _ in range(3):
        x = x * 10 ** ((lufs - sonido.medir(x.mean(1).astype(np.float32))["lufs"]) / 20)
        y = np.abs(x).max(1)
        from scipy.ndimage import maximum_filter1d, uniform_filter1d
        ganar = np.minimum(1, .82 / (maximum_filter1d(y, 481) + 1e-9))
        x = x * uniform_filter1d(ganar, 481)[:, None]
    n = int(.02 * SR)
    x[-n:] *= np.linspace(1, 0, n)[:, None]
    return x.astype(np.float32)


# ---------------------------------------------------------------- Remotion

def _marca_props(marca: dict, dir_proyecto: Path) -> dict:
    from ..fuentes import ancha
    fam = marca.get("tipografia", {}).get("titulos", "Archivo")
    (REMOTION / "public" / "fuentes").mkdir(parents=True, exist_ok=True)
    try:
        f = ancha(fam)
        shutil.copy(f["ruta"], REMOTION / "public" / "fuentes" / f["ruta"].name)
        fuentes, familia = [{"familia": f["familia"], "peso": f["peso"], "archivo": f"fuentes/{f['ruta'].name}"}], f["familia"]
    except Exception:                                       # la fuente no tiene versión ancha: la normal
        from ..reels.subtitulos import _fuentes_publicas
        fuentes, familia = _fuentes_publicas(fam, str(dir_proyecto / "fuentes")), fam
    col = marca.get("colores", {})
    logo = dir_proyecto / "logo" / "trazos.json"
    return {"fuentes": fuentes, "familia": familia, "logo": json.loads(logo.read_text()) if logo.exists() else None,
            "colores": {"rojo": col.get("borgona", "#8A1024"), "vino": col.get("vino_oscuro", "#4D0720"),
                        "hondo": col.get("borgona_profundo", "#310107"), "crema": col.get("crema", "#F5EBE3"),
                        "durazno": col.get("durazno", "#F4D3B4"), "rosa": col.get("rosa_palo", "#C08C7F")}}


def dibujar(comp: str, props: dict, cuadros: int, salida: Path, cuadro: int | list[int] | None = None, hilos: int = 5,
            escala: float = 1, publico: Path | None = None, alfa: bool = False) -> Path:
    """Renderiza una composición de Remotion (o cuadros sueltos en PNG, para revisar)."""
    _preparar_remotion()
    props = {**props, "cuadros": cuadros}
    pj = salida.with_suffix(".props.json")
    pj.parent.mkdir(parents=True, exist_ok=True)
    pj.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    nav = [f"--browser-executable={_navegador()}"] if _navegador() else []
    nav += [f"--public-dir={publico}"] if publico else []
    base = ["npx", "remotion"]
    if cuadro is not None:
        d = salida.with_suffix("")
        d.mkdir(parents=True, exist_ok=True)
        for c in cuadro if isinstance(cuadro, list) else [cuadro]:
            subprocess.run([*base, "still", "src/index.ts", comp, str((d / f"{c:05d}.png").resolve()), f"--props={pj.resolve()}",
                            f"--frame={c}", "--log=error", *nav], cwd=REMOTION, check=True)
        return d
    if alfa:                                                 # capa transparente para poner encima (o detrás) de un video
        subprocess.run([*base, "render", "src/index.ts", comp, str(salida.resolve()), f"--props={pj.resolve()}", "--codec=prores",
                        "--prores-profile=4444", "--pixel-format=yuva444p10le", "--image-format=png", f"--concurrency={hilos}",
                        "--log=error", *nav], cwd=REMOTION, check=True)
        return salida
    subprocess.run([*base, "render", "src/index.ts", comp, str(salida.resolve()), f"--props={pj.resolve()}", "--codec=h264", "--crf=12",
                    "--image-format=jpeg", "--jpeg-quality=96", "--color-space=bt709", f"--concurrency={hilos}", "--muted", "--log=error", "--timeout=120000", f"--scale={escala}", *nav],
                   cwd=REMOTION, check=True)
    return salida


def unir(video: Path, audio: np.ndarray, salida: Path) -> Path:
    """Imagen y sonido en un archivo a la cadencia exacta del episodio."""
    wav = salida.with_suffix(".wav")
    sonido.escribir(audio, wav)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", ep.CADENCIA, "-i", str(video), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", str(salida)], check=True)
    return salida


# ---------------------------------------------------------------- música de fiesta (entrada y cocina)

def sabor(m: "sc.Mezcla", t0: float, pulsos: int, p: float, desde: int = 0, metales: bool = True, bajo: bool = True, db: float = 0):
    """Ritmo latino a `p` segundos por pulso: congas, maracas, clave, palmas, bajo tumbao, marimba y golpes de trompeta."""
    r = lambda st, o=0: 146.83 * 2 ** (st / 12 + o)
    acordes = [(0, 3, 7, 10), (5, 8, 12, 15), (7, 11, 14, 17), (0, 3, 7, 12)]          # Dm7 · Gm7 · A7 · Dm
    for b in range(pulsos):
        t, c, q = t0 + b * p, (desde + b) // 4, (desde + b) % 4
        ac = acordes[c % 4]
        for k in range(4):
            m.poner(sc.maraca(b * 4 + k), t + k * p / 4, db - (13 if k % 2 == 0 else 18), .45, .1)
        for x, tipo, f in {0: ((.5, "tapada", 205),), 1: ((0, "quemado", 220), (.5, "tapada", 205)), 2: ((.5, "tapada", 205),),
                           3: ((0, "abierta", 196), (.5, "abierta", 147))}[q]:
            m.poner(sc.conga(f, tipo, b), t + x * p, db - 7, -.35, .22)
        for x in {0: (0,), 1: (.5,), 2: (), 3: (0,)}[q] if c % 2 == 0 else {0: (), 1: (0,), 2: (0,), 3: ()}[q]:
            m.poner(sc.clave(), t + x * p, db - 15, .2, .35)
        if q in (1, 3):
            m.poner(sc.palmas(b), t, db - 8, 0, .3)
        if q in (0, 2):
            m.poner(sc.tambor(58, .5, .6, b), t, db - 7, 0, .08)
        if bajo:
            for x, n in {0: ((0, 0),), 1: ((.5, 2),), 2: (), 3: ((0, 0), (.5, 2))}[q]:
                m.poner(sc.bajo(r(ac[n], -2 if n == 0 else -2), p * 1.1), t + x * p, db - 5, 0, .04)
        for x in {0: (0, .5), 1: (.25, .75), 2: (.25, .5), 3: (0, .75)}[q]:
            for i, n in enumerate(ac[:3]):
                m.poner(sc.marimba(r(n, 1), .5), t + x * p, db - 13, .25 * (i - 1), .3)
        if metales and q == 0:
            m.poner(sc.trompeta([r(n, 1) for n in ac[1:]] + [r(ac[0], 0)], .26, .85, b), t, db - 9, .1, .35)
            m.poner(sc.trompeta([r(n, 1) for n in ac[1:]], .13, .7, b), t + 1.5 * p, db - 12, .1, .35)


def _tajos_reales(archivo: str, ts: list[float]) -> list[np.ndarray]:
    """El cuchillo de verdad, de las tomas de cocina: un pedacito por golpe."""
    x = sonido.leer_audio(Path(archivo).expanduser(), SR, 1)[:, 0]
    out = []
    for t in ts:
        y = sc.banda(x[int((t - .015) * SR): int((t + .22) * SR)].copy(), 110, None)
        y *= np.minimum(np.arange(len(y)) / 200, 1) * np.linspace(1, 0, len(y)) ** 1.2
        out.append(y / (np.abs(y).max() + 1e-9) * .8)
    return out


def sonido_entrada(cuadros: int, P: int, tajos: list[np.ndarray]) -> np.ndarray:
    p = P / FPS
    d = cuadros / FPS
    m = sc.Mezcla(d + 1)
    m.poner(sc.llama(1.8), 0, -7, 0, .3).poner(sc.chisporroteo(4 * p), 0, -20, .2, .2)
    m.poner(sc.cuerdas([73.42, 110, 146.83, 174.6], 4 * p, .5, 3 * p), 0, -13, 0, .4)
    m.poner(sc.latido(), 0, -5).poner(sc.latido(), 2 * p, -4)
    m.poner(sc.vino(2.1 * p), 1.9 * p, -9, 0, .3).poner(sc.subida(2 * p), 2 * p, -6, 0, .15)
    m.poner(sc.impacto(2.2), 4 * p, -4, 0, .25)
    sabor(m, 4 * p, 4, p, 0, True)
    for i in range(4):
        m.poner(tajos[i % len(tajos)], (4 + i) * p, -5, (-1) ** i * .3, .2)
    m.poner(sc.subida(p * .98, 4), 7 * p, -6, 0, .15).poner(sc.paso(.5, 2), 8 * p - .3, -6)
    for i, k in enumerate((8, 9, 10)):
        m.poner(sc.impacto(2.4, i), k * p, -3 - 2 * (i == 1), 0, .3)
    n = max(int((cuadros - 1.25 * P) / P) - 8, 1)
    sabor(m, 8 * p, n, p, 4)
    m.poner(sc.vino(1.3), 9.4 * p, -14, .3, .3).poner(sc.copa(), 12 * p, -9, .3, .5)
    f = d - 1.25 * p
    m.poner(sc.impacto(2.0, 7), f, -6, 0, .3).poner(sc.paso(.7, 5, True), f - .1, -5, 0, .25)
    m.poner(sc.marimba(293.7), f, -10, 0, .6).poner(sc.marimba(440), f, -12, .2, .6)
    x = m.salida(2.2)
    i = int(f * SR)
    x[i:] *= np.exp(-np.arange(len(x) - i) / SR * 3.2)[:, None]
    return x


def sonido_paso(cuadros: int, P: int, tajos_c: list[int], tajos: list[np.ndarray], lectura: int = 0) -> np.ndarray:
    """lectura = pulsos de más para leer los paneles: la cocina sigue sonando y el cierre se corre."""
    fin = 10 + lectura
    p, d, s = P / FPS, cuadros / FPS, lambda c: c / FPS
    m = sc.Mezcla(d + 2)
    m.poner(sc.filo(), .1 * p, -6, .3, .4)
    for i, c in enumerate(tajos_c):
        m.poner(tajos[i % len(tajos)], s(c), -1, (-1) ** i * .35, .25).poner(sc.tambor(66 + 6 * i, .8, seed=i), s(c), -8, 0, .2)
        m.poner(sc.filo(i, .3), s(c) - .03, -16, (-1) ** i * .5, .3)
    m.poner(sc.subida(1.6 * p, 3), 2.4 * p, -12, 0, .1)
    m.poner(sc.impacto(2.2), 4 * p, -5, 0, .25).poner(sc.llama(2.2), 4 * p - .16, -5, -.2, .2)
    m.poner(sc.chisporroteo(d - 4 * p + .6), 4 * p, -15, .35, .15).poner(sc.hervor((6.5 + lectura) * p, 2), 6 * p, -21, -.45, .2)
    sabor(m, 4 * p, 8 + lectura, p, 0)
    for i, (k, g) in enumerate(((5, -1), (5.5, -7), (5.75, -6), (6.5, -6), (6.75, -5))):
        m.poner(tajos[(i + 1) % len(tajos)], k * p, g, .2 * (-1) ** i, .2)
    for i in range(3):
        m.poner(sc.paso(.4, i, True), (7 + i) * p - .28, -6, (i - 1) * .5, .2)
        m.poner([sc.olla(1), sc.copa(2), sc.olla(4)][i], (7 + i) * p, -8, (i - 1) * .5, .35)
    for i in range(2 * lectura):                         # mientras se lee, el cuchillo lleva el ritmo bajito
        m.poner(tajos[i % len(tajos)], (fin - lectura + i / 2) * p, -9, .3 * (-1) ** i, .2)
    m.poner(sc.subida(1.3 * p, 6), (fin - 1.1) * p, -10, 0, .1)
    m.poner(sc.impacto(2.2, 3), fin * p, -5, 0, .3).poner(sc.paso(.7, 9), (fin + .9) * p, -7)
    m.poner(sc.impacto(2, 5), (fin + 2) * p, -10, 0, .3).poner(sc.copa(5), (fin + 2) * p, -9, .2, .5)
    for f in (146.8, 220, 349.2, 440):
        m.poner(sc.marimba(f), (fin + 2) * p, -9, 0, .5)
    x = m.salida(1.9)
    i = int((fin + 2.2) * p * SR)
    x[i:] *= np.exp(-np.arange(len(x) - i) / SR * 2.6)[:, None]
    return x


# ---------------------------------------------------------------- las tres piezas

def _plano_borde(T: Tomas, bloque: int, dec: dict, primero: bool, cuadros: int) -> str:
    """El mismo plano con que empieza (o termina) el bloque en el episodio, unos cuadros antes (o después):
    así la animación entra y sale sin que se note la costura."""
    r = {**T.r[bloque], "_dir": str(T.trabajo / f"bloque_{bloque}")}
    q = ep.montar_bloque(r, dec.get(str(bloque), {}))["planos"][0 if primero else -1]
    d = cuadros / FPS
    a = q["inicio"] - d if primero else q["fin"]
    f = q["clip"]
    if not (f["pos"] <= a and a + d <= f["pos"] + f["duracion"]):
        f = ep._clip_de(T.r[bloque]["clips"], q["camara"], a, a + d)
        if f is None:                                    # la cámara no grabó antes/después: se congela el borde más cercano
            f, a = q["clip"], (q["inicio"] if primero else q["fin"] - d)
    T.planos.append({"clip": f, "camara": f["camara"], "inicio": a, "fin": a + d, "cuadros": cuadros,
                     "recorte": q.get("recorte") or T.vis[f["nombre"]]["recorte"]})
    return f"toma:{len(T.planos) - 1}"


def hacer(que: str, guion: dict, trabajo: Path, look, marca: dict, dir_proyecto: Path, salida: Path, cuadro=None, hilos: int = 5,
          solo_sonido: bool = False, escala: float = 1, avisar=print) -> Path:
    """que: "trailer" | "entrada" | "paso". cuadro = lista de cuadros para revisar en vez de todo el video."""
    T = Tomas(trabajo, look, avisar)
    dec = ep._leer(trabajo / "decisiones.json", {})
    g = guion[que]
    base = _marca_props(marca, dir_proyecto)
    if que == "trailer":
        T.franja = 138 / 1080                            # las franjas 2.39:1 de Barras
        p = plan(g, T)
        rutas = {} if solo_sonido else T.sacar()
        for e in p["escenas"]:
            if e.get("video") and rutas:
                e["video"] = rutas[e["video"]]
                if e.get("palabra"):
                    s = silueta(REMOTION / "public" / e["video"], e["cuadros"])
                    e["persona"] = f"piezas/{s.name}"
        comp, props, n = "Trailer", {**base, "escenas": p["escenas"]}, p["cuadros"]
        v, baja = voz_trailer(p, T)
        mus = balance(musica_trailer(p), -3, 4.5)
        k = min(len(mus), len(v))
        mus = mus[:k] * (10 ** (-20 / 20) / np.sqrt((mus[:k] ** 2).mean()))
        lecho = cama(p)[:k]
        mezcla = v[:k] + mus * baja[:k, None]
        mezcla[:len(lecho)] += lecho
        audio = cerrar_mezcla(mezcla, n / FPS)
        for t, lado, d in palabras_cortadas(T, p["voces"]):
            avisar(f"  ⚠ tráiler {t:.1f} s: palabra cortada al {lado} (la voz sigue a {d:.0f} dB de su nivel)")
        for t, d in huecos(audio, p["voces"]):
            avisar(f"  ⚠ tráiler {t:.1f} s: {d:.2f} s casi en silencio mientras hablan")
    else:
        P = g.get("pulso", 13)
        n = int(round(g["pulsos"] * P))
        if que == "entrada":
            v0 = 4 * P
            ven = []
            for q in g["ventanas"]:
                m = int(q["pulsos"] * P)
                ven.append({"video": T.pedir(q, q["t"], m + 2), "desde": v0, "cuadros": m + 2})
                v0 += m
            ab = int(round(1.25 * P)) + 2
            props = {**base, "pulso": P, "ventanas": ven, "pan": T.pedir(g["pan"], g["pan"]["t"], 4 * P) if g.get("pan") else None,
                     "episodio": g.get("episodio", ""), "despues": {"video": _plano_borde(T, g["bloque"], dec, True, ab), "cuadros": ab}}
            comp, audio = "Entrada", sonido_entrada(n, P, _tajos_reales(**g["tajos"]))
        else:
            tj = [int(round(x * P)) for x in g.get("tajos_en", (1, 2, 2.5, 3, 3.5))]
            lec = int(g.get("lectura", 0))
            props = {**base, "pulso": P, "lectura": lec, "tajos": tj, "arriba": g["arriba"], "palabra": g["palabra"],
                     "antes": _plano_borde(T, g["de"], dec, False, 4 * P + 18), "accion": T.pedir(g["accion"], g["accion"]["t"], 6 * P),
                     "paneles": [{"video": T.pedir(q, q["t"], (5 + lec) * P), "texto": q["texto"]} for q in g["paneles"]],
                     "despues": _plano_borde(T, g["a"], dec, True, n - (10 + lec) * P)}
            comp, audio = "Paso", sonido_paso(n, P, tj, _tajos_reales(**g["tajos"]), lec)
        audio = cerrar_mezcla(balance(audio, -8, 4.5), n / FPS, -15.0)
        rutas = {} if solo_sonido else T.sacar()

        def poner(x):
            if isinstance(x, dict):
                return {k: poner(z) for k, z in x.items()}
            if isinstance(x, list):
                return [poner(z) for z in x]
            return rutas.get(x, x) if isinstance(x, str) else x
        props = poner(props)
    if solo_sonido:
        sonido.escribir(audio, salida.with_suffix(".wav"))
        return salida.with_suffix(".wav")
    if cuadro is not None:
        return dibujar(comp, props, n, salida, cuadro)
    mudo = dibujar(comp, props, n, salida.with_name(salida.stem + "_mudo.mp4"), hilos=hilos, escala=escala)
    return unir(mudo, audio, salida)
