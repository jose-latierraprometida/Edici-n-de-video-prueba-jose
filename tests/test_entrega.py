from hofman.podcast import entrega


def _p(t, a, b):
    return {"texto": t, "inicio": a, "fin": b}


def test_subtitulos_no_se_pisan_y_cortan_por_idea():
    ws = [_p(t, i * .4, i * .4 + .35) for i, t in enumerate("Hoy vamos a hablar de algo muy importante. ¿Y tú qué piensas de todo eso que contamos?".split())]
    g = entrega.grupos(ws)
    assert g[0]["texto"].endswith("importante.") and len(g) == 2
    assert all(a["fin"] <= b["inicio"] for a, b in zip(g, g[1:]))
    assert " ".join(x["texto"] for x in g).split() == [w["texto"] for w in ws]


def test_cambio_de_persona_corta():
    ws = [_p("Hola.", 0, .4), _p("Bienvenida.", 1.0, 1.6)]
    g = entrega.grupos(ws, [0] * int(.7 / entrega.PASO) + [1] * int(2 / entrega.PASO))
    assert [x["quien"] for x in g] == [0, 1]


def test_srt_y_capitulos():
    t = entrega.srt([{"inicio": 3661.5, "fin": 3663, "texto": "Una frase que es bastante más larga que un solo renglón de subtítulo", "quien": 0}])
    assert t.startswith("1\n01:01:01,500 --> 01:01:03,000\n") and max(map(len, t.splitlines())) <= 45
    c = entrega.capitulos([{"t": 75.9, "titulo": "B"}, {"t": 0, "titulo": "A"}, {"t": 78, "titulo": "pegado"}])
    assert c == "0:00 A\n1:15 B\n"


def test_correcciones_conservan_los_tiempos():
    ws = [_p("en", 0, .2), _p("Aso", .3, .5), _p("Lazo,", .5, .9), _p("sí", 1, 1.2)]
    r = entrega.corregir(ws, {"aso lazo": "A Solaz,"})
    assert [w["texto"] for w in r] == ["en", "A", "Solaz,", "sí"]
    assert r[1]["inicio"] == .3 and abs(r[2]["fin"] - .9) < 1e-6
