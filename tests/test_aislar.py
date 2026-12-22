import numpy as np

from hofman.sonido.aislar import desfase


def test_encuentra_el_retraso_del_aislador():
    x = np.random.default_rng(1).normal(size=48000).astype(np.float32)
    assert desfase(x, np.pad(x, (4440, 0))) == 4440
    assert desfase(x, x) == 0


def test_micrófonos_invertidos_no_se_suman():
    from hofman.sonido.aislar import canal_solo
    t = np.arange(48000 * 2) / 48000
    voz = np.sin(2 * np.pi * 500 * t) * .1
    assert canal_solo(np.stack([voz, voz * .9], 1)) is None
    assert canal_solo(np.stack([voz, -voz * .8], 1)) == 0
