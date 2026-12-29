from hofman.reels.subtitulos import LEIDA, SALE, acentos_completos


def _g(inicio, fin, palabras, acento=False):
    return {"inicio": inicio, "fin": fin, "acento": acento, "palabras": palabras}


def _p(texto, a, b, **k):
    return {"texto": texto, "inicio": a, "fin": b, **k}


def _quieta(g):
    a, d = g["escribe"]
    return g["fin"] - SALE - a - d


def test_la_palabra_grande_termina_de_escribirse_y_se_lee():
    # «somos MERECEDORAS» se borraba 0,2 s antes de terminar de escribirse
    g = [_g(42.41, 43.39, [_p("somos", 42.41, 42.75, chica=True), _p("merecedoras", 42.75, 43.39)], True),
         _g(43.39, 44.77, [_p("de", 43.39, 43.6), _p("todo", 43.6, 44.4)])]
    acentos_completos(g, 50)
    assert _quieta(g[0]) >= LEIDA - 0.01
    assert g[1]["inicio"] >= g[0]["fin"] and g[1]["fin"] - g[1]["inicio"] >= 0.5


def test_usa_la_pausa_antes_de_mover_nada():
    g = [_g(1, 2, [_p("dolor", 1, 1.6)], True), _g(4, 5, [_p("y", 4, 5)])]
    acentos_completos(g, 10)
    assert g[1]["inicio"] == 4 and _quieta(g[0]) >= LEIDA - 0.01


def test_con_prisa_nunca_pisa_el_siguiente():
    g = [_g(0, 0.9, [_p("todas", 0, .2, chica=True), _p("mujeres", 0.2, 0.9)], True), _g(0.9, 1.5, [_p("y", 0.9, 1.4)])]
    acentos_completos(g, 3)
    assert g[1]["fin"] - g[1]["inicio"] >= 0.499 and g[0]["fin"] <= g[1]["inicio"]
    assert g[0]["escribe"][0] >= -0.1


def test_si_no_cabe_va_como_renglon_normal():
    # «yo ME VOY» pegado a «como un LLAMADO»: se iba a medio escribir
    g = [_g(28.39, 28.96, [_p("yo", 28.39, 28.47, chica=True), _p("me", 28.47, 28.57), _p("voy.", 28.57, 28.91)], True),
         _g(28.96, 30.43, [_p("Como", 28.96, 29.18, chica=True), _p("llamado.", 29.3, 29.7)], True)]
    acentos_completos(g, 50)
    assert not g[0]["acento"] and "escribe" not in g[0] and not any(w.get("chica") for w in g[0]["palabras"])
    assert g[1]["acento"] and _quieta(g[1]) >= 0.5
