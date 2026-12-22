"""De una carpeta a un episodio terminado.

  leer      ordena la carpeta en una línea de tiempo (carpeta.py)
  preparar  voz limpia, quién habla, transcripción y propuesta de cortes; escribe lectura.txt
  armar     aplica las decisiones, monta, revisa y deja UNA lista corta de puntos para Jose

Entre preparar y armar, Claude lee lectura.txt completa y escribe decisiones.json: es lo que
convierte decenas de dudas en unos pocos puntos marcados.
"""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from ..color.proceso import linea_concat
from ..reels.energia import MapaEnergia
from . import boca, control, limpieza, montaje, vista, voz as sonido
from .carpeta import leer, t_video
from .multicam import PASO, hablantes, voz_por_paso

CADENCIA = "24000/1001"   # cadencia de cine; los clips a 30 se funden entre cuadros para que no salten
FPS = 24000 / 1001
PUNTOS_MAX = 8


def _guardar(p: Path, x):
    """Primero a un lado y luego a su sitio: si la Mac se apaga a mitad, el archivo anterior sigue entero."""
    t = p.with_name(f".{os.getpid()}_{p.name}")
    t.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")
    t.replace(p)


@contextmanager
def ocupado(trabajo: Path):
    """Una sola corrida a la vez por carpeta de trabajo (dos a la vez se dañan los archivos entre sí)."""
    import fcntl
    trabajo.mkdir(parents=True, exist_ok=True)
    with open(trabajo / ".ocupado", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"Ya hay otra corrida de Hofman trabajando en {trabajo}. Espera a que termine.") from None
        yield


def espacio(carpeta: Path, minutos: float, por_minuto: float = 0.35) -> str | None:
    """Aviso si el disco no alcanza (GB por minuto de video terminado, contando los planos)."""
    import shutil
    libre, falta = shutil.disk_usage(carpeta).free / 1e9, minutos * por_minuto + 5
    return f"Quedan {libre:.0f} GB libres y este video puede necesitar {falta:.0f} GB." if libre < falta else None


def _leer(p: Path, x=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else x


def _lim(xs, dec=4):
    return [None if np.isnan(x) else round(float(x), dec) for x in xs]


# ---------------------------------------------------------------- preparar

def preparar_bloque(b: dict, d: Path, nombres: dict, contexto: str | None, avisar=print) -> dict:
    d.mkdir(parents=True, exist_ok=True)
    dur = b["fin"] - b["inicio"]
    clips = [{**f, "pos": f["pos"] - b["inicio"]} for f in b["clips"]]
    # lo ubicado solo por reloj puede estar corrido hasta 1 s: no entra si hay otra cámara
    seguros = [f for f in clips if f["sincronia"] == "audio"]
    aparte = [f["nombre"] for f in clips if f["sincronia"] != "audio"] if seguros else []
    clips = seguros or clips
    n = int(dur / PASO)

    # 1) sonido
    cruda, final = d / "voz_cruda.wav", d / "voz.wav"
    inf = _leer(d / "sonido.json")
    if not (inf and cruda.exists() and final.exists()):
        x, inf = sonido.elegir(clips, dur)
        sonido.escribir(x, cruda)
        y, inf["limpieza"] = sonido.limpiar(x)
        sonido.escribir(y, final)
        _guardar(d / "sonido.json", inf)

    # 2) qué muestra cada cámara y hacia dónde encuadrar
    vis = _leer(d / "vista.json") or {}
    for f in clips:
        if f["nombre"] not in vis:
            v = vista.mirar(f["archivo"], f["duracion"])
            vis[f["nombre"]] = {**v, "recorte": vista.encuadre(v, f["ancho"], f["alto"])}
    _guardar(d / "vista.json", vis)
    cams = sorted({f["camara"] for f in clips})
    tipos = {}
    for c in cams:
        fs = [f for f in clips if f["camara"] == c]
        votos = {}
        for f in fs:
            votos[vis[f["nombre"]]["tipo"]] = votos.get(vis[f["nombre"]]["tipo"], 0) + f["duracion"]
        tipos[c] = max(votos, key=votos.get)
    personas = [c for c in cams if tipos[c] == "persona"]

    # 3) quién habla
    voz = voz_por_paso(cruda, n)
    movs = []
    for c in personas:
        m = np.full(n, np.nan)
        for f in (f for f in clips if f["camara"] == c):
            cache = d / f"boca_{Path(f['nombre']).stem.replace(' ', '_')}.npy"
            a, z = max(f["pos"], 0.0), min(f["pos"] + f["duracion"], dur)
            if cache.exists():
                ap = np.load(cache)
            else:
                ap = boca.apertura_rapida(Path(f["archivo"]), max(t_video(f, a), 0), z - a)
                np.save(cache, ap)
            mv = boca.movimiento(ap) if np.isfinite(ap).any() else ap
            i = int(round(a / PASO))
            m[i:i + len(mv)] = mv[: n - i]
        movs.append(m)
    quien = hablantes(movs, voz) if movs else np.full(n, -1)

    # 4) palabras y propuesta de cortes
    from ..reels.transcribir import cargar_o_transcribir
    tr = cargar_o_transcribir(cruda, d, contexto=contexto)
    mapa = MapaEnergia.desde_audio(cruda)
    palabras = mapa.afinar_palabras(tr["palabras"])
    for p in palabras:
        q = quien[int(p["inicio"] / PASO): max(int(p["fin"] / PASO), int(p["inicio"] / PASO) + 1)]
        q = q[q >= 0]
        p["quien"] = int(np.bincount(q).argmax()) if len(q) else -1
    fuera = limpieza.voz_fuera(movs, voz)
    cortes = limpieza.proponer(palabras, mapa, dur, fuera)
    r = {"duracion": dur, "clips": clips, "tipos": {str(k): v for k, v in tipos.items()}, "personas": personas,
         "generales": [c for c in cams if tipos[c] == "general"], "quien": quien.tolist(), "movs": [_lim(m) for m in movs],
         "voz": voz.astype(int).tolist(), "palabras": palabras, "cortes": cortes, "voz_fuera": fuera, "aparte": aparte,
         "sonido": inf}
    _guardar(d / "preparado.json", r)
    from ..reels.control import gagueos
    sospechas = gagueos(tr["palabras"], [{"inicio": 0, "fin": dur}], mapa)      # repeticiones que el texto no muestra
    (d / "lectura.txt").write_text(lectura(r, nombres) + ("\n\nREVISAR DE OÍDO (posibles gagueos que el texto no muestra):\n  - "
                                                          + "\n  - ".join(sospechas) if sospechas else ""), encoding="utf-8")
    return r


def _nombre(r, q, nombres):
    return "?" if q < 0 else nombres.get(str(r["personas"][q] + 1), f"P{q + 1}") if r["personas"] else "?"


def lectura(r: dict, nombres: dict) -> str:
    """El guion completo con las propuestas marcadas, para leerlo de corrido."""
    L = ["# [inicio-fin] QUIÉN texto · ✂ = se quita solo · ❓cN = dudoso (confianza) · (fuera) = nadie en cámara mueve la boca", ""]
    cs = [c for c in r["cortes"] if c["texto"] or c["fin"] - c["inicio"] > 4]
    usados = set()
    for f in limpieza.frases_de(r["palabras"]):
        for k, c in enumerate(cs):
            if k not in usados and c["inicio"] <= f["inicio"] + 0.3:
                usados.add(k)
                m = "✂" if c["confianza"] >= limpieza.AUTO else f"❓{c.get('id')} ({c['confianza']})"
                L.append(f"    {m} {c['inicio']:.1f}-{c['fin']:.1f} {c['motivo']}")
        d = max(f["fin"] - f["inicio"], 0.1)
        fu = sum(max(0, min(f["fin"], b) - max(f["inicio"], a)) for a, b in r["voz_fuera"]) / d > 0.6
        L.append(f"[{f['inicio']:.1f}-{f['fin']:.1f}] {_nombre(r, f['quien'], nombres)}{' (fuera)' if fu else ''}: {f['texto']}")
    return "\n".join(L)


def preparar(carpeta: Path, trabajo: Path, solo: list[int] | None = None, nombres: dict | None = None,
             contexto: str | None = None, avisar=print) -> dict:
    r = _leer(trabajo / "carpeta.json") or leer(carpeta, trabajo)
    dec = _leer(trabajo / "decisiones.json", {})
    nombres = nombres or dec.get("nombres", {})
    out = {}
    for i, b in enumerate(r["bloques"], 1):
        if solo and i not in solo:
            continue
        avisar(f"Bloque {i} ({(b['fin'] - b['inicio']) / 60:.1f} min)…")
        out[i] = preparar_bloque(b, trabajo / f"bloque_{i}", nombres, contexto, avisar)
    return out


# ---------------------------------------------------------------- armar

def _clip_de(clips, cam, a, b):
    ok = [f for f in clips if f["camara"] == cam and f["pos"] <= a + 1e-3 and f["pos"] + f["duracion"] >= b - 0.05]
    return max(ok, key=lambda f: f["duracion"]) if ok else None


def _insertar(planos: list[dict], insertos: list[dict]) -> list[dict]:
    """Tomas de apoyo (manos, comida, detalles) que tapan la imagen mientras sigue la voz.
    {"archivo", "camara" (cuál la grabó), "toma" (s dentro del archivo), "inicio", "fin"} en tiempo del bloque."""
    from .carpeta import ficha
    for z in insertos:
        f = ficha(Path(z["archivo"]).expanduser())
        a, b = z["inicio"], z["fin"]
        if not f or z.get("toma", 0) + b - a > f["duracion"] - 0.05:
            raise SystemExit(f"La toma de apoyo {z['archivo']} no existe o no alcanza para {b - a:.1f} s.")
        f.update(pos=a - z.get("toma", 0), ppm=0.0, camara=z.get("camara", 1) - 1)
        out = []
        for p in planos:
            x, y = max(p["inicio"], a), min(p["fin"], b)
            if y - x < 1e-3:
                out.append(p)
                continue
            if x - p["inicio"] > 1e-3:
                out.append({**p, "fin": x})
            nuevo = {**p, "inicio": x, "fin": y, "clip": f, "camara": f["camara"], "inserto": True, "salto": False,
                     "recorte": [f["ancho"], f["alto"], 0, 0]}
            if out and out[-1]["clip"] is f and abs(out[-1]["fin"] - x) < 1e-6 and out[-1]["tramo"] == p["tramo"]:
                out[-1]["fin"] = y
            else:
                out.append(nuevo)
            if p["fin"] - y > 1e-3:
                out.append({**p, "inicio": y})
        planos = out
    # un pedacito de menos de un segundo antes o después de la toma de apoyo se vería como un parpadeo
    for q in (planos[i] for i in range(1, len(planos) - 1) if planos[i - 1].get("inserto") or planos[i + 1].get("inserto")):
        if not q.get("inserto") and q["fin"] - q["inicio"] < 0.8:
            raise SystemExit(f"Queda un parpadeo de {q['fin'] - q['inicio']:.1f} s junto a la toma de apoyo en {q['inicio']:.1f}: corre el inserto.")
    return planos


def montar_bloque(r: dict, dec: dict, quitar_dudas=()) -> dict:
    """Decide tramos y planos de un bloque preparado."""
    dur = r["duracion"]
    d = Path(r["_dir"])
    mapa = MapaEnergia.desde_audio(d / "voz_cruda.wav")
    aplicar, dudas = limpieza.decidir(r["cortes"], dec)
    tr = montaje.a_cuadros(montaje.quitar_huecos(limpieza.tramos(aplicar, dur - 0.3, r["palabras"], mapa), r["clips"]), FPS)
    cams = sorted({f["camara"] for f in r["clips"]})
    ncam = {c: i for i, c in enumerate(cams)}
    n = len(r["quien"])
    C = montaje.cobertura(r["clips"], ncam, n)
    quien = np.array(r["quien"])
    movs = [np.array([np.nan if x is None else x for x in m]) for m in r["movs"]]
    gen = [ncam[c] for c in r["generales"]] + [ncam[c] for c in cams if r["tipos"][str(c)] == "vacia"]
    for e in dec.get("evitar", []):               # momentos en que alguien movió esa cámara (1 = cámara 1)
        if e["camara"] - 1 in ncam:
            C[ncam[e["camara"] - 1], max(int(e["inicio"] / PASO), 0): int(np.ceil(e["fin"] / PASO))] = False
    if not r["personas"] and len(gen) > 1:         # nadie tiene cámara propia: manda la que ve las caras más grandes
        caras = _leer(d / "vista.json", {})
        gen.sort(key=lambda k: -max((max((z[2] for z in caras.get(f["nombre"], {}).get("caras", [])[:2]), default=0)
                                     for f in r["clips"] if ncam[f["camara"]] == k and f["duracion"] > 0.4 * dur), default=0))
    if dec.get("camaras"):                         # orden puesto a mano: la principal primero; repetir una la muestra más
        gen = [ncam[c - 1] for c in dec["camaras"] if c - 1 in ncam] if not r["personas"] else gen
    cam = montaje.pintar(quien, movs, np.array(r["voz"], bool), [ncam[c] for c in r["personas"]], gen, C,
                         tr[0][0], tr[-1][1])
    pl = montaje.armar(cam, tr, C, gen)
    planos = montaje.con_archivo(pl, r["clips"], cams, gen)
    planos = _insertar(planos, dec.get("insertos", []))
    return {"tramos": tr, "planos": planos, "aplicados": aplicar, "dudas": dudas, "mapa": mapa}


def _render_planos(planos, color, vis, tmp: Path, alto: int, hilos: int = 3, ancho: int | None = None) -> list[Path]:
    from ..color import acabado, cine
    from ..color.proceso import _salida_yuv, cadena_color
    from ..medios import resumen
    from . import revelado
    tmp.mkdir(parents=True, exist_ok=True)
    ancho = ancho or alto * 16 // 9
    meta = {}
    for p in planos:
        meta.setdefault(p["clip"]["archivo"], None)
    for a in meta:
        meta[a] = resumen(Path(a))["video"]

    for p in planos:
        p["luts"] = color.lut(p["clip"], t_video(p["clip"], (p["inicio"] + p["fin"]) / 2))

    if color.look.final:                        # el último toque se mide en la cara de cada plano, ya con su color
        for c in {p["camara"] for p in planos if p["camara"] >= 0}:
            suyos = [p for p in planos if p["camara"] == c]
            with ThreadPoolExecutor(3) as ex:
                ms = list(ex.map(lambda p: revelado.medir(p["clip"]["archivo"], p["fin"] - p["inicio"], t_video(p["clip"], p["inicio"]), 4, p["luts"]), suyos))
            for p, m in zip(suyos, revelado.suavizar(ms)):
                p["final"] = revelado.lut(m, color.look.final, color.carpeta)

    def uno(ip):
        i, p = ip
        f, v = p["clip"], meta[p["clip"]["archivo"]]
        w, h, x, y = p.get("recorte") or vis[f["nombre"]]["recorte"]
        rec = "" if (w, h) == (f["ancho"], f["alto"]) else f"crop={w}:{h}:{x}:{y},"
        if p.get("camino"):                     # el encuadre acompaña a la persona; en 4:4:4 avanza de a un píxel
            rec = f"format=yuv444p10le,crop={w}:{h}:x='{vista.camino_ffmpeg(p['camino'])}':y={y}:exact=1,"
        fps_ = f"framerate=fps={CADENCIA}:scene=100," if f["fps"] > 27 else f"fps={CADENCIA}:round=near,"
        aca, cin = "", ""
        if f["camara"] >= 0:                    # intro y cierre ya vienen terminados
            ac = color.look.acabado
            ci = color.look.cine
            if vis.get(f["nombre"], {}).get("tipo") == "general":      # las ventanas grandes lavarían el plano
                g = float(ac.get("general", 0.45))
                ac = ac | {k: ac.get(k, 0) * g for k in ("mist", "glow")}
                ci = ci | {"halation": ci.get("halation", 0) * min(g / 0.45, 1)} if ci else ci
            aca = acabado.filtro(ac, ancho, alto)
            if ci:
                cin = ";".join(cine.filtro(ci, ancho, alto, "[c0]", None, "[c1]"))
        flt = (f"{rec}scale={ancho}:{alto}:flags=lanczos,{fps_}"
               f"{cadena_color(p['luts'], v.get('matriz'), v.get('rango'))}" + (f",{aca}" if aca else "")
               + (f",format=gbrp16le[c0];{cin};[c1]null" if cin else "")
               + (f",{revelado.filtro(p['final'])}" if p.get("final") else "")
               + f",{_salida_yuv()},tpad=stop_mode=clone:stop_duration=1,"
               f"setpts=N/({CADENCIA})/TB")      # todo plano empieza exactamente en 0
        out = tmp / f"p_{_huella(p, flt)}.mp4"          # mismo plano y mismo color: ya está hecho
        if not out.exists():
            med = out.with_suffix(f".{i}.tmp.mp4")
            ent, gr = [], ["-filter_complex", f"[0:v:0]{flt}[o]", "-map", "[o]"]
            if p.get("rotulo"):        # nombre en pantalla, medio segundo después de que aparece la persona
                ent = ["-i", p["rotulo"]]
                gr = ["-filter_complex", f"[0:v:0]{flt}[v];[1:v]scale={ancho}:{alto},setpts=PTS-STARTPTS+0.6/TB[r];"
                      f"[v][r]overlay=eof_action=pass:format=yuv420p10,setpts=N/({CADENCIA})/TB[o]", "-map", "[o]"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", *boca._acelerador(), "-ss", f"{max(t_video(f, p['inicio']), 0):.4f}",
                            "-i", f["archivo"], *ent, *gr, "-an", "-frames:v", str(p["cuadros"]),
                            "-c:v", "hevc_videotoolbox", "-bf", "0", "-q:v", "76",   # sin cuadros B: al unir no quedan huecos
                             "-profile:v", "main10", "-tag:v", "hvc1",
                            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", str(med)], check=True)
            med.replace(out)
        return out

    with ThreadPoolExecutor(hilos) as ex:
        return list(ex.map(uno, enumerate(planos)))


def _huella(p: dict, filtro: str) -> str:
    """Identifica un plano por lo que lo produce: archivo, tiempo, color (contenido de los LUT) y rótulo."""
    import hashlib
    h = hashlib.md5()
    for l in [*p["luts"], *([p["final"]] if p.get("final") else [])]:
        filtro = filtro.replace(str(l), "")
        h.update(Path(l).read_bytes())
    f = p["clip"]
    h.update(repr((f["archivo"], f.get("bytes"), round(f["pos"], 4), f["ppm"], round(p["inicio"], 4), p["cuadros"], p.get("rotulo"), filtro)).encode())
    return h.hexdigest()[:16]


def hash_corto(t: str) -> int:
    import zlib
    return zlib.crc32(t.encode())


def _pieza(ruta: str | None, cam: int) -> dict | None:
    """Intro o cierre ya terminado: entra tal cual, sin color encima, al volumen del episodio."""
    if not ruta:
        return None
    from .carpeta import ficha
    f = ficha(Path(ruta).expanduser())
    if not f:
        raise SystemExit(f"No se puede leer {ruta}")
    f.update(pos=0.0, ppm=0.0, camara=-1 if cam == 0 else -2)
    n = int(f["duracion"] * FPS)
    m = int(round(n / FPS * sonido.SR))
    x = sonido.leer_audio(f["archivo"], sonido.SR) if f["audio"] else np.zeros((m, 2), np.float32)
    x = np.repeat(x, 2, 1) if x.shape[1] == 1 else x[:, :2]
    x = np.pad(x, ((0, max(m - len(x), 0)), (0, 0)))[:m].copy()
    lufs = sonido.medir(x.mean(axis=1))["lufs"]
    if lufs > -60:
        g = 10 ** ((-14 - lufs) / 20)
        x *= min(g, 0.8 / (np.abs(x).max() + 1e-9))
    return {"cuadros": n, "audio": x, "plano": {"cam": -1, "camara": f["camara"], "clip": f, "inicio": 0.0, "fin": n / FPS, "bloque": 0}}


def _contar(planos):
    """Cuadros por plano, redondeando sobre el acumulado: nunca se corre la imagen respecto al sonido."""
    t = c = 0.0
    for p in planos:
        t += p["fin"] - p["inicio"]
        k = round(t * FPS)
        p["cuadros"], p["sale"] = int(k - c), c / FPS
        c = k
    return [p for p in planos if p["cuadros"] > 0]


def armar(trabajo: Path, salida: Path, look, solo: list[int] | None = None, alto: int = 1080, desde: float | None = None,
          hasta: float | None = None, escuchar: bool = True, marca: dict | None = None, fuentes: str = "", avisar=print) -> dict:
    """Monta el episodio completo. desde/hasta (s del montaje) = solo un pedazo, para ensayar."""
    dec = _leer(trabajo / "decisiones.json", {})
    dirs = sorted(trabajo.glob("bloque_*"), key=lambda p: int(p.name.split("_")[1]))
    orden = solo or dec.get("orden") or [int(p.name.split("_")[1]) for p in dirs]
    salida.parent.mkdir(parents=True, exist_ok=True)
    planos, audio, dudas, palabras, juntas, cap, vis, clips, hechos, tipos, quien, aire = [], [], [], [], [], [], {}, [], [], {}, [], 0.0
    avisos = []
    # piezas ya terminadas: "intro" (una o varias, al principio), "antes" {"3": ruta} (justo antes de ese bloque) y "cierre"
    piezas, sonidos = [], []                 # sonidos: [("voz", bloque) | ("pieza", sonido)] en orden

    def entra(ruta):
        nonlocal aire
        z = _pieza(ruta, 0)
        if z:
            z["t"] = aire
            piezas.append(z)
            planos.append(z["plano"])
            sonidos.append(("pieza", z["audio"]))
            aire += z["cuadros"] / FPS
            quien.extend([-1] * (int(aire / PASO) - len(quien)))

    intro = dec.get("intro") or []
    if solo is None:
        for ruta in [intro] if isinstance(intro, str) else intro:
            entra(ruta)
    for i in orden:
        if solo is None:
            entra(dec.get("antes", {}).get(str(i)))
        d = trabajo / f"bloque_{i}"
        r = {**_leer(d / "preparado.json"), "_dir": str(d)}
        m = montar_bloque(r, dec.get(str(i), {}))
        vis.update(_leer(d / "vista.json"))
        clips += [f.update(tipo=r["tipos"][str(f["camara"])]) or f for f in r["clips"]]
        tipos.update({int(k): v for k, v in r["tipos"].items()})
        x = sonido.leer_audio(d / "voz.wav", sonido.SR, 1)[:, 0]
        x, gan = sonido.igualar_voces(x, np.array(r["quien"]))
        audio.append(sonido.cortar(x, m["tramos"]))
        sonidos.append(("voz", len(audio) - 1))
        s = lambda T: montaje.ventana(m["tramos"], T)
        for p in m["planos"]:
            planos.append({**p, "bloque": i})
        for w in r["palabras"]:
            t = s((w["inicio"] + w["fin"]) / 2)
            if t is not None:
                h = (w["fin"] - w["inicio"]) / 2
                palabras.append({**w, "inicio": round(aire + t - h, 3), "fin": round(aire + t + h, 3)})
        q = 0.0
        for k, (a, b) in enumerate(m["tramos"]):
            quien += [r["quien"][min(int((a + z * PASO) / PASO), len(r["quien"]) - 1)] for z in range(int((b - a) / PASO))]
            if k:
                juntas.append(aire + q)
            q += b - a
        for z in m["dudas"]:
            a = s(z["inicio"] + 0.01)
            if a is not None:
                dudas.append({**z, "bloque": i, "t": aire + a, "t_fin": aire + (s(z["fin"] - 0.01) or a + 3)})
        for c in dec.get(str(i), {}).get("capitulos", []):
            t = s(c["inicio"])
            if t is None:
                t = min((s(a) for a, b in m["tramos"] if a >= c["inicio"]), default=None)
            if t is not None:
                cap.append({"t": round(aire + t, 2), "titulo": c["titulo"]})
        hechos.append({"bloque": i, "original_s": round(r["duracion"], 1), "queda_s": round(q, 1), "cortes": m["aplicados"],
                       "ganancias": gan, "aparte": r["aparte"], "microfono": r["sonido"]["camara"] + 1})
        if m["planos"] and any(p["clip"] is None for p in m["planos"]):
            raise SystemExit(f"Bloque {i}: hay un pedazo sin imagen de ninguna cámara.")
        aire += q
    if solo is None:
        entra(dec.get("cierre"))
    if piezas and piezas[0]["t"] == 0 and cap and min(c["t"] for c in cap) > 0:      # YouTube pide un capítulo en 0:00
        cap.append({"t": 0.0, "titulo": dec.get("titulo_intro", "Adelanto")})
    for z in piezas:
        vis[z["plano"]["clip"]["nombre"]] = {"recorte": vista.encuadre({"tipo": "vacia", "caras": []}, z["plano"]["clip"]["ancho"], z["plano"]["clip"]["alto"])}
    planos = _contar(planos)
    total = sum(p["cuadros"] for p in planos) / FPS
    if dec.get("nombres"):
        from . import rotulos
        for c, k in rotulos.donde(planos, tipos).items():
            if (nom := dec["nombres"].get(str(c + 1))):
                planos[k]["rotulo"] = str(rotulos.capa(nom, dec.get("roles", {}).get(str(c + 1), ""), marca or {}, fuentes,
                                                       trabajo / f"nombre_{c + 1}_{abs(hash_corto(nom + dec.get('roles', {}).get(str(c + 1), '')))}.mov"))

    # control antes de codificar: la sincronía de cada plano contra la voz
    errores = []
    sinc = []
    for i in orden:
        sinc += control.sincronia([p for p in planos if p["bloque"] == i and not p.get("inserto")], trabajo / f"bloque_{i}" / "voz_cruda.wav")
    fiables = [z for z in sinc if z["nitidez"] > 9]
    for z in fiables:
        if abs(z["desfase_s"]) > control.DESFASE_MAX:
            errores.append(f"{control.hms(z['plano']['sale'])} · {z['archivo']} está corrida {z['desfase_s'] * 1000:.0f} ms")
    for p in planos:
        if p.get("salto"):
            dudas.append({"motivo": "corte sin tapar", "pregunta": "Se ve un salto: no había otra cámara para taparlo. ¿Te sirve?",
                          "t": p["sale"], "t_fin": p["sale"] + 1, "confianza": 0.5, "texto": "", "bloque": p["bloque"], "inicio": p["inicio"], "fin": p["inicio"]})

    largos = [len(x) for x in audio]
    y, vol = sonido.nivelar(np.concatenate(audio))       # todas las voces juntas: el mismo volumen de principio a fin
    y = np.pad(y, (0, max(sum(largos) - len(y), 0)))
    n = int(0.25 * sonido.SR)
    trozos = []
    for clase, z in sonidos:
        if clase == "voz":
            i0 = sum(largos[:z])
            v = np.repeat(y[i0: i0 + largos[z]].copy()[:, None], 2, 1)
            v[:480] *= np.linspace(0, 1, 480)[:, None]
            v[-n:] *= np.linspace(1, 0, n)[:, None] if z == len(largos) - 1 else 1
            trozos.append(v)
        else:
            trozos.append(z)
    y = np.concatenate(trozos)
    m = int(round(total * sonido.SR))
    y = np.pad(y, ((0, max(m - len(y), 0)), (0, 0)))[:m]
    a0, b0 = desde or 0.0, min(hasta or total, total)
    if desde is not None or hasta is not None:
        planos = [p for p in planos if p["sale"] + p["cuadros"] / FPS > a0 and p["sale"] < b0]
        a0, b0 = planos[0]["sale"], planos[-1]["sale"] + planos[-1]["cuadros"] / FPS
        y = y[int(round(a0 * sonido.SR)): int(round(b0 * sonido.SR))]
    from .igualar import Colorista
    color = Colorista.medir(clips, look, trabajo, tipos, avisar)
    tmp = salida.with_suffix("").parent / (salida.stem + "_planos")
    partes = _render_planos(planos, color, vis, tmp, alto)
    completo = desde is None and hasta is None and solo is None
    for f in tmp.glob("p_*.mp4"):            # planos de un montaje anterior que ya no se usan (un ensayo no borra nada)
        if completo and f not in partes and ".tmp" not in f.name:
            f.unlink()
    wav = tmp / "voz_final.wav"
    sonido.escribir(y, wav)
    (tmp / "lista.txt").write_text("".join(linea_concat(p) for p in partes))
    cap = sorted(cap, key=lambda c: c["t"])
    ex = []
    if cap and desde is None:
        md = ";FFMETADATA1\n"
        for c, sig in zip(cap, cap[1:] + [{"t": total}]):
            md += f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(c['t'] * 1000)}\nEND={int(sig['t'] * 1000)}\ntitle={c['titulo']}\n"
        (tmp / "capitulos.txt").write_text(md, encoding="utf-8")
        ex = ["-i", str(tmp / "capitulos.txt"), "-map_metadata", "2", "-map_chapters", "2"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "lista.txt"), "-i", str(wav), *ex,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(salida)], check=True)

    # control del archivo terminado
    dv, da = control.duraciones(salida)
    if abs(dv - da) > 0.08:
        errores.append(f"La imagen dura {dv:.2f} s y el sonido {da:.2f} s.")
    if abs(dv - (b0 - a0)) > 0.08:
        errores.append(f"El archivo dura {dv:.2f} s y debía durar {b0 - a0:.2f} s.")
    im = control.imagen(salida, dv)
    errores += [f"{control.hms(t)} · imagen en negro ({k:.1f} s)" for t, k in im["negros"]
                if not any(z["t"] - a0 - .5 <= t < z["t"] + z["cuadros"] / FPS - a0 for z in piezas)]
    avisos += [f"{control.hms(t)} · imagen quieta más de 1 s" for t in im["congelados"]
               if not any(z["t"] - a0 - .5 <= t < z["t"] + z["cuadros"] / FPS - a0 for z in piezas)]
    col = control.color(salida, [{**p, "sale": p["sale"] - a0} for p in planos if not p.get("inserto")], esperado=color.esperado(clips))
    if not col["bien"]:
        errores.append(f"El color de la cara cambia entre cámaras: {col['brillo']} de brillo y {col['tono']} de tono "
                       f"(máximo {control.COLOR_BRILLO:.0f} y {control.COLOR_TONO:.0f}).")
    if abs(vol["lufs"] + 14) > 1:
        errores.append(f"Volumen final {vol['lufs']} LUFS (debe ser -14).")
    if vol["pico"] > -0.5:
        errores.append(f"Picos de sonido en {vol['pico']} dB.")
    dentro = [w for w in palabras if a0 <= w["inicio"] and w["fin"] <= b0]
    esperadas = [{**w, "inicio": w["inicio"] - a0, "fin": w["fin"] - a0} for w in dentro]
    jt = [t - a0 for t in juntas if a0 < t < b0]
    perdidas = []
    if escuchar:
        from ..reels.transcribir import transcribir
        oido = transcribir(wav)
        _guardar(tmp / "oido.json", oido)
        perdidas = control.palabras_perdidas(esperadas, oido["palabras"], jt)
        avisos += [f"{control.hms(p['t'])} · revisar «{p['palabra']}» junto a un corte" for p in perdidas]
    resumen = {"video": str(salida), "duracion_s": round(dv, 2), "planos": len(planos), "cortes": len(juntas), "volumen": vol,
               "sincronia": {"revisados": len(sinc), "medibles": len(fiables),
                             "peor_ms": round(max((abs(z["desfase_s"]) for z in fiables), default=0) * 1000, 1)},
               "por_camara_s": {}, "bloques": hechos, "capitulos": cap, "errores": errores, "avisos": avisos, "color": col}
    for p in planos:
        if p["camara"] < 0:
            continue
        k = f"cámara {p['camara'] + 1} ({tipos[p['camara']]})"
        resumen["por_camara_s"][k] = round(resumen["por_camara_s"].get(k, 0) + p["cuadros"] / FPS, 1)
    # puntos para Jose: pocos y ordenados por importancia
    dudas = [z for z in dudas if a0 <= z["t"] < b0]
    dudas.sort(key=lambda z: (-(z.get("importancia", 1)), abs(z["confianza"] - 0.6)))
    puntos = sorted(dudas[:PUNTOS_MAX], key=lambda z: z["t"])
    resumen["puntos"] = [{"n": k, "minuto": control.hms(z["t"] - a0), "t": round(z["t"] - a0, 2), "t_fin": round(z["t_fin"] - a0, 2),
                          "pregunta": z["pregunta"], "motivo": z["motivo"], "texto": z["texto"][:240], "bloque": z["bloque"],
                          "id": z.get("id"), "inicio": z["inicio"], "fin": z["fin"]} for k, z in enumerate(puntos, 1)]
    resumen["sin_marcar"] = len(dudas) - len(puntos)
    guarda = trabajo if completo else trabajo / "ensayo"       # un ensayo no toca los datos del episodio completo
    guarda.mkdir(exist_ok=True)
    _guardar(guarda / "resumen.json", resumen)
    _guardar(guarda / "transcripcion.json", {"palabras": [{k: v for k, v in w.items()} for w in esperadas],
             "frases": [{"texto": f["texto"], "inicio": f["inicio"], "fin": f["fin"]} for f in limpieza.frases_de(esperadas)]})
    _guardar(guarda / "hablantes.json", {"quien": quien[int(a0 / PASO): int(b0 / PASO)]})
    _guardar(guarda / "planos.json", [{k: v for k, v in p.items() if k not in ("clip", "luts")} | {"archivo": p["clip"]["nombre"]}
             | ({"clip": p["clip"]} if p.get("inserto") else {}) for p in planos])
    return resumen


def informe(r: dict) -> str:
    L = [f"Duración {control.hms(r['duracion_s'])} · {r['planos']} planos · {r['cortes']} cortes · "
         f"volumen {r['volumen']['lufs']} LUFS (picos {r['volumen']['pico']} dB)",
         f"Sincronía: {r['sincronia']['medibles']} de {r['sincronia']['revisados']} planos medidos, el peor a {r['sincronia']['peor_ms']} ms",
         "Tiempo en pantalla: " + " · ".join(f"{k} {control.hms(v)}" for k, v in r["por_camara_s"].items())]
    if r.get("color"):
        L.append(f"Color entre cámaras (cara): brillo {r['color']['brillo']} · tono {r['color']['tono']} · {r['color']['caras']}")
    L += ["ERRORES:"] + [f"  ✗ {e}" for e in r["errores"]] if r["errores"] else ["Errores: ninguno"]
    L += [f"  ⚠ {a}" for a in r["avisos"]]
    L += [f"PUNTOS PARA REVISAR ({len(r['puntos'])}):"]
    L += [f"  {p['n']}. {p['minuto']} · {p['pregunta']} — {p['motivo']}: «{p['texto'][:110]}»" for p in r["puntos"]]
    return "\n".join(L)


# ---------------------------------------------------------------- reels verticales

def reel(trabajo: Path, t0: float, t1: float, salida: Path, look, avisar=print) -> Path:
    """Vertical 1080x1920 de un momento del episodio, desde los originales: cada plano, encuadrado en la cara."""
    planos = _leer(trabajo / "planos.json")
    clips = {}
    for d in trabajo.glob("bloque_*"):
        r = _leer(d / "preparado.json")
        for f in r["clips"]:
            clips[(int(d.name.split("_")[1]), f["nombre"])] = (f, r)
    sel = []
    for p in planos:
        ini, fin = p["sale"], p["sale"] + p["cuadros"] / FPS
        a, b = max(ini, t0), min(fin, t1)
        if b - a < 1 / FPS:
            continue
        if p.get("inserto"):                         # toma de apoyo: va tal cual, centrada
            sel.append({"clip": p["clip"], "camara": p["camara"], "inicio": p["inicio"] + a - ini, "fin": p["inicio"] + b - ini,
                        "bloque": p["bloque"], "tramo": p["tramo"], "centro": True})
            continue
        if (p["bloque"], p["archivo"]) not in clips:
            raise SystemExit(f"Ese momento cruza la intro o una animación ({control.hms(ini)}): elige uno con conversación.")
        f, r = clips[(p["bloque"], p["archivo"])]
        T = p["inicio"] + a - ini
        if r["tipos"][str(f["camara"])] != "persona" and r["personas"]:      # el general no cabe en vertical: quien habla
            q = [x for x in r["quien"][int(T / PASO): int((T + b - a) / PASO)] if x >= 0]
            c = r["personas"][max(set(q), key=q.count) if q else 0]
            f = _clip_de(r["clips"], c, T, T + b - a) or f
        sel.append({"clip": f, "camara": f["camara"], "inicio": T, "fin": T + b - a, "bloque": p["bloque"], "tramo": p["tramo"]})
    junto = []                                   # dos seguidos de la misma cámara son un solo plano
    for p in sel:
        if junto and junto[-1]["clip"] is p["clip"] and abs(junto[-1]["fin"] - p["inicio"]) < 0.01:
            junto[-1]["fin"] = p["fin"]
        else:
            junto.append(p)
    vistas: dict[str, list] = {}
    for p in junto:
        f = p["clip"]
        d = p["fin"] - p["inicio"]
        ts = np.linspace(0.1, d - 0.1, int(np.clip(d / 0.6, 3, 90)))
        cs = [] if p.get("centro") else vista.cabezas(f["archivo"], [t_video(f, p["inicio"] + t) for t in ts], f["ancho"], f["alto"])
        con = [(t, max(c, key=lambda z: z[2] - z[0])) for t, c in zip(ts, cs) if c]
        if con:
            p["_ve"] = ([c for _, c in con], [t for t, _ in con])
            vistas.setdefault(f["archivo"], []).extend(p["_ve"][0])
            continue
        cara, h = [0.5], f["alto"]
        w = h * 9 / 16
        x = float(np.clip(cara[0] * f["ancho"] - w / 2, 0, f["ancho"] - w))
        p["recorte"] = [int(v) // 2 * 2 for v in (w, h, x, 0)]
    for p in junto:
        if p.get("_ve"):
            f = p["clip"]
            p["recorte"], p["camino"] = vista.vertical(*p.pop("_ve"), f["ancho"], f["alto"], vistas[f["archivo"]])
    junto = _contar(junto)
    from .igualar import Colorista
    tipos = {f["camara"]: r["tipos"][str(f["camara"])] for f, r in clips.values()}
    color = Colorista.medir([f for f, _ in clips.values()], look, trabajo, tipos, avisar)
    tmp = salida.parent / (salida.stem + "_planos")
    partes = _render_planos(junto, color, {}, tmp, 1920, ancho=1080)
    (tmp / "lista.txt").write_text("".join(linea_concat(p) for p in partes))
    res = _leer(trabajo / "resumen.json")
    n = sum(p["cuadros"] for p in junto) / FPS
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "lista.txt"), "-ss", f"{t0:.4f}", "-t", f"{n:.4f}",
                    "-i", res["video"], "-map", "0:v", "-map", "1:a:0", "-c:v", "copy", "-af", f"afade=t=out:st={max(n - 0.2, 0):.3f}:d=0.2",
                    "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(salida)], check=True)
    return salida


def ajustar_a_palabras(palabras: list[dict], t0: float, t1: float) -> tuple[float, float]:
    """Entra justo antes de la primera palabra completa y sale con aire después de la última."""
    dentro = [w for w in palabras if w["inicio"] >= t0 - 0.35 and w["fin"] <= t1 + 0.35]
    if not dentro:
        raise SystemExit("En ese momento no habla nadie.")
    i = palabras.index(dentro[0])
    antes = palabras[i - 1]["fin"] if i else 0.0
    k = palabras.index(dentro[-1])
    luego = palabras[k + 1]["inicio"] if k + 1 < len(palabras) else dentro[-1]["fin"] + 1
    return max(dentro[0]["inicio"] - 0.08, (antes + dentro[0]["inicio"]) / 2, 0), min(dentro[-1]["fin"] + 0.45, (dentro[-1]["fin"] + luego) / 2 + 0.05)


def palabras_de(trabajo: Path, t0: float, t1: float) -> list[dict]:
    """Las palabras de un pedazo del episodio, ya corregidas y contadas desde su comienzo."""
    from .entrega import corregir
    ws = corregir(_leer(trabajo / "transcripcion.json")["palabras"], _leer(trabajo / "decisiones.json", {}).get("correcciones", {}))
    return [{**w, "texto": w["texto"].strip(), "inicio": w["inicio"] - t0, "fin": w["fin"] - t0}
            for w in ws if w["inicio"] >= t0 - 0.05 and w["fin"] <= t1 + 0.05]


def animar_reel(video: Path, palabras: list[dict], pedidos: list[dict], dur: float, marca: dict, fuentes: str) -> tuple[Path, list, list]:
    """Animaciones en la palabra exacta. Devuelve el video, los momentos en que los subtítulos se apartan y las capas."""
    from .. import animar
    d = video.with_name(video.stem + "_animaciones")
    d.mkdir(exist_ok=True)
    capas = animar.apoyar_detras(animar.plan(palabras, pedidos, dur), video, d)
    for c in capas:
        for x in c["avisos"]:
            print(f"  ojo, {c['tipo']}: {x}")
    listas = animar.capas(capas, marca, d, 1080, 1920, FPS, fuentes)
    out = animar.poner(video, listas, video.with_name(video.stem + "_animado.mp4"))
    return Path(out), [(c["inicio"], c["fin"]) for c in capas if c["zona"] in ("abajo", "centro")], capas


def subtitular(video: Path, palabras: list[dict], dur: float, estilo: dict, callar=(), salida: Path | None = None) -> Path:
    """Los subtítulos de la marca encima de un reel; se callan mientras una animación ya dice lo mismo."""
    from ..reels import subtitulos as st
    grupos, tanda = [], []
    tapada = lambda w: any(a - 0.05 <= (w["inicio"] + w["fin"]) / 2 < b - 0.1 for a, b in callar)
    for w in [*palabras, None]:
        if w is None or tapada(w):
            if tanda:
                tope = next((a for a, _ in sorted(callar) if a >= tanda[-1]["inicio"]), dur)
                grupos += st.agrupar(tanda, max_palabras=estilo.get("max_palabras", 3), duracion=min(tope, dur))
            tanda = []
        else:
            tanda.append(w)
    capa = st.renderizar_capa(grupos, estilo, 1080, 1920, FPS, dur, video.with_name(video.stem + "_subs.mov"))
    out = salida or video.with_name(video.stem + "_subtitulado.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(capa), "-filter_complex",
                    "[0:v][1:v]overlay=eof_action=pass:format=yuv420p10,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "h264_videotoolbox", "-b:v", "14M",
                    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    return out


BAJO_LA_VOZ = 16.0       # dB que la música queda por debajo de la voz mientras se habla


def musicalizar(video: Path, dur: float, cancion: str = "emotiva", sal: Path | None = None, efectos=None) -> Path:
    """Música suave debajo de la voz, que ya viene terminada y no se toca. cancion: un estilo propio o la ruta de una canción."""
    from ..sonido import musica, pista
    d = video.with_name(video.stem + "_musica")
    d.mkdir(exist_ok=True)
    wav = d / "musica.wav"
    if cancion in musica.TONALIDADES:
        musica.guardar_wav(musica.a_rms(musica.componer(dur, [{"desde": 0, "intensidad": .3}, {"desde": dur * .55, "intensidad": .5}], cancion), -20), wav)
    elif Path(cancion).expanduser().is_file():
        from ..sonido.sonorizar import _pista_a_medida
        wav = _pista_a_medida(Path(cancion).expanduser(), dur, wav)
    else:
        raise SystemExit(f"No encuentro la canción «{cancion}». Pon la ruta de un archivo o un estilo: {', '.join(musica.TONALIDADES)}.")
    voz_db, mus_db = _lufs(video), _lufs(wav)
    out = sal or video.with_name(video.stem + "_con_musica" + video.suffix)
    # la voz la baja unos 8,5 dB (por eso entra más alta) y en las pausas vuelve a subir; entra en 1,5 s para que no suene a golpe
    ent, mas, n = [], "", 2
    if efectos is not None:                      # ya vienen a su volumen, pensados para una voz a -14 LUFS
        musica.guardar_wav(efectos * 10 ** ((voz_db + 14) / 20), d / "efectos.wav")
        ent, mas, n = ["-i", str(d / "efectos.wav")], "[2:a]", 3
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(wav), *ent, "-filter_complex",
                    f"[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[v][k];"
                    f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={voz_db - BAJO_LA_VOZ + 8.5 - mus_db:.2f}dB,equalizer=f=2500:t=q:w=0.8:g=-3,"
                    f"afade=t=in:d=1.5:curve=qsin,afade=t=out:st={max(dur - 1.2, 0):.2f}:d=1.2[m];"
                    "[m][k]sidechaincompress=threshold=0.03:ratio=2:attack=80:release=900[b];"
                    f"[v][b]{mas}amix=inputs={n}:normalize=0:duration=first,alimiter=limit=0.8:level=false[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)], check=True)
    return out


def _lufs(ruta: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(ruta), "-map", "0:a:0", "-af", "aformat=channel_layouts=stereo,ebur128", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    return float(r.rsplit("I:", 1)[1].split("LUFS")[0])
