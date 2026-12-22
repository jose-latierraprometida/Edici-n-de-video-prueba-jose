"""Toca una partitura con un instrumento ya instalado en el Mac (Audio Unit) y la guarda en WAV, sin abrir otra aplicación.

Notas: (segundo, nota MIDI 0-127, fuerza 1-127, duración). Un piano con muestras reales suena mucho mejor que la síntesis."""
import subprocess
from pathlib import Path

PIANO = ("Vds9", "RoCl")          # XV-5080 de Roland: arranca en su piano de concierto


def eventos(notas: list[tuple], pedal: list[float] = ()) -> list[tuple]:
    """Notas y cambios de pedal (se levanta y se vuelve a pisar en cada instante de `pedal`) en orden de tiempo."""
    e = [x for t, n, v, d in notas for x in ((max(t, 0), 144, int(n), int(max(1, min(127, v)))), (max(t, 0) + d, 128, int(n), 0))]
    e += [x for t in pedal for x in ((max(t - .03, 0), 176, 64, 0), (t + .09, 176, 64, 127))]
    return sorted(e, key=lambda x: (x[0], x[1] != 176))


def _programa() -> Path:
    fuente = Path(__file__).with_suffix(".swift")
    p = Path.home() / ".cache" / "hofman" / "instrumento"
    if not p.exists() or p.stat().st_mtime < fuente.stat().st_mtime:
        p.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(fuente), "-o", str(p)], check=True, capture_output=True)
    return p


def tocar(notas: list[tuple], dur: float, salida: Path, pedal: list[float] = (), instrumento=PIANO) -> Path:
    texto = "".join(f"{t:.4f} {a} {b} {c}\n" for t, a, b, c in eventos(notas, pedal))
    r = subprocess.run([str(_programa()), *instrumento, str(salida), f"{dur:.2f}"], input=texto, text=True, capture_output=True, timeout=180)
    if r.returncode or not Path(salida).exists():
        raise SystemExit(f"El instrumento {instrumento[0]} no sonó: {(r.stdout + r.stderr)[-300:]}")
    return Path(salida)
