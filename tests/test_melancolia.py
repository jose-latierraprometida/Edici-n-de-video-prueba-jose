import numpy as np
import pytest

from hofman.sonido import melancolia as M


@pytest.mark.parametrize("m", M.MUNDOS.values(), ids=lambda m: m.nombre)
def test_pieza_a_la_medida_y_sin_notas_que_choquen(m):
    s = M.partitura(m, 60, .35, 46)
    comp = s["compases"]
    assert abs(comp[-4][0] - 46.35) < .01 and comp[-1][1] == "i" and comp[-1][0] < 60
    for k, mel in enumerate(m.melodia):                  # lo que cae en el primer pulso y se sostiene es del acorde
        t, g, d = mel[0]
        assert M.nota(m, g) % 12 in M.clases(m, m.acordes[k]) or d < 2, (m.nombre, k, g)
    todas = [n for i in ("piano", "guitarra", "chelo") for n in s[i]]
    assert all(24 <= n[1] <= 96 for n in todas) and s["piano"]


def test_ninguna_pieza_se_parece_a_otra():
    vistos = {(m.tonica % 12, m.tiempos, tuple(m.acordes)) for m in M.MUNDOS.values()}
    assert len(vistos) == len(M.MUNDOS) == 8


def test_guitarra_afinada():
    x = M.guitarra(220, 1.5, .7, np.random.default_rng(1))
    f = np.fft.rfftfreq(len(x), 1 / M.SR)
    e = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    b = (f > 190) & (f < 250)
    assert abs(f[b][e[b].argmax()] - 220) < 2
