import numpy as np

from hofman.color import transfer as tf
from hofman.color.look import Look, transformar
from hofman.color.lut import construir_lut, leer_cube, rejilla


def test_applelog_ida_y_vuelta():
    x = np.array([-0.05, 0.0, 0.005, 0.01, 0.18, 1.0, 10.0])
    assert np.allclose(tf.applelog_a_lineal(tf.lineal_a_applelog(x)), x, atol=1e-6)


def test_applelog_continua_en_el_quiebre():
    a = tf.lineal_a_applelog(np.array([0.01 - 1e-7, 0.01 + 1e-7]))
    assert abs(a[0] - a[1]) < 1e-4


def test_gris_medio_queda_en_tono_medio():
    gris = tf.lineal_a_applelog(np.array([[0.18, 0.18, 0.18]]))
    out = transformar(gris, "applelog", Look())
    assert 0.38 < out[0, 0] < 0.50
    assert np.ptp(out) < 1e-3  # sigue siendo gris


def test_look_neutro_rec709_es_identidad():
    g = rejilla(9)
    assert np.allclose(transformar(g, "rec709", Look()), g, atol=1e-6)


def test_temperatura_calienta():
    gris = np.array([[0.5, 0.5, 0.5]])
    out = transformar(gris, "rec709", Look(temperatura=0.5))
    assert out[0, 0] > out[0, 2]


def test_cube_tamano(tmp_path):
    ruta = construir_lut("applelog", Look(), tmp_path / "a.cube", n=17)
    n, filas = leer_cube(ruta)
    assert n == 17 and filas.shape == (17 ** 3, 3)


def test_proyecto_asolaz():
    from hofman import proyecto
    p = proyecto.cargar("asolaz")
    assert p.look_por_defecto == "asolaz"
    assert "asolaz" in p.looks() and "natural" in p.looks()
    assert proyecto.cargar(None).buscar_look("asolaz") is None  # el look de la marca no es global


def test_hlg_gris_y_continuidad():
    import numpy as np
    from hofman.color import transfer as tf
    assert abs(tf.hlg_a_lineal(0.38) - 0.18) < 1e-9
    a, b = tf.hlg_a_lineal(0.5 - 1e-9), tf.hlg_a_lineal(0.5 + 1e-9)
    assert abs(a - b) < 1e-6
    v = np.linspace(0, 1, 50)
    assert np.all(np.diff(tf.hlg_a_lineal(v)) > 0)
