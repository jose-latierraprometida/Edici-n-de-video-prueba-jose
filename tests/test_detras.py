from hofman.reels import detras as dt


def test_leer_y_ubicar_titulo(tmp_path):
    r = tmp_path / "detras.txt"
    r.write_text("# títulos\nColoreando / Corazones\n", encoding="utf-8")
    titulos = dt.leer(r)
    assert titulos == [["Coloreando", "Corazones"]]
    palabras = [{"texto": t, "inicio": a, "fin": b} for t, a, b in
                [("acá", 0.0, 0.3), ("en", 0.3, 0.4), ("Coloreando", 0.5, 1.0), ("Corazones.", 1.0, 1.6),
                 ("La", 2.2, 2.4), ("verdad", 2.4, 2.8)]]
    tramos = [{"inicio": 10.0, "fin": 11.8}, {"inicio": 30.0, "fin": 31.0}]
    x = dt.ubicar(titulos, palabras, tramos)[0]
    assert x["tramo"] == 0 and x["corte"]  # el plano termina pronto: el título se va con el corte
    assert abs(x["inicio"] - 0.4) < 1e-6 and abs(x["fin"] - 1.8) < 1e-6
    assert [p["texto"] for p in dt.quitar_de_subtitulos(palabras, [x])] == ["acá", "en", "La", "verdad"]


def test_color_legible_elige_contraste(tmp_path):
    from PIL import Image
    f = tmp_path / "cielo.png"
    Image.new("RGB", (100, 100), (230, 230, 228)).save(f)
    assert dt.color_legible(f, {"marfil": "#F3EFE6", "negro": "#141414"}, (0, 0, 100, 100)) == "#141414"


def test_el_arco_no_se_presta_a_otra_marca():
    import pytest
    from hofman.reels.detras import arco_de
    assert arco_de({"arco": {"tinta": "#111111", "acento": "#222222"}}, ["una frase"]) == {"tinta": "#111111", "acento": "#222222"}
    assert arco_de({"nombre": "Otra"}, []) == {}
    with pytest.raises(SystemExit):
        arco_de({"nombre": "Otra"}, ["una frase"])
