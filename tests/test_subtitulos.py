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
