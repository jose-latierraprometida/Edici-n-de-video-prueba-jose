import numpy as np

from hofman.sonido.aislar import desfase


def test_encuentra_el_retraso_del_aislador():
    x = np.random.default_rng(1).normal(size=48000).astype(np.float32)
    assert desfase(x, np.pad(x, (4440, 0))) == 4440
    assert desfase(x, x) == 0
