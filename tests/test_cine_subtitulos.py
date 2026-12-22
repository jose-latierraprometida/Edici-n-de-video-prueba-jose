"""Subtítulos con palabra grande, arcos detrás de la persona, tramos que callan y partituras."""
import json
import subprocess

from hofman.reels import detras, subtitulos as st
from hofman.reels.encuadre import planificar_encuadre
from hofman.sonido.instrumento import eventos


def _palabras(texto):
    return [{"texto": p, "inicio": i * .4, "fin": i * .4 + .35, "tramo": 0, "desde_tramo": 0.0, "corte": False}
            for i, p in enumerate(texto.split())]


def test_acento_con_texto_arriba_y_abajo(tmp_path):
    (tmp_path / "acentos.txt").write_text("es un > sueño < estar en paz\n")
    w = _palabras("hoy es un sueño estar en paz")
    st.marcar_acentos(w, st.leer_acentos(tmp_path / "acentos.txt"))
    assert [x["texto"] for x in w if x.get("abajo")] == ["estar", "en", "paz"]
    assert [x["texto"] for x in w if x.get("chica") and not x.get("abajo")] == ["es", "un"]
    assert not w[3].get("chica")


def test_arcos_no_se_confunden_con_titulos(tmp_path):
    f = tmp_path / "detras.txt"
    f.write_text("Uno / Dos\narco: tres cuatro\n")
    assert detras.leer_arcos(f) == ["tres cuatro"]
    assert len(detras.leer(f)) == 1


def test_cerca_acerca_solo_ese_tramo():
    caras = [{"t": i * .5, "caras": [{"x": .5, "y": .4, "w": .12, "h": .1}]} for i in range(12)]
    def z(tramos):
        return planificar_encuadre(tramos, caras, 1080, 1920)
    a = z([{"inicio": 0, "fin": 2}, {"inicio": 2, "fin": 4}])
    b = z([{"inicio": 0, "fin": 2, "cerca": 1.2}, {"inicio": 2, "fin": 4}])
    assert a[0] != b[0] and a[1] == b[1]


def test_partitura_ordena_y_pisa_el_pedal_antes_de_la_nota():
    e = eventos([(1.0, 60, 200, .5), (0.0, 64, 50, .5)], pedal=[1.03])
    assert [x[0] for x in e] == sorted(x[0] for x in e)
    en1 = [x[1] for x in e if abs(x[0] - 1.0) < 1e-6]
    assert en1 == [176, 144]
    assert max(x[3] for x in e) <= 127
