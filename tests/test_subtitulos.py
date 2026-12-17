from hofman.reels.subtitulos import agrupar, estilo_de, palabras_en_salida
from hofman import proyecto


def W(t, a, b):
    return {"texto": t, "inicio": a, "fin": b}


def test_palabras_pasan_al_tiempo_del_video_cortado():
    ws = [W("hola", 1.0, 1.3), W("eh", 1.5, 1.7), W("mundo", 3.0, 3.4)]
    tramos = [{"inicio": 0.9, "fin": 1.4}, {"inicio": 2.9, "fin": 3.5}]  # la muletilla quedó fuera
    out = palabras_en_salida(ws, tramos)
    assert [w["texto"] for w in out] == ["hola", "mundo"]
    assert abs(out[1]["inicio"] - 0.6) < 1e-6  # 0.5 s del primer tramo + 0.1


def test_agrupa_por_cantidad_puntuacion_y_pausa():
    ws = [W("uno", 0, .2), W("dos", .25, .4), W("tres", .45, .6), W("cuatro", .65, .8),
          W("fin.", .85, 1.0), W("otra", 1.05, 1.2), W("después", 2.0, 2.3)]
    g = [" ".join(w["texto"] for w in x["palabras"]) for x in agrupar(ws, max_palabras=3)]
    assert g == ["uno dos tres", "cuatro fin.", "otra", "después"]


def test_grupos_no_se_pisan():
    ws = [W("a", 0, .2), W("b.", .3, .5), W("c", .55, .7)]
    gs = agrupar(ws)
    assert gs[0]["fin"] <= gs[1]["inicio"]


def test_estilo_de_la_marca():
    e = estilo_de(proyecto.cargar("asolaz"))
    assert e["fuente"] == "Archivo" and e["fondo_activo"] == "#8A1024"
    assert estilo_de(proyecto.cargar(None))["fuente"] == "Archivo"


def test_frase_de_acento_va_sola():
    from hofman.reels.subtitulos import marcar_acentos
    ws = [W("esto", 0, .2), W("es", .25, .4), W("lo", .45, .5), W("más", .55, .7), W("importante.", .75, 1.1),
          W("de", 1.15, 1.2), W("verdad", 1.25, 1.5)]
    marcar_acentos(ws, [["lo", "más", "importante"]])
    gs = agrupar(ws)
    assert [(" ".join(w["texto"] for w in g["palabras"]), g["acento"]) for g in gs] == [
        ("esto es", False), ("lo más importante.", True), ("de verdad", False)]


def test_asolaz_usa_stinger_de_acento():
    assert estilo_de(proyecto.cargar("asolaz"))["acento_fuente"] == "Stinger Wide"


def test_fuente_local_elige_el_ancho_exacto(tmp_path):
    from hofman.reels.subtitulos import _buscar_local
    for n in ["StingerTrial-Bold", "StingerFitTrial-Bold", "StingerWideTrial-Heavy", "Archivo-Bold"]:
        (tmp_path / f"{n}.ttf").write_bytes(b"x")
    assert [p.stem for p in _buscar_local("Stinger", str(tmp_path))] == ["StingerTrial-Bold"]
    assert [p.stem for p in _buscar_local("Stinger Fit", str(tmp_path))] == ["StingerFitTrial-Bold"]


def test_acentos_canva_piden_su_imagen(tmp_path):
    import pytest
    from hofman.reels.subtitulos import asignar_imagenes_canva
    gs = [{"acento": False, "palabras": [W("hola", 0, .2)]},
          {"acento": True, "palabras": [W("lo", .3, .4), W("mejor", .45, .7)]}]
    with pytest.raises(SystemExit, match="lo mejor"):
        asignar_imagenes_canva(gs, tmp_path)
    (tmp_path / "acentos").mkdir()
    (tmp_path / "acentos" / "1.png").write_bytes(b"x")
    assert asignar_imagenes_canva(gs, tmp_path)[1]["imagen"] == "acentos/1.png"
