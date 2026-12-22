"""Al terminar la voz la imagen se detiene, y las sílabas que la limpieza se comió vuelven."""
import subprocess

import numpy as np

from hofman.reels.render import renderizar_plan
from hofman.sonido.aislar import SR, devolver


def test_la_imagen_se_detiene_cuando_calla(tmp_path):
    v = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x568:r=30:d=3", "-f", "lavfi", "-i", "sine=d=3",
                    "-pix_fmt", "yuv420p", str(v)], check=True)
    from hofman.medios import resumen
    s = tmp_path / "s.mov"
    renderizar_plan(v, {"tramos": [{"inicio": 0, "fin": 2, "quieta": 1.0, "limpia": ""}]}, s, resumen(v), [])
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(s), "-vf", "scale=80:142,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(r, np.uint8).reshape(-1, 142, 80).astype(float)
    mueve = np.abs(np.diff(f, axis=0)).mean((1, 2))
    assert len(f) == 60 and mueve[5:25].mean() > 5 * mueve[35:55].mean()


def test_devuelve_la_silaba_perdida():
    t = np.arange(SR * 3) / SR
    voz = (.1 * np.sin(2 * np.pi * 300 * t) + .05 * np.sin(2 * np.pi * 900 * t)) * ((t % 1) < .5)
    x = (voz + np.random.default_rng(0).normal(0, .002, len(t))).astype(np.float32)
    y = voz.astype(np.float32).copy(); y[SR: SR + SR // 2] = 0
    z = devolver(x, y)
    a = lambda q, i, f: float(np.sqrt((q[int(i * SR): int(f * SR)] ** 2).mean()))
    assert a(z, 1.1, 1.4) > .3 * a(voz, 1.1, 1.4) and a(z, 1.65, 1.9) < .001
