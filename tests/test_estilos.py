from hofman import proyecto
from hofman.reels.subtitulos import cargar_estilo, estilo_de, estilos_disponibles


def test_base_neutra_sin_marca():
    e = estilo_de(proyecto.cargar(None))
    assert e["fuente"] == "Inter"


def test_estilo_general_old_money():
    assert "old-money" in estilos_disponibles()
    e = estilo_de(proyecto.cargar(None), "old-money")
    assert e["fuente"] == "Playfair Display" and e["acento_fuente"] == "Pinyon Script"
    assert "paleta" not in cargar_estilo("old-money")


def test_marca_hereda_estilo_y_lo_ajusta():
    e = estilo_de(proyecto.cargar("coloreando-corazones"))
    assert e["fuente"] == "Google Sans" and e["acento_fuente"] == "Pinyon Script" and e["color_activo"] == "#EBC9A8"
    assert proyecto.cargar("coloreando-corazones").look_por_defecto == "old-money"
