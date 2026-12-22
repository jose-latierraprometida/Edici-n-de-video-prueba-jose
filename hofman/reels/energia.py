"""Mapa de energía de la voz ("mapa de calor"): dónde hay voz, respiración o silencio, cada 10 ms.

Sirve para mover cada corte al valle de energía más cercano, para que no quede ninguna sílaba mordida.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..audio.leer import leer_audio

PASO = 0.01


@dataclass
class MapaEnergia:
    db: np.ndarray          # energía en dB, una por cada 10 ms
    ruido: float            # piso de ruido (dB)
    voz: float              # nivel típico de voz (dB)

    @classmethod
    def desde_audio(cls, ruta: Path, canal: int | None = None) -> "MapaEnergia":
        x = leer_audio(ruta, 16000)
        x = x[:, canal] if canal is not None and x.shape[1] > canal else x.mean(axis=1)
        n_v = int(16000 * PASO)
        n = len(x) // n_v
        rms = np.sqrt((x[: n * n_v].reshape(n, n_v) ** 2).mean(axis=1))
        db = 20 * np.log10(rms + 1e-7)
        db = np.convolve(db, np.ones(3) / 3, mode="same")  # suaviza 30 ms
        return cls(db, float(np.percentile(db, 10)), float(np.percentile(db, 90)))

    def _i(self, t: float) -> int:
        return int(np.clip(round(t / PASO), 0, len(self.db) - 1))

    def en(self, t: float) -> float:
        return float(self.db[self._i(t)])

    def umbral_silencio(self) -> float:
        return self.ruido + 0.3 * (self.voz - self.ruido)

    def valle(self, t: float, radio: float = 0.12, limite_izq: float | None = None,
              limite_der: float | None = None) -> float:
        """El instante de menor energía cerca de t (sin pasar los límites dados)."""
        a = t - radio if limite_izq is None else max(t - radio, limite_izq)
        b = t + radio if limite_der is None else min(t + radio, limite_der)
        ia, ib = self._i(a), self._i(b)
        if ib <= ia:
            return t
        tramo = self.db[ia: ib + 1]
        # entre varios mínimos casi iguales, el más cercano a t
        cand = np.where(tramo <= tramo.min() + 1.0)[0]
        k = cand[np.argmin(np.abs(ia + cand - self._i(t)))]
        return round((ia + k) * PASO, 3)

    def hay_sonido(self, a: float, b: float, min_dur: float = 0.12) -> bool:
        """¿Hay algo audible (muletilla, respiración fuerte) entre a y b?"""
        ia, ib = self._i(a), self._i(b)
        if ib <= ia:
            return False
        return (self.db[ia:ib] > self.umbral_silencio()).sum() * PASO >= min_dur

    def palmadas(self, palabras: list[dict] | None = None) -> list[float]:
        """Instantes de golpes secos y fuertes (palmadas) que no coinciden con palabras."""
        umbral = self.voz + 6
        fuertes = np.where(self.db > umbral)[0]
        out, i = [], 0
        while i < len(fuertes):
            j = i
            while j + 1 < len(fuertes) and fuertes[j + 1] - fuertes[j] <= 2:
                j += 1
            dur = (fuertes[j] - fuertes[i] + 1) * PASO
            t = fuertes[i] * PASO
            sube = self.db[fuertes[i]] - self.db[max(fuertes[i] - 3, 0)] > 15
            if dur <= 0.15 and sube and not any(p["inicio"] - 0.05 <= t <= p["fin"] + 0.05 for p in palabras or []):
                out.append(round(float(t), 3))
            i = j + 1
        return out

    def islas_de_voz(self, a: float, b: float, unir: float = 0.25, minimo: float = 0.04) -> list[tuple[float, float]]:
        """Tramos con voz entre a y b (los separados por menos de `unir` s se juntan)."""
        ia, ib = self._i(a), self._i(b)
        v = self.db[ia:ib + 1] > self.umbral_silencio()
        islas, i = [], 0
        while i < len(v):
            if v[i]:
                j = i
                while j < len(v) and v[j]:
                    j += 1
                islas.append([(ia + i) * PASO, (ia + j) * PASO])
                i = j
            else:
                i += 1
        juntas = []
        for x in islas:
            if juntas and x[0] - juntas[-1][1] < unir:
                juntas[-1][1] = x[1]
            else:
                juntas.append(x)
        return [(round(x, 3), round(y, 3)) for x, y in juntas if y - x >= minimo]

    def afinar_palabras(self, palabras: list[dict]) -> list[dict]:
        """Recorta el silencio que Whisper deja en los bordes de cada palabra.

        Prudente: solo acerca inicio y fin a la voz real dentro del tramo de la palabra; nunca la mueve.
        """
        out = []
        for p in palabras:
            q = dict(p)
            islas = self.islas_de_voz(p["inicio"], p["fin"], unir=0.4)
            if islas:
                ini, fin = islas[0][0], islas[-1][1]
                if fin - ini >= 0.04:
                    q["inicio"], q["fin"] = round(max(ini, p["inicio"]), 3), round(min(fin, p["fin"]), 3)
            out.append(q)
        return out


def asignar_hablantes(palabras: list[dict], ruta: Path, dominancia_db: float = 4.0) -> list[dict]:
    """Con dos micrófonos (izquierdo/derecho), marca quién dijo cada palabra: "izq", "der" o None."""
    x = leer_audio(ruta, 16000)
    if x.shape[1] < 2:
        return palabras
    out = []
    for p in palabras:
        a, b = int(p["inicio"] * 16000), max(int(p["fin"] * 16000), int(p["inicio"] * 16000) + 160)
        seg = x[a:b]
        q = dict(p)
        if len(seg):
            l, r = (20 * np.log10(np.sqrt((seg[:, c] ** 2).mean()) + 1e-9) for c in (0, 1))
            q["hablante"] = "izq" if l - r > dominancia_db else "der" if r - l > dominancia_db else None
        out.append(q)
    return out


def filtro_voz(ruta: Path, tramos: list[dict], canal: int | None = None, dos_mics: bool = False,
               diferencia_db: float = 12.0) -> str:
    """Filtro de ffmpeg para que la voz suene en los dos oídos ("" si ya está bien).

    Con el micrófono en un solo canal del estéreo, el reel se oía por un solo lado. Con dos micrófonos
    (uno por canal), cada persona se oía por un oído distinto."""
    x = leer_audio(ruta, 16000)
    if x.shape[1] != 2:
        return ""
    if dos_mics:
        return "pan=stereo|c0=0.7*c0+0.7*c1|c1=0.7*c0+0.7*c1,alimiter=limit=0.95:level=0"
    if canal is None:
        y = np.concatenate([x[int(t["inicio"] * 16000):int(t["fin"] * 16000)] for t in tramos] or [x])
        if not len(y):
            return ""
        izq, der = (20 * np.log10(float(np.sqrt((y[:, c] ** 2).mean())) + 1e-7) for c in (0, 1))
        if abs(izq - der) < diferencia_db:
            from ..sonido.aislar import canal_solo
            canal = canal_solo(y, 16000)        # micrófonos invertidos: en un celular (un parlante) la voz se cancelaría
            if canal is None:
                return ""
        else:
            canal = 0 if izq > der else 1
    canal = 1 if canal else 0
    return f"pan=stereo|c0=c{canal}|c1=c{canal}"
