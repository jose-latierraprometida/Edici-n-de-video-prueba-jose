"""Canción que pone Jose: dónde están los pulsos y qué pedazo usar.

  analizar(ruta)                tempo, pulsos, primeros tiempos de compás y secciones de energía
  mejor_parte(ruta, dur, modo)  desde qué segundo entrar (siempre en un «uno») y dónde acaba musicalmente
  preparar(ruta, dur)           ese pedazo, con entrada y salida cortas, listo para mezclar

No cambia la velocidad de la canción. Todo con numpy, sin modelos.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio
from ..medios import requiere
from .musica import guardar_wav
from .sintesis import SR

SRA, SALTO, N = 22050, 256, 1024        # análisis: un valor cada 11,6 ms
FPS = SRA / SALTO
ANTES = 0.02            # se entra 20 ms antes del golpe para no morderle el ataque
MODOS = {"fuerte": "la parte con más energía", "crece": "empieza contenida y termina arriba", "suave": "la parte más tranquila y pareja"}


def _espectro(x: np.ndarray) -> np.ndarray:
    """Magnitud (cuadros, 40 bandas) en escala parecida al oído. Por trozos, para canciones largas."""
    x = np.pad(x, (N // 2, N))
    n = (len(x) - N) // SALTO
    f = np.fft.rfftfreq(N, 1 / SRA)
    bordes = np.geomspace(35, 10000, 41)
    banda = np.searchsorted(bordes, f, side="right") - 1
    filtro = np.zeros((len(f), 40), np.float32)
    ok = (banda >= 0) & (banda < 40)
    filtro[np.flatnonzero(ok), banda[ok]] = 1
    for b in np.flatnonzero(filtro.sum(0) == 0):        # bandas graves más angostas que un bin: toman el más cercano
        filtro[np.abs(f - np.sqrt(bordes[b] * bordes[b + 1])).argmin(), b] = 1
    v, out = np.hanning(N).astype(np.float32), []
    for i in range(0, n, 4096):
        idx = np.arange(i, min(i + 4096, n))[:, None] * SALTO + np.arange(N)
        out.append(np.sqrt((np.abs(np.fft.rfft(x[idx] * v, axis=1)) ** 2).astype(np.float32) @ filtro))
    return np.concatenate(out) if out else np.zeros((0, 40), np.float32)


def _ataques(E: np.ndarray, bandas=slice(None)) -> np.ndarray:
    """Cuánto sube la energía en cada instante, sin la tendencia lenta."""
    L = np.log1p(1000 * E / (E.max() + 1e-9))[:, bandas]
    o = np.maximum(np.diff(L, axis=0, prepend=L[:1]), 0).mean(1)
    k = int(FPS) | 1
    o = np.maximum(o - np.convolve(np.pad(o, k // 2, mode="edge"), np.ones(k) / k, "valid"), 0)
    return o / (o.std() + 0.01)     # el 0,01: en un colchón sin golpes no se infla el ruido


def _tempo(o: np.ndarray) -> tuple[float, float]:
    """(bpm, claridad 0-1). La claridad es cuánto se repite el patrón a ese paso."""
    fuerza = min(float(o.std()) / 0.6, 1)       # sin ataques de verdad no hay pulso, aunque algo se repita
    n = 1 << int(np.ceil(np.log2(2 * len(o))))
    F = np.fft.rfft(o - o.mean(), n)
    ac = np.fft.irfft(np.abs(F) ** 2, n)[:len(o)]
    ac = ac / (ac[0] + 1e-9) * len(o) / np.maximum(len(o) - np.arange(len(o)), len(o) / 4)
    bpms = np.arange(55, 200, 0.25)
    lag = 60 / bpms * FPS
    if len(o) < lag.max() * 4.2:
        return 0.0, 0.0
    leer = lambda l: np.interp(l, np.arange(len(ac)), ac)
    s = leer(lag) + 0.5 * leer(2 * lag) + 0.5 * leer(4 * lag)
    s *= np.exp(-0.5 * (np.log2(bpms / 115) / 0.75) ** 2)       # ante la duda (60 o 120), lo que uno marcaría con el pie
    i = int(s.argmax())
    return float(bpms[i]), float(np.clip(max(leer(lag[i]), leer(4 * lag[i])) * fuerza, 0, 1))


def _pulsos(o: np.ndarray, bpm: float) -> np.ndarray:
    """Pulsos por programación dinámica (Ellis): caen en los ataques y casi a paso constante; siguen a una banda en vivo."""
    paso = 60 / bpm * FPS
    k = np.arange(-int(paso / 4), int(paso / 4) + 1)
    s = np.convolve(o, np.exp(-0.5 * (k / (paso / 32 + 0.5)) ** 2), "same")
    atras = np.arange(int(round(paso / 2)), int(round(paso * 2)) + 1)
    pena = -100 * np.log(atras / paso) ** 2
    total, previo = s.copy(), np.full(len(s), -1)
    for i in range(atras[0], len(s)):
        a = atras[:np.searchsorted(atras, i, side="right")]
        c = total[i - a] + pena[:len(a)]
        j = int(c.argmax())
        if c[j] > 0:
            total[i], previo[i] = s[i] + c[j], i - a[j]
    cola = max(len(s) - int(paso * 1.5), 0)
    b = [cola + int(total[cola:].argmax())]
    while previo[b[-1]] >= 0:
        b.append(int(previo[b[-1]]))
    b = np.array(b[::-1], float)
    # afinar entre cuadros: el tope de cada ataque con una parábola
    for i, p in enumerate(b.astype(int)):
        if 0 < p < len(s) - 1 and (d := s[p - 1] - 2 * s[p] + s[p + 1]) < 0:
            b[i] = p + np.clip(0.5 * (s[p - 1] - s[p + 1]) / d, -0.5, 0.5)
    return b / FPS


def _alinear(x: np.ndarray, pulsos: np.ndarray) -> np.ndarray:
    """El análisis ve el golpe unos ms corrido por el tamaño de la ventana: mide en la onda dónde arranca y corrige todos por igual."""
    env = np.sqrt(np.convolve(x ** 2, np.ones(64) / 64, "same"))
    des = []
    for p in pulsos:
        a, b = int((p - 0.06) * SRA), int((p + 0.06) * SRA)
        if a < 0 or b > len(env):
            continue
        e = env[a:b]
        if e.max() > 3 * (e[:200].mean() + 1e-5):
            des.append(np.argmax(e > e[:200].mean() + 0.3 * (e.max() - e[:200].mean())) / SRA - 0.06)
    return pulsos + (float(np.median(des)) if len(des) >= 4 else 0.0)


def _compas(E: np.ndarray, o: np.ndarray, pulsos: np.ndarray) -> tuple[int, int, float]:
    """(tiempos por compás, en qué pulso cae el «uno», confianza). El «uno» suele traer bombo o bajo y cambio de acorde."""
    ib = np.clip((pulsos * FPS).astype(int), 0, len(E) - 1)
    if len(ib) < 9:
        return 4, 0, 0.0
    pico = lambda y: np.array([y[max(i - 3, 0):i + 5].max() for i in ib])
    P = np.array([E[a:max(b, a + 1)].mean(0) for a, b in zip(ib, np.r_[ib[1:], len(E)])])
    P /= np.linalg.norm(P, axis=1, keepdims=True) + 1e-9
    cambio = np.r_[0, 1 - (P[1:] * P[:-1]).sum(1)]
    z = lambda y: (y - y.mean()) / (y.std() + 1e-9)
    a = z(pico(_ataques(E, slice(0, 12)))) + 0.6 * z(pico(o)) + 0.8 * z(cambio)
    # el compás de 4 es lo normal: el de 3 tiene que ganarle con ventaja
    opciones = []
    for n, castigo in ((4, 0.0), (3, 0.25)):
        m = np.array([a[f::n].mean() for f in range(n)])
        orden = np.sort(m)
        opciones.append((orden[-1] - castigo, n, int(m.argmax()), float(np.clip((orden[-1] - orden[-2]) / 1.5, 0, 1))))
    _, n, f, conf = max(opciones)
    return n, f, round(conf, 2)


def _secciones(E: np.ndarray, marcas: np.ndarray, dur: float) -> list[dict]:
    """Tramos parecidos por dentro, cortados en inicio de compás: [{desde, hasta, energia 0-1, nivel}]."""
    m = np.unique(np.r_[0.0, marcas[(marcas > 0.05) & (marcas < dur - 0.05)], dur])
    L = np.log10(E ** 2 + 1e-5 * (E ** 2).max())
    ib = np.clip((m * FPS).astype(int), 0, len(L))
    B = np.array([L[a:max(b, a + 1)].mean(0) for a, b in zip(ib, ib[1:])])
    fuerza = np.array([10 * np.log10((E[a:max(b, a + 1)] ** 2).sum(1).mean() + 1e-7) for a, b in zip(ib, ib[1:])])
    piso, techo = np.percentile(fuerza, 5), np.percentile(fuerza, 97)
    en = np.clip((fuerza - min(piso, techo - 6)) / max(techo - piso, 6), 0, 1)
    # cambio entre los 4 compases de antes y los 4 de después
    w = 4
    nov = np.array([np.abs(B[i:i + w].mean(0) - B[max(i - w, 0):i].mean(0)).mean() if 0 < i < len(B) else 0 for i in range(len(B))])
    cortes, umbral = [0], max(0.15, 0.4 * float(nov.max(initial=0)))
    for i in range(2, len(B) - 1):
        if nov[i] >= umbral and nov[i] == nov[max(i - 2, 0):i + 3].max() and i - cortes[-1] >= 2:
            cortes.append(i)
    out = []
    for a, b in zip(cortes, cortes[1:] + [len(B)]):
        e = float(np.average(en[a:b], weights=np.diff(m)[a:b]))
        out.append({"desde": round(float(m[a]), 3), "hasta": round(float(m[b]), 3), "energia": round(e, 2),
                    "nivel": "fuerte" if e > 0.7 else "media" if e > 0.35 else "suave"})
    return out


def analizar(ruta) -> dict:
    """{dur, bpm, pulso_claro, claridad, pulsos[], tiempos, unos[], confianza_uno, secciones[]}. Tiempos en segundos de la canción."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise SystemExit(f"No encuentro la canción: {ruta}")
    requiere("ffmpeg")
    try:
        x = np.asarray(leer_audio(ruta, SRA, 1))[:, 0]
    except Exception as e:
        raise SystemExit(f"No puedo leer el sonido de {ruta.name}.") from e
    dur = len(x) / SRA
    if dur < 1 or np.abs(x).max() < 1e-4:
        raise SystemExit(f"{ruta.name}: está en silencio o dura menos de un segundo.")
    E = _espectro(x)
    o = _ataques(E)
    bpm, claridad = _tempo(o)
    pulsos = _pulsos(o, bpm) if bpm else np.zeros(0)
    if len(pulsos) > 4:
        pulsos = _alinear(x, pulsos)
        pulsos = pulsos[(pulsos >= 0) & (pulsos < dur)]
        bpm = 60 / float(np.polyfit(np.arange(len(pulsos)), pulsos, 1)[0])      # más fino que la rejilla de búsqueda
    claro = claridad > 0.25 and len(pulsos) > 8
    n, fase, conf = _compas(E, o, pulsos)
    unos = pulsos[fase::n]
    # sin pulso claro las secciones se miden cada 2 s, no con pulsos inventados
    return {"archivo": str(ruta), "dur": round(dur, 3), "bpm": round(bpm, 2), "pulso_claro": bool(claro), "claridad": round(claridad, 2),
            "pulsos": [round(float(p), 3) for p in pulsos], "tiempos": n, "unos": [round(float(p), 3) for p in unos],
            "confianza_uno": conf, "secciones": _secciones(E, unos if claro else np.arange(2, dur, 2.0), dur),
            "energia": [round(float(v), 4) for v in _curva(E)]}


def _curva(E: np.ndarray) -> np.ndarray:
    """Volumen cada medio segundo, en dB relativos al tope."""
    e = 10 * np.log10((E ** 2).sum(1) + 1e-7)
    paso = FPS / 2
    c = np.array([10 * np.log10(np.mean(10 ** (e[int(i * paso):max(int((i + 1) * paso), int(i * paso) + 1)] / 10)))
                  for i in range(max(int(len(e) / paso), 1))])
    return c - np.percentile(c, 98)


def mejor_parte(ruta, dur: float, modo: str = "fuerte", analisis: dict | None = None) -> dict:
    """Dónde entrar para un video de `dur` segundos.

    {desde, hasta, golpe_final, dur, dur_redonda, alcanza, seguro, motivo}. `desde` es un «uno»; `golpe_final` es el último
    «uno» (o tiempo fuerte) antes del final: ahí se deja sonar y se apaga. `dur_redonda` es la duración que acabaría justo en compás."""
    if modo not in MODOS:
        raise SystemExit(f"Modo desconocido: {modo}. Hay: {', '.join(MODOS)}")
    if dur <= 0:
        raise SystemExit("La duración tiene que ser mayor que cero.")
    a = analisis or analizar(ruta)
    en, total = np.array(a["energia"]), a["dur"]
    lineal = 10 ** (np.maximum(en, -40) / 20)
    marcas = np.array(a["unos"] if a["pulso_claro"] else np.arange(0, total, 0.5))
    alcanza = total >= dur
    # que quepa entera; si la canción es más corta que el video, desde el primer «uno» que suene
    cab = marcas[marcas + dur <= total + 1e-6] if alcanza else marcas[:0]
    if not len(cab):
        suena = marcas[lineal[np.minimum((marcas * 2).astype(int), len(en) - 1)] > 0.05]
        cab = suena[:1] if len(suena) and not alcanza else np.array([max(min(total - dur, marcas[0] if len(marcas) else 0), 0)])
    cambios = {round(s["desde"], 3): s["energia"] - p["energia"] for p, s in zip([{"energia": 0}] + a["secciones"], a["secciones"])}
    puntos = []
    for t in cab:
        v = lineal[int(t * 2):max(int(np.ceil((t + dur) * 2)), int(t * 2) + 1)]
        k = max(len(v) // 3, 1)
        entra, sale, hueco = v[:k].mean(), v[-k:].mean(), (v < 0.1).mean()
        # entrar justo donde la canción cambia se siente intencional
        salto = next((c for s, c in cambios.items() if abs(s - t) < 0.15), None)
        frase = 0.0 if salto is None else 0.10 + 0.15 * max(salto, 0)
        ini = v[:max(min(4, len(v)), 1)].mean()
        if modo == "fuerte":
            p = v.mean() + 0.35 * ini - 0.3 * max(entra - sale, 0) + frase
        elif modo == "crece":
            p = 1.2 * (sale - entra) + 0.4 * sale + 0.4 * frase
        else:
            p = -v.mean() - 1.5 * v.std() + 0.5 * frase
        puntos.append(p - 1.5 * hueco)
    desde = float(cab[int(np.argmax(puntos))])
    hasta = min(desde + dur, total)
    # final: último «uno» con tiempo para que suene la cola; si queda muy lejos, el tiempo fuerte del medio
    golpe = redonda = None
    if a["pulso_claro"]:
        p, u = np.array(a["pulsos"]), np.array(a["unos"])
        compas = float(np.median(np.diff(u))) if len(u) > 1 else dur
        cola = min(0.35, dur / 6)
        us = u[(u > desde + 0.1) & (u <= hasta - cola)]
        golpe = float(us[-1]) if len(us) else None
        if a["tiempos"] == 4 and (golpe is None or hasta - golpe > 0.62 * compas):
            medios = [x for x in p[(p > (golpe or desde) + 0.1) & (p <= hasta - cola)] if 0.4 < ((x - desde) / compas) % 1 < 0.6]
            golpe = float(medios[-1]) if medios else golpe
        redonda = round(max(round(dur / compas), 1) * compas, 3)
    s = next((s for s in a["secciones"] if s["desde"] - 0.05 <= desde < s["hasta"] - 0.05), a["secciones"][-1])
    motivo = f"{MODOS[modo]}; entra en una sección {s['nivel']}" + (" justo donde empieza" if abs(s["desde"] - desde) < 0.15 else "")
    if not a["pulso_claro"]:
        motivo += "; la canción no tiene pulso claro: escogido solo por energía, escúchalo"
    if not alcanza:
        motivo += f"; la canción es más corta que el video ({total:.1f} s)"
    return {"desde": round(desde, 3), "hasta": round(hasta, 3), "golpe_final": golpe and round(golpe, 3), "dur": round(hasta - desde, 3),
            "dur_redonda": redonda, "bpm": a["bpm"], "modo": modo, "alcanza": bool(alcanza and hasta - desde >= dur - 0.05),
            "seguro": bool(a["pulso_claro"] and a["confianza_uno"] >= 0.15), "motivo": motivo}


def preparar(ruta, dur: float, modo: str = "fuerte", desde: float | None = None, entrada: float = 0.02, salida: Path | None = None,
             parte: dict | None = None) -> np.ndarray:
    """El pedazo listo: (muestras, 2) a 48 kHz, de `dur` segundos exactos (o menos si la canción no alcanza).
    `desde` manda sobre la elección automática. Con `salida` además lo guarda en .wav."""
    if parte is None:
        parte = ({"desde": desde, "golpe_final": None} if desde is not None else mejor_parte(ruta, dur, modo))
    ini = max(parte["desde"] - ANTES, 0)
    x = np.array(leer_audio(Path(ruta), SR, 2, desde=ini, duracion=dur))[:int(round(dur * SR))]
    if not len(x):
        raise SystemExit(f"La canción no llega al segundo {parte['desde']:.1f}.")
    n = min(int(entrada * SR), len(x))
    x[:n] *= np.sin(np.linspace(0, np.pi / 2, n))[:, None] ** 2
    # El último golpe suena entero y se apaga solo; sin golpe conocido, salida de un segundo
    fin = len(x) / SR
    g = parte.get("golpe_final")
    ataque = 0.12
    apaga = np.clip(g - ini + ataque if g else fin - 1.0, max(fin - 2.5, fin * 0.5), max(fin - 0.2, 0))
    i = int(apaga * SR)
    x[i:] *= np.cos(np.linspace(0, np.pi / 2, len(x) - i))[:, None] ** 2
    if salida:
        guardar_wav(x, Path(salida))
    return x
