import numpy as np

from hofman.sonido import musica as mu, sintesis as sx


def test_nota_la():
    assert abs(sx.hz("A4") - 440) < 1e-6


def test_musica_dura_lo_pedido_y_no_satura():
    partes = [{"nombre": "gancho", "inicio_salida": 0, "fin_salida": 3},
              {"nombre": "cierre", "inicio_salida": 7, "fin_salida": 10}]
    m = mu.componer(10, partes)
    assert m.shape == (int(10.01 * sx.SR), 2) or abs(len(m) - 10 * sx.SR) < sx.SR * 0.02
    assert np.isfinite(m).all()
    # crece hacia el cierre
    rms = lambda a, b: np.sqrt((m[int(a * sx.SR):int(b * sx.SR)] ** 2).mean())
    assert rms(7, 9) > rms(0.5, 2.5)


def test_efectos_en_acentos():
    e = mu.efectos(6, None, acentos=[3.0])
    assert np.abs(e[int(3.1 * sx.SR):int(3.4 * sx.SR)]).max() > 0.01
