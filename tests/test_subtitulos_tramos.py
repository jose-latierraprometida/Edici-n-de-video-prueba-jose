from hofman.reels.subtitulos import agrupar, palabras_en_salida


def _w(t, a, b):
    return {"texto": t, "inicio": a, "fin": b}


def test_palabra_con_inicio_alargado_sobre_un_silencio_cortado():
    # «para» marcada desde el silencio que se quitó: debe quedar, porque se oye en el segundo tramo
    tramos = [{"inicio": 0, "fin": 1.0, "parte": 0}, {"inicio": 1.4, "fin": 2.5, "parte": 0}]
    ws = palabras_en_salida([_w("dar", 0.6, 0.95), _w("para", 0.9, 1.6), _w("mí", 1.6, 1.8)], tramos)
    assert [w["texto"] for w in ws] == ["dar", "para", "mí"]


def test_borde_de_parte_no_cuela_palabras_y_no_mezcla_grupos():
    tramos = [{"inicio": 10, "fin": 12.0, "parte": 0}, {"inicio": 30, "fin": 31.5, "parte": 1}]
    ws = palabras_en_salida([_w("Corazones", 11.2, 11.9), _w("realmente", 11.9, 13.2),
                             _w("es", 29.8, 30.05), _w("La", 30.1, 30.3), _w("verdad", 30.3, 30.8)], tramos)
    assert [w["texto"] for w in ws] == ["Corazones", "La", "verdad"]
    grupos = agrupar(ws, max_palabras=3, max_letras=30, pausa_corte=1)
    assert [[w["texto"] for w in g["palabras"]] for g in grupos] == [["Corazones"], ["La", "verdad"]]
