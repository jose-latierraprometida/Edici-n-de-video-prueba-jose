"""Cambia la voz de un reel ya armado por la de la toma limpia (sonido/aislar), sin volver a armar la imagen.
Uso: python voz.py CARPETA TOMA_LIMPIA REEL.mov SALIDA.mov   Cada frase se empata con la que ya estaba, para no mover los labios."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
from hofman.reels.subtitulos import callados
from hofman.sonido.aislar import SR, leer
D, LIMPIA, REEL, SAL = (Path(x) for x in sys.argv[1:5])
x, viejo = leer(LIMPIA), leer(REEL); y = np.zeros(len(viejo), np.float32); s, corr = 0.0, []
for t in json.loads((D / "plan.json").read_text())["tramos"]:
    d = t["fin"] - t["inicio"]; a = int(round(t["inicio"] * SR)); n = int(round(d * SR)); p = x[a:a + n].copy(); n = len(p); m = int(.12 * SR)
    q = viejo[max(0, int(s * SR) - m): int(s * SR) + n + m]; z = np.pad(p, (0, len(q) - n)) if len(q) >= n else p[:len(q)]
    N = 1 << int(np.ceil(np.log2(2 * len(q)))); c = np.fft.irfft(np.conj(np.fft.rfft(z, N)) * np.fft.rfft(q, N), N)[:2 * m + 1]
    k = max(0, int(s * SR) - m) + int(np.argmax(c)); corr.append(round((k / SR - s) * 1000, 1))
    r = np.arange(n) / SR; g = np.minimum(1, np.minimum(r, d - r) / .012).clip(0, 1)
    for i, f in callados(t): g *= 1 - np.clip(np.minimum((r - (i - t["inicio"])) / .05, ((f - t["inicio"]) - r) / .05), 0, 1)
    fin = min(len(y), k + n); y[k:fin] += (p * g)[:fin - k]; s = k / SR + d
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(REEL), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map", "0:v:0", "-map", "1:a",
                "-c:v", "copy", "-af", "pan=stereo|c0=c0|c1=c0", "-c:a", "pcm_s24le", str(SAL)], input=y.tobytes(), check=True)
print("ajuste por frase (ms):", corr)
