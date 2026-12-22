from hofman.reels import encuadre, subtitulos, zona


def test_caja_fuera_de_la_zona():
    assert zona.fuera((100, 300, 980, 1200)) == []
    assert zona.fuera((20, 80, 1070, 1400)) == ["izquierda", "arriba", "derecha", "abajo"]


def test_la_cara_no_llega_a_la_cinta_ni_a_los_subtitulos():
    m = [{"t": i / 4, "caras": [{"x": .5, "y": .4, "w": .3, "h": .18}]} for i in range(20)]
    e = encuadre.planificar_encuadre([{"inicio": 0, "fin": 4, "cerca": 1.6}], m, 1080, 1920, punch=1.0)[0]
    alto = .18 * e["zoom"]
    assert alto <= zona.CARA_MAX + .001 and e["zoom"] > 1.2
    assert (e["foco"][1] - alto * .95) * 1920 > zona.ARRIBA + zona.CINTA - 30     # el pelo
    assert (e["foco"][1] + alto * .5) * 1920 < zona.SUBTITULOS * 1920 - 100        # el mentón


def test_subtitulos_por_defecto_en_la_zona():
    assert subtitulos.ESTILO_BASE["posicion_y"] == zona.SUBTITULOS
