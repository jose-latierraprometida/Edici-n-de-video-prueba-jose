import numpy as np


def test_repetir_llena_sin_huecos_y_canto_aspero_baja():
    from hofman.sonido.ambiente import parejo, repetir
    from hofman.sonido.cine import SR
    x = np.random.default_rng(1).normal(0, .1, (SR * 3, 2))
    y = repetir(x, SR * 8, SR // 2)
    nivel = np.sqrt((y.reshape(-1, SR // 4, 2) ** 2).mean((1, 2)))
    assert len(y) == SR * 8 and nivel.min() > .07 and nivel.max() < .13
    x[SR:SR + SR // 2] *= 10
    z = parejo(x)
    assert z[SR + SR // 8:SR + SR // 4].std() < z[:SR // 2].std() * 2
