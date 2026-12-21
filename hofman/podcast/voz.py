"""El sonido del episodio: elige el mejor micrófono, arma una sola pista continua y la limpia."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio

SR = 48000
MARCO = 480               # 10 ms


def _db(x: np.ndarray) -> np.ndarray:
    n = len(x) // MARCO
    return 20 * np.log10(np.sqrt((x[: n * MARCO].reshape(n, MARCO) ** 2).mean(axis=1)) + 1e-7)


def calidad(x: np.ndarray) -> dict:
    """Voz contra ruido, cola de eco y saturación. x: mono 48 kHz."""
    d = _db(x)
    voz, ruido = np.percentile(d, 90), np.percentile(d, 8)
    # eco: qué tan rápido cae el sonido al terminar una sílaba fuerte (dB en 100 ms)
    fuerte = np.where((d[:-12] > voz - 3) & (d[2:-10] < d[:-12]))[0]
    cae = float(np.percentile(d[fuerte] - d[fuerte + 10], 85)) if len(fuerte) > 20 else 0.0
    return {"voz_db": round(float(voz), 1), "ruido_db": round(float(ruido), 1), "snr_db": round(float(voz - ruido), 1),
            "caida_db": round(cae, 1), "saturadas": int((np.abs(x) > 0.985).sum()),
            "nota": round(float(voz - ruido) + 0.6 * cae - (10 if (np.abs(x) > 0.985).mean() > 1e-4 else 0), 1)}


def _reloj(x: np.ndarray, ppm: float) -> np.ndarray:
    """Corrige la deriva del reloj del micrófono (interpolación cúbica)."""
    if abs(ppm) < 1:
        return x
    n = int(len(x) / (1 - ppm * 1e-6))
    out = np.empty(n, np.float32)
    for a in range(0, n, 1 << 20):
        t = np.arange(a, min(a + (1 << 20), n), dtype=np.float64) * (1 - ppm * 1e-6)
        i = np.clip(t.astype(np.int64), 1, len(x) - 3)
        f = (t - i).astype(np.float32)
        p0, p1, p2, p3 = x[i - 1], x[i], x[i + 1], x[i + 2]
        out[a:a + len(t)] = p1 + 0.5 * f * (p2 - p0 + f * (2 * p0 - 5 * p1 + 4 * p2 - p3 + f * (3 * (p1 - p2) + p3 - p0)))
    return out


def mezclar_canales(x: np.ndarray) -> tuple[np.ndarray, bool]:
    """Dos micrófonos en izquierda/derecha: baja 12 dB el que no habla (menos eco y ruido).
    Si los dos canales son iguales, se deja uno."""
    if x.shape[1] == 1:
        return x[:, 0], False
    a, b = x[:, 0], x[:, 1]
    if np.corrcoef(a[::7], b[::7])[0, 1] > 0.9:
        return (a + b) / 2, False
    da, db = _db(a), _db(b)
    k = np.ones(25) / 25
    dif = np.convolve(da - np.percentile(da, 90) - db + np.percentile(db, 90), k, "same")
    abre = 1 / (1 + np.exp(-dif / 2))             # 1 = habla el izquierdo
    piso = 10 ** (-12 / 20)
    t = np.arange(len(a)) / MARCO
    m = np.arange(len(abre)) + 0.5
    ga = np.interp(t, m, piso + (1 - piso) * np.minimum(1, 2 * abre)).astype(np.float32)
    gb = np.interp(t, m, piso + (1 - piso) * np.minimum(1, 2 * (1 - abre))).astype(np.float32)
    return a * ga + b * gb, True


def pista_de_camara(clips: list[dict], dur: float) -> tuple[np.ndarray, np.ndarray]:
    """Audio continuo de una cámara sobre el tiempo del bloque, y dónde hay sonido (por 10 ms)."""
    out = np.zeros(int(dur * SR) + SR, np.float32)
    hay = np.zeros(len(out) // MARCO + 1, bool)
    for f in clips:
        if not f["audio"]:
            continue
        x, _ = mezclar_canales(leer_audio(f["archivo"], SR))
        x = _reloj(np.ascontiguousarray(x), f["ppm"])
        i = int(round(f["pos"] * SR))
        if i < 0:
            x, i = x[-i:], 0
        x = x[: len(out) - i]
        out[i:i + len(x)] = x
        hay[i // MARCO: (i + len(x)) // MARCO] = True
    return out, hay


def elegir(clips: list[dict], dur: float) -> tuple[np.ndarray, dict]:
    """La mejor pista del bloque. Si se corta, se rellena con la segunda mejor, al mismo nivel."""
    cams = sorted({f["camara"] for f in clips if f["audio"]})
    pistas = {}
    for c in cams:
        x, hay = pista_de_camara([f for f in clips if f["camara"] == c], dur)
        cub = float(hay[: int(dur * 100)].mean())
        q = calidad(x[np.repeat(hay, MARCO)[: len(x)]]) if cub > 0.02 else None
        if q:
            pistas[c] = {"x": x, "hay": hay, "cubre": round(cub, 3), **q}
    if not pistas:
        raise SystemExit("Ninguna cámara del bloque tiene sonido.")
    orden = sorted(pistas, key=lambda c: -(pistas[c]["nota"] + 60 * min(pistas[c]["cubre"], 0.98)))
    mejor = pistas[orden[0]]
    x = mejor["x"].copy()
    huecos = []
    for c in orden[1:]:
        o = pistas[c]
        falta = ~mejor["hay"] & o["hay"]
        falta[int(dur * 100):] = False
        if falta.sum() < 5:
            continue
        g = 10 ** ((mejor["voz_db"] - o["voz_db"]) / 20)
        m = np.clip(np.convolve(np.repeat(falta, MARCO)[: len(x)].astype(np.float32), np.ones(960) / 960, "same"), 0, 1)
        x = x * (1 - m) + o["x"] * g * m
        mejor["hay"] = mejor["hay"] | falta
        d = np.diff(np.concatenate([[0], falta.astype(int), [0]]))
        huecos += [(round(a / 100, 2), round(b / 100, 2)) for a, b in zip(np.where(d > 0)[0], np.where(d < 0)[0])]
    inf = {"camara": orden[0], "rellenos": huecos,
           "micros": {int(c): {k: v for k, v in p.items() if k not in ("x", "hay")} for c, p in pistas.items()}}
    return x[: int(dur * SR)], inf


def igualar_voces(x: np.ndarray, quien: np.ndarray, paso: float = 0.1, tope: float = 8.0) -> tuple[np.ndarray, dict]:
    """Que todas las personas suenen al mismo volumen: una ganancia por persona, con transición suave."""
    d = _db(x)
    q = np.repeat(quien, int(round(paso * 100)))[: len(d)]
    q = np.concatenate([q, np.full(len(d) - len(q), -1)])
    niveles = {}
    for p in sorted(set(q[q >= 0])):
        v = d[q == p]
        v = v[v > np.percentile(d, 8) + 10]
        if len(v) > 300:
            niveles[int(p)] = float(np.percentile(v, 65))
    if len(niveles) < 2:
        return x, {}
    meta = max(niveles.values())
    gan = {p: float(np.clip(meta - n, 0, tope)) for p, n in niveles.items()}
    g, act = np.zeros(len(d)), 0.0
    for i, p in enumerate(q):                    # en silencio se mantiene la última ganancia
        act = gan.get(int(p), act)
        g[i] = act
    g = np.convolve(np.pad(g, 15, "edge"), np.ones(31) / 31, "valid")
    s = np.interp(np.arange(len(x)) / MARCO, np.arange(len(g)) + 0.5, 10 ** (g / 20)).astype(np.float32)
    return x * s, {k: round(v, 1) for k, v in gan.items()}


def _ffmpeg(x: np.ndarray, filtro: str) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", filtro,
                        "-ar", str(SR), "-f", "f32le", "-"], input=x.astype(np.float32).tobytes(),
                       capture_output=True, check=True)
    y = np.frombuffer(r.stdout, np.float32)
    return np.pad(y, (0, max(len(x) - len(y), 0)))[: len(x)].copy()


def limpiar(x: np.ndarray) -> tuple[np.ndarray, dict]:
    """Quita retumbe y ruido parejo, suaviza las eses y empareja la voz. Solo lo que haga falta:
    con un audio limpio casi no toca nada, para que no suene metálico."""
    q = calidad(x)
    nr = float(np.clip((62 - q["snr_db"]) * 0.45, 3, 14))
    # se normaliza antes para que los umbrales signifiquen lo mismo en cualquier grabación
    pre = -20 - q["voz_db"]
    nf = float(np.clip(q["ruido_db"] + pre, -80, -20))
    f = (f"volume={pre:.2f}dB,highpass=f=80:poles=2,afftdn=nr={nr:.1f}:nf={nf:.1f}:tn=1,"
         "equalizer=f=300:t=q:w=1.1:g=-1.5,equalizer=f=4200:t=q:w=1.0:g=1.5,deesser=i=0.25,"
         "acompressor=threshold=-24dB:ratio=2.5:attack=12:release=180:knee=6")
    y = _ffmpeg(x, f)
    d = calidad(y)
    return y, {"antes": q, "despues": d, "reduccion_db": round(nr, 1)}


def nivelar(x: np.ndarray, lufs: float = -14.0, pico: float = -2.5) -> tuple[np.ndarray, dict]:
    """Volumen final parejo: ganancia fija medida + limitador de picos (sin bombeo)."""
    m = medir(x)
    y = x
    for _ in range(2):
        y = _ffmpeg(y, f"volume={lufs - m['lufs']:.2f}dB,alimiter=limit={10 ** (pico / 20):.4f}:attack=4:release=60:level=0:latency=1")
        m = medir(y)
        if abs(m["lufs"] - lufs) < 0.4:
            break
    return y, m


def medir(x: np.ndarray) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af",
                        "ebur128=peak=true", "-f", "null", "-"], input=x.astype(np.float32).tobytes(), capture_output=True)
    t = r.stderr.decode(errors="ignore").rsplit("Summary", 1)[-1]
    num = lambda k: float(re.search(k + r":\s*(-?[\d.]+|-inf)", t).group(1).replace("-inf", "-99"))
    return {"lufs": num("I"), "lra": num("LRA"), "pico": num("Peak")}


def escribir(x: np.ndarray, ruta: Path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(1 if x.ndim == 1 else x.shape[1]), "-i", "-",
                    "-c:a", "pcm_s24le", str(ruta)], input=x.astype(np.float32).tobytes(), check=True)


def cortar(x: np.ndarray, tramos: list[tuple[float, float]], fundido_ms: float = 14) -> np.ndarray:
    """Une los tramos con un cruce corto en cada corte: sin clics y sin cambiar la duración."""
    n = int(SR * fundido_ms / 1000)
    sale = 0.5 * (1 + np.cos(np.linspace(0, np.pi, n, dtype=np.float32)))
    partes = []
    for k, (a, b) in enumerate(tramos):
        i, j = int(round(a * SR)), int(round(b * SR))
        s = np.zeros(j - i, np.float32)
        y = x[max(i, 0): j]
        s[: len(y)] = y
        if k and len(s) > n:                    # cola del tramo anterior bajo el comienzo de este
            f = int(round(tramos[k - 1][1] * SR))
            cola = x[f: f + n]
            if abs(a - tramos[k - 1][1]) > 1e-6 and len(cola) == n:
                s[:n] = s[:n] * (1 - sale) + cola * sale
        partes.append(s)
    return np.concatenate(partes) if partes else np.zeros(0, np.float32)
