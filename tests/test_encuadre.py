import numpy as np
import pytest

from hofman.podcast import vista

W, H = 3840, 2160


def _cabeza(x, y, s=500):
    return (x - .86 * s, y - 1.12 * s, x + .86 * s, y + .78 * s)


@pytest.mark.parametrize("pedido", [1000, 2000, 3840])
def test_cabeza_entera_y_centrada_con_franjas(pedido):
    ve = (.03, .16, .97, .84)
    c = _cabeza(2200, 900)
    w, h, x, y = vista.encuadrar(c, W, H, pedido, ve=ve)
    assert x + w * ve[0] <= c[0] and c[2] <= x + w * ve[2]
    assert y + h * ve[1] <= c[1] + 2 and c[3] <= y + h * ve[3] + 2
    assert abs(2200 - (x + w / 2)) < .02 * w and x >= 0 and x + w <= W


def test_dos_personas_caben():
    a, b = _cabeza(900, 800, 260), _cabeza(2900, 700, 260)
    w, h, x, y = vista.encuadrar(vista.juntar([a, b]), W, H, 1200)
    assert x <= a[0] and x + w >= b[2]


def test_vertical_sin_aire_y_quieto_si_nadie_se_mueve():
    ts = np.arange(0, 10, .5)
    (w, h, x, y), camino = vista.vertical([_cabeza(1900, 1150)] * len(ts), ts, W, H)
    assert camino == [] and h < H and (1150 - 560 - y) / h < .2
    assert abs(1900 - (x + w / 2)) < 4


def test_vertical_acompana_despacio():
    ts = np.arange(0, 12, .5)
    xs = np.where(ts < 6, 1700, 2100)
    (w, h, x, y), camino = vista.vertical([_cabeza(a, 1100) for a in xs], ts, W, H)
    pos = np.array([c[1] for c in camino])
    assert pos[-1] - pos[0] > 200 and np.abs(np.diff(pos)).max() < 160      # sin tirones
    e = vista.camino_ffmpeg(camino)
    assert e.count("(") == e.count(")") and "clip(" in e


def test_efectos_caen_en_su_momento(tmp_path):
    import wave
    from hofman.sonido import foley
    x = np.zeros(foley.SR * 2)
    k = foley.SR
    x[k:k + 4000] = np.random.default_rng(0).normal(0, .3, 4000) * np.exp(-np.arange(4000) / 700)
    with wave.open(str(tmp_path / "g.wav"), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(foley.SR); f.writeframes((x * 32767).astype("<i2").tobytes())
    y = foley.para_animaciones([{"tipo": "Tarjetas", "inicio": 1, "palabra": 1.4, "tiempos": [2.0, 4.0]}], 6, [(str(tmp_path / "g.wav"), 1.0)])
    m = np.abs(y).max(1)
    for t in (2.0, 4.0):
        a = int((t - .5) * foley.SR)
        assert abs(a / foley.SR + np.argmax(m[a:a + foley.SR]) / foley.SR - t) < .06
