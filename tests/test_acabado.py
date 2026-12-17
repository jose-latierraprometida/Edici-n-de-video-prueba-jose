import subprocess
from hofman.color.acabado import filtro


def test_sin_acabado_no_hay_filtro():
    assert filtro({}, 1080, 1920) == ""


def test_acabado_no_usa_opacidad_de_blend():
    f = filtro({"mist": .15, "glow": .12, "grano": .1}, 1080, 1920)
    assert "all_opacity" not in f and "mix=inputs=2" in f and "noise=" in f


def test_acabado_es_sutil(tmp_path):
    """Con valores sutiles la imagen cambia poco en promedio (y ffmpeg acepta el filtro)."""
    import numpy as np
    src, out = tmp_path / "a.png", tmp_path / "b.png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=540x960",
                    "-frames:v", "1", str(src)], check=True)
    f = filtro({"mist": .15, "glow": .12, "grano": .1}, 540, 960)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-filter_complex",
                    f"[0:v]{f}[x];[x]format=rgb24", "-frames:v", "1", str(out)], check=True)
    leer = lambda p: np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-f", "rawvideo",
                                                   "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout, np.uint8)
    assert np.abs(leer(src).astype(int) - leer(out).astype(int)).mean() < 6
