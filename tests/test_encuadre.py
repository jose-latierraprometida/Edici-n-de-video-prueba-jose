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


def test_huecos_solo_dentro_de_las_frases():
    from hofman.podcast import trailer as t
    s = t.SR
    x = .1 * np.sin(2 * np.pi * 800 * np.arange(6 * s) / s)
    x[2 * s:int(2.6 * s)] = 0                      # pausa muda dentro de la frase
    x[5 * s:] = .1 * np.sin(2 * np.pi * 50 * np.arange(s) / s)   # solo grave, pero ya no hablan
    v = [{"t": 1.0, "oir": (1, 10.0, 13.5)}]
    h = t.huecos(np.stack([x, x], 1), v)
    assert len(h) == 1 and abs(h[0][0] - 2) < .1 and abs(h[0][1] - .6) < .11
    x[2 * s:int(2.6 * s)] = .02 * np.sin(2 * np.pi * 600 * np.arange(int(2.6 * s) - 2 * s) / s)
    assert t.huecos(np.stack([x, x], 1), v) == []


def test_avisa_palabra_cortada():
    from hofman.podcast import trailer as t
    s = t.SR
    x = 1e-4 * np.random.default_rng(1).normal(0, 1, 6 * s)
    x[2 * s:4 * s] += .1 * np.sin(2 * np.pi * 300 * np.arange(2 * s) / s)      # la voz suena de 2 a 4 s
    T = type("T", (), {"voz": lambda self, b: x})()
    v = lambda a, z: [{"t": 1.0, "oir": (1, a, z)}]
    assert t.palabras_cortadas(T, v(1.9, 4.05)) == []
    assert [q[1] for q in t.palabras_cortadas(T, v(1.9, 3.7))] == ["final"]
    assert [q[1] for q in t.palabras_cortadas(T, v(2.3, 4.05))] == ["inicio"]
