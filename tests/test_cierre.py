import pytest

from hofman.reels.cierre import leer_cierre, lineas_de


def test_leer_cierre(tmp_path):
    r = tmp_path / "cierre.txt"
    r.write_text("# comentario\nacento: Sana\n\ntitulo: Retiro: sanación\naccion: Reserva\n", encoding="utf-8")
    assert leer_cierre(r) == [{"tipo": "acento", "texto": "Sana"}, {"tipo": "titulo", "texto": "Retiro: sanación"},
                              {"tipo": "accion", "texto": "Reserva"}]


def test_tipo_invalido(tmp_path):
    r = tmp_path / "cierre.txt"
    r.write_text("boton: hola\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        leer_cierre(r)


def test_cierre_de_la_marca(tmp_path):
    marca = {"cierre": {"lineas": ["titulo: Retiro", "accion: Reserva"]}}
    assert [l["tipo"] for l in lineas_de(tmp_path, marca)] == ["titulo", "accion"]
    assert not list(tmp_path.iterdir())
