from hofman.color.cine import filtro, usa_mascara


def test_sin_fondo_no_pide_mascara():
    assert not usa_mascara({"vineta": 0.3})
    assert usa_mascara({"fondo": 0.4})


def test_filtro_encadena_y_termina_en_salida():
    partes = filtro({"fondo": 0.5, "nitidez": 0.3, "verdes": 0.3, "halation": 0.2, "vineta": 0.2},
                    1080, 1920, "[vc]", "[mc]", "[out]")
    g = ";".join(partes)
    assert g.startswith("[vc]") and g.endswith("[out]")
    assert "maskedmerge" in g and "[mc]" in g and "vignette" in g


def test_sin_mascara_no_desenfoca_fondo():
    g = ";".join(filtro({"fondo": 0.5}, 1080, 1920, "[vc]", None, "[o]"))
    assert "maskedmerge" not in g


def test_foco_por_profundidad():
    import numpy as np
    from hofman.color.mascara import foco_por_profundidad
    prof = np.array([[10.0, 9.5, 6.0, 2.0]])     # persona, piso a sus pies, arbusto, cielo
    persona = np.array([[1.0, 0.0, 0.0, 0.0]])
    f = foco_por_profundidad(prof, persona)[0]
    assert f[0] == 1 and f[1] == 1 and 0.6 < f[2] < 0.85 and f[3] < 0.5
