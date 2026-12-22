"""Ambiente real y muy suave (pájaros, jardín) debajo de la voz: grabación de campo limpia, lejana y sin que se note la repetición."""
import subprocess
from pathlib import Path

import numpy as np

from .cine import SR
from .sintesis import reverb

JARDIN = Path("/Library/Arturia/Samples/Vocoder V/Factory/Field Recordings/Garden Birds.wav")


def repetir(x: np.ndarray, n: int, cruce: int) -> np.ndarray:
    """Alarga hasta `n` muestras cruzando las uniones; cada vuelta cambia de lado, para que no se reconozca."""
    cruce = min(cruce, len(x) // 3)
    paso = len(x) - cruce
    u = np.ones(len(x))
    u[:cruce] = np.sin(np.linspace(0, np.pi / 2, cruce))
    u[-cruce:] = np.cos(np.linspace(0, np.pi / 2, cruce))
    y = np.zeros((n + len(x), 2))
    for k, i in enumerate(range(-cruce, n, paso)):
        z = (x[:, ::-1] if k % 2 else x) * u[:, None]
        a = max(i, 0)
        y[a:i + len(x)] += z[a - i:]
    return y[:n]


def solo_cantos(x: np.ndarray, umbral: float = 4.0) -> np.ndarray:
    """Quita el soplido parejo de la grabación: en cada tono queda solo lo que sobresale de su propio fondo."""
    from scipy.ndimage import uniform_filter
    from scipy.signal import istft, stft
    y = np.zeros_like(x)
    for c in (0, 1):
        _, _, Z = stft(x[:, c], SR, nperseg=1024, noverlap=768)
        m = uniform_filter(np.abs(Z), (3, 3))
        fondo = np.median(m, axis=1, keepdims=True) + 1e-9
        g = uniform_filter(np.clip((m / fondo - umbral * .6) / (umbral * .4), 0, 1), (3, 5))
        r = istft(Z * g, SR, nperseg=1024, noverlap=768)[1][:len(x)]
        y[:len(r), c] = r
    return y


def parejo(x: np.ndarray, veces: float = 1.6, tramo: float = .12) -> np.ndarray:
    """Los cantos fuertes y ásperos quedan por debajo de los trinos suaves, sin deformarlos."""
    k = int(tramo * SR)
    env = np.sqrt(np.convolve((x ** 2).mean(1), np.hanning(k) / np.hanning(k).sum(), "same")) + 1e-9
    techo = veces * np.median(env)
    g = np.minimum(1, techo / env) ** 1.5
    k = int(tramo * .66 * SR)
    return x * np.convolve(g, np.ones(k) / k, "same")[:, None]


def ambiente(dur: float, nivel: float = -46, grabacion: Path = JARDIN, graves: int = 1700, agudos: int = 9000,
             entra: float = 2.0, sale: float = 2.0) -> np.ndarray:
    """Estéreo. `nivel` en dB (RMS): con la voz a -16, -46 se nota en las pausas y no la estorba."""
    f = f"highpass=f={graves}:p=2,highpass=f={graves}:p=2,lowpass=f={agudos},afftdn=nr=20:nf=-38,adeclick"
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(grabacion), "-af", f, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                                     capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).astype(float)
    x = parejo(x)                                                 # primero parejo: así los ásperos no pasan el filtro
    x = solo_cantos(parejo(x, 5, .006))                           # y sin chasquidos sueltos
    n = int(dur * SR)
    y = repetir(x, n, int(2.5 * SR))
    y = reverb(y, 1.2, .2, seed=4)[:n]
    y *= 10 ** (nivel / 20) / (np.sqrt((y ** 2).mean()) + 1e-12)
    t = np.arange(n) / SR
    return y * (np.clip(t / entra, 0, 1) * np.clip((dur - t) / sale, 0, 1))[:, None]
