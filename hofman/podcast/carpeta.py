"""De una carpeta llena de videos a una sola línea de tiempo.

1. Sondea todos los archivos, aparta duplicados, otras fechas y lo que está solo en la nube.
2. Reconoce cada cámara (modelo + numeración de los archivos).
3. Ubica cada video en un tiempo común: el reloj da la posición aproximada y el audio la exacta.
   Una cámara puede haberse cortado en varios archivos; da igual.
4. Corrige la deriva (dos cámaras nunca cuentan el tiempo exactamente igual en 30 minutos).
5. Separa los bloques de podcast de las tomas sueltas.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio
from ..medios import sondear
from .sincronizar import SR_ENV, SR_FINO, _correlacion, _envolvente

EXT = {".mov", ".mp4", ".m4v", ".mxf", ".mkv", ".webm", ".mts", ".m2ts", ".avi"}
# lo que se ve en la carpeta y no entra: se avisa con su motivo, nunca en silencio
OTROS = ({e: "es solo audio: el episodio todavía no usa grabadoras aparte" for e in
          (".wav", ".mp3", ".m4a", ".aac", ".aif", ".aiff", ".flac", ".ogg", ".opus")}
         | {e: "video RAW: conviértelo antes a ProRes o HEVC" for e in (".braw", ".r3d", ".ari", ".crm")}
         | {e: "video de 360°: expórtalo antes a un plano normal" for e in (".360", ".insv")}
         | {e: "formato de video que Hofman no lee: conviértelo a .mov o .mp4" for e in (".wmv", ".flv", ".mpg", ".mpeg", ".3gp", ".vob")}
         | {".lrv": "copia liviana de la cámara: se usa el original"})
LARGO_MIN = 60.0          # un video más corto es una toma suelta, salvo que caiga dentro de un bloque
BLOQUE_MIN = 120.0
CONFIANZA = 1.15          # picos por debajo de esto no se creen
CONF_SIN_RELOJ = 1.6      # sin el reloj de guía se exige más, y además que la onda lo confirme
RELOJ_MAX = 1200.0        # cuánto puede estar corrido el reloj de una cámara (s)


def en_la_nube(p: Path) -> bool:
    """Archivo de iCloud que no está descargado: leerlo lo bajaría entero."""
    st = os.stat(p)
    return st.st_blocks == 0 and st.st_size > 0


def _fecha(d: dict) -> float | None:
    tags = {k.lower(): v for k, v in d["format"].get("tags", {}).items()}
    for k in ("com.apple.quicktime.creationdate", "creation_time"):
        if tags.get(k):
            t = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", tags[k].replace("Z", "+00:00"))
            try:
                return datetime.fromisoformat(t).timestamp()
            except ValueError:
                continue
    return None


def dimensiones(v: dict) -> tuple[int, int]:
    """Ancho y alto como SE VE: ffmpeg endereza solo los videos girados, y la ficha debe decir lo mismo."""
    giro = next((abs(int(float(s["rotation"]))) for s in v.get("side_data_list", []) if "rotation" in s), 0)
    w, h = int(v["width"]), int(v["height"])
    return (h, w) if giro % 180 == 90 else (w, h)


def _gopro(nombre: str) -> tuple[int, int] | None:
    """(número de grabación, capítulo): GoPro parte una toma larga en GH010123, GH020123…"""
    if m := re.fullmatch(r"G[HXL](\d\d)(\d{4})", nombre.upper()):
        return int(m.group(2)), int(m.group(1))
    if m := re.fullmatch(r"(?:GOPR|GP(\d\d))(\d{4})", nombre.upper()):
        return int(m.group(2)), int(m.group(1) or 0)
    return None


def ficha(p: Path) -> dict | None:
    try:
        d = sondear(p)
    except Exception:
        return None
    v = next((s for s in d["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        return None
    a, _, b = v.get("avg_frame_rate", "0/1").partition("/")
    tags = {k.lower(): x for k, x in d["format"].get("tags", {}).items()}
    m = re.match(r"^(.*?)(\d{3,})(?!.*\d{3,})", p.stem)
    ancho, alto = dimensiones(v)
    gp = _gopro(p.stem)
    return {
        "archivo": str(p), "nombre": p.name, "bytes": int(d["format"]["size"]),
        "duracion": float(d["format"].get("duration", 0)), "reloj": _fecha(d),
        "ancho": ancho, "alto": alto, "fps": float(a) / float(b or 1) if float(b or 1) else 0,
        "transferencia": v.get("color_transfer"),
        "audio": any(s["codec_type"] == "audio" for s in d["streams"]),
        "modelo": tags.get("com.apple.quicktime.model") or ("DJI" if p.name.upper().startswith("DJI") else "GoPro" if gp else "?"),
        "prefijo": "GOPRO" if gp else re.sub(r"[\d_\- ]+", "", p.stem.split("_")[0]).upper(),
        "numero": gp[0] if gp else int(m.group(2)) if m else 0, **({"capitulo": gp[1]} if gp else {}),
        "editado": bool(re.match(r"IMG_E\d", p.name)),
    }


def _huella(p: str) -> str:
    n = os.path.getsize(p)
    h = hashlib.md5(str(n).encode())
    with open(p, "rb") as f:
        for q in (0, n // 2, max(n - 65536, 0)):
            f.seek(q)
            h.update(f.read(65536))
    return h.hexdigest()


def _pisan(f: dict, g: dict) -> float:
    """Segundos que se pisan dos videos según su reloj (0 si alguno no lo trae)."""
    if None in (f["reloj"], g["reloj"]):
        return 0.0
    return min(f["reloj"] + f["duracion"], g["reloj"] + g["duracion"]) - max(f["reloj"], g["reloj"])


def _familias(fichas: list[dict], salto: int = 700) -> list[list[dict]]:
    """Videos con el mismo modelo, el mismo nombre y numeración seguida: PARECEN de la misma cámara."""
    grupos: dict = {}
    for f in fichas:
        grupos.setdefault((f["modelo"], f["prefijo"]), []).append(f)
    out = []
    for clave in sorted(grupos):
        fs = sorted(grupos[clave], key=lambda f: (f["numero"], f.get("capitulo", 0)))
        dji = clave[1] == "DJI"          # los DJI llevan la fecha en el nombre: su número no separa cámaras
        out.append([])
        for f in fs:
            if out[-1] and not dji and f["numero"] - out[-1][-1]["numero"] > salto:
                out.append([])
            out[-1].append(f)
    return out


def _capitulos(fichas: list[dict]) -> None:
    """Los capítulos de una toma GoPro pueden llevar todos la hora del primero: cada uno empieza donde acaba el anterior."""
    tomas: dict = {}
    for f in fichas:
        if "capitulo" in f and f["reloj"] is not None:
            tomas.setdefault((str(Path(f["archivo"]).parent), f["numero"]), []).append(f)
    for fs in tomas.values():
        fs.sort(key=lambda f: f["capitulo"])
        for a, b in zip(fs, fs[1:]):
            if b["reloj"] < a["reloj"] + a["duracion"] - 2.5:
                b["reloj"] = a["reloj"] + a["duracion"]


def camaras(fichas: list[dict], salto: int = 700) -> None:
    """Pone f["camara"]: mismo modelo y nombre, y numeración seguida. Dos videos que se pisan en el
    tiempo no pueden ser de la misma cámara, ni dos con el mismo nombre en carpetas distintas."""
    n = 0
    for fam in _familias(fichas, salto):
        cams: list[list[dict]] = []
        for f in fam:
            carpeta = Path(f["archivo"]).parent
            libres = [c for c in cams if not any(_pisan(f, g) > 2.5 or f["nombre"] == g["nombre"] for g in c)]
            if libres:       # si caben varias: la de su carpeta y, entre esas, la de número más cercano
                c = min(libres, key=lambda c: (Path(c[-1]["archivo"]).parent != carpeta, abs(f["numero"] - c[-1]["numero"])))
                c.append(f)
            else:
                cams.append([f])
        for c in cams:
            for f in c:
                f["camara"] = n
            n += 1


def _miniatura(p: str, t: float) -> np.ndarray | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", p, "-map", "0:v:0", "-frames:v", "1",
                        "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).astype(float) if len(r.stdout) == 64 * 36 else None


def _misma_toma(f: dict, g: dict, env=None) -> bool:
    """¿Son la misma grabación (copia exportada, comprimida o recortada)? Lo dice la IMAGEN en los mismos instantes:
    dos cámaras del mismo set oyen lo mismo, pero no ven lo mismo."""
    d = 0.0                                          # tiempo de f donde empieza g
    if abs(f["duracion"] - g["duracion"]) > 1:       # recortada: el audio dice desde dónde
        ef, eg = (env(f), env(g)) if env else (None, None)
        if ef is None or eg is None:
            return False
        d, c = grueso(ef, eg, None, 0)
        if c < CONFIANZA:
            return False
    a, b = max(d, 0.0), min(f["duracion"], d + g["duracion"])
    if b - a < 1:
        return False
    parecidos = []
    for t in np.linspace(a, b, 7)[1:-1]:
        x, y = _miniatura(f["archivo"], t), _miniatura(g["archivo"], t - d)
        if x is not None and y is not None and min(x.std(), y.std()) > 2:      # un cuadro liso no prueba nada
            parecidos.append(np.corrcoef(x, y)[0, 1])
    return len(parecidos) >= 2 and float(np.median(parecidos)) > 0.97


def _quitar_duplicados(fs: list[dict], env=None) -> list[dict]:
    fuera, vistas = [], {}
    for f in sorted(fs, key=lambda f: (f["editado"], len(f["nombre"]))):
        h = _huella(f["archivo"])
        if h in vistas:
            f["motivo"] = f"copia de {vistas[h]}"
            fuera.append(f)
        else:
            vistas[h] = f["nombre"]
    quedan = [f for f in fs if f not in fuera]
    # parecen de la misma cámara y se pisan en el tiempo: o es otra versión de la misma toma (se quita),
    # o son dos cámaras iguales (se quedan las dos). El nombre no alcanza para saberlo: decide el contenido.
    # de dos versiones se queda el original: no editado, más pesado
    for fam in _familias(quedan):
        buenos: list[dict] = []
        for f in sorted(fam, key=lambda f: (f["editado"], -f["bytes"])):
            choca = next((g for g in buenos if _pisan(f, g) > 2.5 and
                          ((f["editado"] and f["numero"] == g["numero"]) or _misma_toma(g, f, env))), None)
            if choca:
                f["motivo"] = f"otra versión de {choca['nombre']}"
                fuera.append(f)
            else:
                buenos.append(f)
    return fuera


def _otra_fecha(fs: list[dict]) -> tuple[list[dict], list[dict]]:
    """(de otro día, por confirmar). Una cámara que también grabó el día del episodio tiene el reloj bien: lo suyo de
    otra fecha se aparta. Si TODO lo de una cámara es de otra fecha, puede tener mal la hora: decide el audio."""
    con = sorted((f for f in fs if f["reloj"]), key=lambda f: f["reloj"])
    if not con:
        return [], []
    grupos = [[con[0]]]
    for f in con[1:]:
        if f["reloj"] - grupos[-1][-1]["reloj"] > 6 * 3600:
            grupos.append([])
        grupos[-1].append(f)
    mejor = max(grupos, key=lambda g: sum(f["duracion"] for f in g))
    lejos = [f for g in grupos if g is not mejor for f in g]
    for f in lejos:
        f["motivo"] = "grabado otro día"
    del_dia = {f["camara"] for f in mejor}
    duda = [f for f in lejos if f["camara"] not in del_dia and f["audio"] and f["duracion"] >= LARGO_MIN]
    return [f for f in lejos if not any(f is x for x in duda)], duda


def grueso(ea, eb, esperado: float | None, margen: float) -> tuple[float, float]:
    """(posición de b en el tiempo de a, confianza) con las envolventes a 10 ms."""
    c = _correlacion(ea, eb)
    lags = np.arange(-(len(eb) - 1), len(ea))
    ok = np.ones(len(lags), bool) if esperado is None else np.abs(lags / 100 - esperado) <= margen
    if not ok.any():
        return 0.0, 0.0
    # normalizar por cuánto se pisan, para no castigar los solapes parciales
    pisan = np.minimum(len(ea), lags + len(eb)) - np.maximum(0, lags)
    c = np.where(ok & (pisan > 500), c / np.sqrt(np.maximum(pisan, 500)), -np.inf)
    v = c[np.isfinite(c)]
    if len(v) < 10:
        return 0.0, 0.0
    i = int(np.argmax(c))
    return lags[i] / 100, float(c[i] / (6 * np.std(v) + 1e-9))


def _phat(a: np.ndarray, b: np.ndarray, max_lag: int) -> tuple[float, float]:
    """Retraso de b respecto a a (muestras) y nitidez del pico, blanqueando el espectro (100-4000 Hz)."""
    t = 1 << (len(a) + len(b)).bit_length()
    X = np.fft.rfft(b, t) * np.conj(np.fft.rfft(a, t))
    fr = np.fft.rfftfreq(t, 1 / SR_FINO)
    X = np.where((fr > 100) & (fr < 4000), X / (np.abs(X) + 1e-9), 0)
    c = np.fft.irfft(X, t)
    c = np.concatenate([c[-max_lag:], c[: max_lag + 1]])
    i = int(np.argmax(np.abs(c)))
    return i - max_lag, float(abs(c[i]) / (np.std(c) + 1e-12))


def fino(a: str, b: str, pos: float, dur_a: float, dur_b: float, puntos: int = 7) -> dict:
    """Afina `pos` (tiempo de a donde empieza b) en varios momentos: precisión y deriva."""
    ini, fin = max(pos, 0) + 1, min(dur_a, pos + dur_b) - 1
    vent = min(12.0, fin - ini)
    if vent < 3:
        return {"pos": pos, "ppm": 0.0, "medidas": 0, "error_ms": None}
    centros = np.linspace(ini, fin - vent, puntos if fin - ini > 60 else 2)
    ts, ds = [], []
    for t in centros:
        x = leer_audio(a, SR_FINO, 1, desde=t, duracion=vent)[:, 0]
        y = leer_audio(b, SR_FINO, 1, desde=t - pos, duracion=vent)[:, 0]
        n = min(len(x), len(y))
        if n < SR_FINO * 2:
            continue
        lag, nit = _phat(x[:n], y[:n], int(0.35 * SR_FINO))
        if nit > 9:
            ts.append(t + vent / 2)
            ds.append(-lag / SR_FINO)      # corrección de pos en ese momento
    if not ts:
        return {"pos": pos, "ppm": 0.0, "medidas": 0, "error_ms": None}
    ts, ds = np.array(ts), np.array(ds)
    pend, orden = 0.0, float(np.median(ds))
    if len(ts) >= 4 and ts[-1] - ts[0] > 120:   # Theil-Sen: aguanta medidas malas
        i, j = np.triu_indices(len(ts), 1)
        pend = float(np.median((ds[j] - ds[i]) / (ts[j] - ts[i])))
        if abs(pend) > 3e-4:
            pend = 0.0
        orden = float(np.median(ds - pend * ts))
    err = float(np.median(np.abs(ds - (orden + pend * ts))) * 1000)
    # t_a = pos + d(t_a) + t_b  ->  pos corregida en el inicio de b, y deriva en partes por millón
    pos2 = (pos + orden) / (1 - pend)
    return {"pos": pos2, "ppm": pend * 1e6, "medidas": len(ts), "error_ms": round(err, 1)}


def _sin_reloj(fs: list[dict], envs: list, aristas: list[dict], avisar=print) -> list[dict]:
    """Cámaras que no encajaron cerca de donde dice su reloj: puede estar en otra zona horaria o sin fecha.
    Se busca en todo el audio, sin guía, y solo se cree si la onda real lo confirma."""
    mejor: dict = {}
    for a in aristas:
        k = frozenset((fs[a["i"]]["camara"], fs[a["j"]]["camara"]))
        mejor[k] = max(mejor.get(k, 0), a["conf"])
    por: dict = {}
    for i, f in enumerate(fs):
        for j in range(i + 1, len(fs)):
            g = fs[j]
            k = frozenset((f["camara"], g["camara"]))
            if (len(k) == 2 and mejor.get(k, 0) < CONF_SIN_RELOJ and envs[i] is not None and envs[j] is not None
                    and None not in (f["reloj"], g["reloj"]) and min(f["duracion"], g["duracion"]) >= LARGO_MIN):
                por.setdefault(k, []).append((i, j))
    for k, pares in por.items():
        nuevas = []
        for i, j in pares:
            pos, c = grueso(envs[i], envs[j], None, 0)
            if c < max(CONF_SIN_RELOJ, 1.2 * mejor.get(k, 0)):
                continue
            r = fino(fs[i]["archivo"], fs[j]["archivo"], pos, fs[i]["duracion"], fs[j]["duracion"])
            if r["medidas"] >= 2 and r["error_ms"] <= 25:
                nuevas.append({"i": i, "j": j, "conf": c, "esp": fs[j]["reloj"] - fs[i]["reloj"], **r})
        if nuevas:
            a = max(nuevas, key=lambda a: a["conf"])
            avisar(f"  ⚠ el reloj de {fs[a['j']]['nombre']} está corrido {(a['pos'] - a['esp']) / 60:+.1f} min frente a "
                   f"{fs[a['i']]['nombre']}: ubicado por el audio")
            aristas = [x for x in aristas if frozenset((fs[x["i"]]["camara"], fs[x["j"]]["camara"])) != k] + nuevas
    return aristas


def ubicar(fs: list[dict], envs: list, avisar=print) -> list[dict]:
    """Pone f["pos"] (tiempo global del primer cuadro), f["ppm"] y f["sincronia"]."""
    t0 = min((f["reloj"] for f in fs if f["reloj"]), default=0)
    pares = []
    for i, f in enumerate(fs):
        for j in range(i + 1, len(fs)):
            g = fs[j]
            if f["camara"] == g["camara"] or envs[i] is None or envs[j] is None:
                continue
            esp = None if None in (f["reloj"], g["reloj"]) else g["reloj"] - f["reloj"]
            if esp is not None and (esp > f["duracion"] + RELOJ_MAX or -esp > g["duracion"] + RELOJ_MAX):
                continue
            if min(f["duracion"], g["duracion"]) < 8:
                continue
            pares.append((i, j, esp))

    def uno(p):
        i, j, esp = p
        corto = min(fs[i]["duracion"], fs[j]["duracion"]) < LARGO_MIN
        pos, c = grueso(envs[i], envs[j], esp, 60 if corto else RELOJ_MAX)
        return {"i": i, "j": j, "pos": pos, "conf": c, "esp": esp}

    with ThreadPoolExecutor(4) as ex:
        aristas = [a for a in ex.map(uno, pares) if a["conf"] >= CONFIANZA]
    aristas = _sin_reloj(fs, envs, aristas, avisar)
    # el reloj de cada par de cámaras está corrido siempre lo mismo: descarta picos que lo contradicen
    por_cams: dict = {}
    for a in aristas:
        if a["esp"] is not None:
            por_cams.setdefault((fs[a["i"]]["camara"], fs[a["j"]]["camara"]), []).append(a)
    for lista in por_cams.values():
        ref = max(lista, key=lambda a: a["conf"])
        for a in lista:
            a["mala"] = abs((a["pos"] - a["esp"]) - (ref["pos"] - ref["esp"])) > 4
    aristas = sorted((a for a in aristas if not a.get("mala")), key=lambda a: -a["conf"])

    padre = list(range(len(fs)))
    comp = [[k] for k in range(len(fs))]
    for f in fs:
        f.update(pos=0.0, ppm=0.0, sincronia="reloj", confianza=0.0, error_ms=None)

    def raiz(k):
        while padre[k] != k:
            k = padre[k]
        return k

    usadas = []
    for a in aristas:
        i, j = a["i"], a["j"]
        ri, rj = raiz(i), raiz(j)
        if ri == rj:
            continue
        if "medidas" not in a:
            a.update(fino(fs[i]["archivo"], fs[j]["archivo"], a["pos"], fs[i]["duracion"], fs[j]["duracion"]))
        # colgar la componente chica de la grande
        if len(comp[ri]) >= len(comp[rj]):
            mueve, fijo, delta = rj, ri, fs[i]["pos"] + a["pos"] - fs[j]["pos"]
            ppm, quien = a["ppm"], j
        else:
            mueve, fijo, delta = ri, rj, fs[j]["pos"] - a["pos"] - fs[i]["pos"]
            ppm, quien = -a["ppm"], i
        for k in comp[mueve]:
            fs[k]["pos"] += delta
        if comp[mueve] == [quien]:
            fs[quien]["ppm"] = ppm + fs[i if quien == j else j]["ppm"]
        comp[fijo] += comp[mueve]
        padre[mueve] = fijo
        for k in (i, j):
            fs[k]["sincronia"] = "audio"
            fs[k]["confianza"] = round(max(fs[k]["confianza"], a["conf"]), 2)
            if a["error_ms"] is not None:
                fs[k]["error_ms"] = a["error_ms"]
        usadas.append(a)
    # componentes sueltas: por reloj, corregido con lo aprendido de cada cámara
    raices = sorted({raiz(k) for k in range(len(fs))}, key=lambda r: -sum(fs[k]["duracion"] for k in comp[r]))
    corr: dict = {}
    for r in raices:
        ks = [k for k in comp[r] if fs[k]["reloj"]]
        difs = [fs[k]["reloj"] - t0 + corr.get(fs[k]["camara"], 0.0) - fs[k]["pos"] for k in ks]
        d = float(np.median(difs)) if difs else 0.0
        for k in comp[r]:
            fs[k]["pos"] += d
        for k in ks:
            corr.setdefault(fs[k]["camara"], fs[k]["pos"] - (fs[k]["reloj"] - t0))
    base = min(f["pos"] for f in fs)
    for f in fs:
        f["pos"] = round(f["pos"] - base, 4)
    return usadas


def t_video(f: dict, T: float) -> float:
    """Tiempo global -> tiempo dentro del archivo, con la deriva corregida."""
    return (T - f["pos"]) * (1 - f["ppm"] * 1e-6)


def fin_de(f: dict) -> float:
    return f["pos"] + f["duracion"]


def bloques(fs: list[dict]) -> tuple[list[dict], list[dict]]:
    largos = sorted((f for f in fs if f["duracion"] >= LARGO_MIN and f["audio"]), key=lambda f: f["pos"])
    bl = []
    for f in largos:
        if bl and f["pos"] < bl[-1]["fin"] + 2:
            bl[-1]["clips"].append(f)
            bl[-1]["fin"] = max(bl[-1]["fin"], fin_de(f))
        else:
            bl.append({"inicio": f["pos"], "fin": fin_de(f), "clips": [f]})
    bl = [b for b in bl if b["fin"] - b["inicio"] >= BLOQUE_MIN]
    dentro = {id(f) for b in bl for f in b["clips"]}
    # tomas cortas que caen dentro de un bloque y sincronizan por audio también sirven
    for f in fs:
        if id(f) not in dentro and f["sincronia"] == "audio":
            b = next((b for b in bl if f["pos"] >= b["inicio"] - 1 and fin_de(f) <= b["fin"] + 1), None)
            if b:
                b["clips"].append(f)
                dentro.add(id(f))
    return bl, [f for f in fs if id(f) not in dentro]


def leer(carpeta: Path | list[Path], trabajo: Path, avisar=print) -> dict:
    trabajo.mkdir(parents=True, exist_ok=True)
    rutas = sorted(p for p in Path(carpeta).rglob("*") if p.suffix.lower() in EXT and not p.name.startswith("._")) \
        if not isinstance(carpeta, (list, tuple)) else [Path(p) for p in carpeta]
    fuera = [{"archivo": str(p), "nombre": p.name, "duracion": 0, "motivo": "está solo en iCloud (sin descargar)"}
             for p in rutas if en_la_nube(p)]
    if not isinstance(carpeta, (list, tuple)):
        fuera += [{"archivo": str(p), "nombre": p.name, "duracion": 0, "motivo": OTROS[p.suffix.lower()]}
                  for p in sorted(Path(carpeta).rglob("*")) if p.suffix.lower() in OTROS and not p.name.startswith("._")]
    with ThreadPoolExecutor(8) as ex:
        fs = list(ex.map(ficha, [p for p in rutas if not en_la_nube(p)]))
    malos = [p for p, f in zip([p for p in rutas if not en_la_nube(p)], fs) if f is None]
    fuera += [{"archivo": str(p), "nombre": p.name, "duracion": 0, "motivo": "no se puede leer"} for p in malos]
    fs = [f for f in fs if f]
    _capitulos(fs)
    cache = trabajo / "envolventes"
    cache.mkdir(exist_ok=True)

    def env(f):
        if not f["audio"]:
            return None
        c = cache / f"{_huella(f['archivo'])}.npy"
        if c.exists():
            try:
                return np.load(c)
            except (ValueError, EOFError, OSError):      # quedó a medias en una corrida interrumpida
                pass
        e = _envolvente(leer_audio(f["archivo"], SR_ENV, 1))
        med = c.with_name(f".{os.getpid()}_{c.name}")
        np.save(med, e)
        med.replace(c)
        return e

    camaras(fs)
    lejos, duda = _otra_fecha(fs)
    fuera += lejos
    fs = [f for f in fs if f not in lejos]
    x = _quitar_duplicados(fs, env)
    fuera += x
    fs = [f for f in fs if f not in x]
    if not fs:
        raise SystemExit("No quedó ningún video utilizable en la carpeta.")
    camaras(fs)
    vistos = {}                                  # dos «C0001.MP4» de tarjetas distintas: cada uno con su nombre propio
    for f in fs:
        k = vistos[f["nombre"]] = vistos.get(f["nombre"], 0) + 1
        if k > 1:
            f["nombre"] = f"{Path(f['nombre']).stem} ({k}){Path(f['nombre']).suffix}"

    with ThreadPoolExecutor(4) as ex:
        envs = list(ex.map(env, fs))
    usadas = ubicar(fs, envs, avisar)
    if duda := [f for f in fs if any(f is x for x in duda)]:
        # de otra fecha: solo se quedan si su audio los une con lo del día del episodio
        unidos = {i for i, f in enumerate(fs) if not any(f is x for x in duda)}
        while mas := {k for a in usadas for k in (a["i"], a["j"]) if {a["i"], a["j"]} & unidos} - unidos:
            unidos |= mas
        fuera += [f for i, f in enumerate(fs) if i not in unidos]
        fs = [f for i, f in enumerate(fs) if i in unidos]
        base = min(f["pos"] for f in fs)
        for f in fs:
            f.pop("motivo", None)
            f["pos"] = round(f["pos"] - base, 4)
    bl, sueltas = bloques(fs)
    r = {"bloques": bl, "sueltas": sueltas, "descartados": fuera}
    (trabajo / "carpeta.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r


def resumen_texto(r: dict) -> str:
    L = []
    for i, b in enumerate(r["bloques"], 1):
        L.append(f"Bloque {i}: {(b['fin'] - b['inicio']) / 60:.1f} min")
        for f in sorted(b["clips"], key=lambda f: (f["camara"], f["pos"])):
            err = f", ±{f['error_ms']} ms" if f["error_ms"] is not None else ""
            L.append(f"   cámara {f['camara'] + 1} · {f['nombre']} · entra en {f['pos'] - b['inicio']:.2f} s · "
                     f"{f['duracion'] / 60:.1f} min · por {f['sincronia']} (conf {f['confianza']}{err}, {f['ppm']:+.0f} ppm)")
    L.append(f"Tomas sueltas: {len(r['sueltas'])}")
    L.append(f"Descartados: {len(r['descartados'])}")
    for f in r["descartados"]:
        L.append(f"   {f['nombre']}: {f['motivo']}")
    return "\n".join(L)
