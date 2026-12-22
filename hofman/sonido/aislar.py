"""Voz aislada: quita retumbe, roces y golpes de micrófono con el aislador de voz del propio Mac (AUSoundIsolation), sin conexión.
Sirve cuando el ruido viene mezclado con la voz. Si hay un micrófono por canal, primero escoger el canal limpio (`canal`)."""
import subprocess
from pathlib import Path

import numpy as np

SR = 48000


def _herramienta() -> Path:
    fuente = Path(__file__).with_suffix(".swift")
    bin_ = Path.home() / ".cache" / "hofman" / f"aislar_{int(fuente.stat().st_mtime)}"
    if not bin_.exists():
        bin_.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(fuente), "-o", str(bin_)], check=True, capture_output=True)
    return bin_


def leer(ruta: Path, canal: int | None = None) -> np.ndarray:
    pan = [] if canal is None else ["-af", f"pan=mono|c0=c{canal}"]
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ruta), "-map", "0:a:0", *pan, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)


def canal_solo(x: np.ndarray, sr: int = SR) -> int | None:
    """x: (muestras, 2). Si al sumar los dos micrófonos la voz se cancela (llegan invertidos: pierde 3 dB o más entre 300 y 1000 Hz),
    devuelve el canal más fuerte; si la suma es buena, None."""
    if len(x) < 4096:
        return None
    f = np.fft.rfftfreq(4096, 1 / sr)
    v = np.hanning(4096)
    m = (f > 300) & (f < 1000)
    n = [np.percentile((np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(y, 4096)[::4800] * v)) ** 2)[:, m].sum(1), 85) + 1e-12
         for y in (x[:, 0], x[:, 1], x.mean(1))]
    return int(np.argmax(n[:2])) if 10 * np.log10(max(n[:2]) / n[2]) > 3 else None


def _estereo(ruta: Path, dur: float = 90) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-t", str(dur), "-i", str(ruta), "-map", "0:a:0", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def desfase(a: np.ndarray, b: np.ndarray, tope: int = 9600) -> int:
    """Cuántas muestras llega tarde `b` frente a `a` (el aislador retrasa el sonido y hay que devolverlo a los labios)."""
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.conj(np.fft.rfft(a, n)) * np.fft.rfft(b, n), n)
    return int(np.argmax(c[:tope]))


def _filtrar(x: np.ndarray, filtro: str) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", filtro, "-f", "f32le", "-"],
                       input=x.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.pad(np.frombuffer(r.stdout, np.float32), (0, max(0, len(x) - len(r.stdout) // 4)))[:len(x)]


def aislar(video: Path, salida: Path, canal: int | None = None, mezcla: float = 100, resto: float | None = None) -> Path:
    """Copia del video con la imagen intacta y la voz limpia, en su mismo segundo.
    `resto` (dB, por ejemplo -8): para voces muy bajitas frente al ruido; sube la voz antes de limpiar y deja debajo algo del original,
    porque el aislador solo se come sílabas suaves."""
    if salida.exists() and salida.stat().st_mtime > video.stat().st_mtime:
        return salida
    ent, sal = salida.with_suffix(".entra.wav"), salida.with_suffix(".sale.wav")
    if canal is None:
        canal = canal_solo(_estereo(video))
    x = leer(video, canal)
    if resto is not None:
        x = _filtrar(x, "highpass=f=110:p=2")
        x = x * (.10 / (np.sqrt(np.mean(x ** 2)) + 1e-9))
    pcm = ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s24le"]
    subprocess.run([*pcm, str(ent)], input=x.tobytes(), check=True)
    subprocess.run([str(_herramienta()), str(ent), str(sal), f"{mezcla:g}", "0"], check=True, capture_output=True)
    y = leer(sal)
    k = desfase(x[:SR * 60], y[:SR * 60])
    y = np.pad(y[k:], (0, max(0, len(x) - len(y) + k)))[:len(x)]
    if resto is not None:
        y = (y + _filtrar(x, "afftdn=nr=14:nf=-32:tn=0") * 10 ** (resto / 20)) * .8
    subprocess.run([*pcm, str(ent)], input=y.astype(np.float32).tobytes(), check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(ent), "-map", "0:v:0", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "pcm_s24le", "-af", "pan=stereo|c0=c0|c1=c0", str(salida)], check=True)
    ent.unlink(), sal.unlink()
    return salida
