import numpy as np

from hofman.podcast import calor, multicam


def test_habla_quien_mueve_la_boca_aunque_el_otro_gesticule():
    n = 200
    voz = np.ones(n, bool)
    a = np.full(n, 0.06)            # habla
    b = np.full(n, 0.003)           # escucha...
    b[50:60] = 0.025                # ...y sonríe un momento: no debe contar como habla
    q = multicam.hablantes([a, b], voz)
    assert (q[10:190] == 0).all()


def test_planos_sin_cortes_nerviosos():
    p = multicam.PASO
    q = np.array([0] * round(10 / p) + [1] * round(0.6 / p) + [0] * round(5 / p)   # interjección corta
                 + [1] * round(8 / p) + [-1] * round(1 / p) + [1] * round(3 / p))
    pl = multicam.planos(q)
    assert [x["cam"] for x in pl] == [0, 1]                     # la interjección no cambia cámara
    assert all(x["fin"] - x["inicio"] >= multicam.PLANO_MIN for x in pl)
    assert abs(pl[1]["inicio"] - (15.6 - multicam.ADELANTO)) < 0.05  # entra justo antes de hablar


def test_candidatos_frases_completas_y_sin_pisarse():
    frases = []
    t = 0.0
    for i in range(40):
        texto = f"frase {i} sobre la verdad de mi proceso." if i % 3 == 2 else f"frase {i} y"
        frases.append({"texto": texto, "inicio": t, "fin": t + 4.5})
        t += 5
    tr = {"frases": frases, "palabras": []}
    cal = np.zeros(int(t) + 1)
    cal[100:140] = 3
    el = calor.candidatos(tr, cal, cuantos=3)
    assert el
    cierres = calor._cierres(frases)
    fin_ok = {f["fin"] for f, c in zip(frases, cierres) if c}
    for e in el:
        assert calor.DUR_MIN <= e["duracion"] <= calor.DUR_MAX
        assert e["fin"] in fin_ok
    for x in el:
        for y in el:
            if x is not y:
                assert x["fin"] <= y["inicio"] or x["inicio"] >= y["fin"]
    assert el[0]["inicio"] <= 140 and el[0]["fin"] >= 100   # el más caliente cubre el pico


def test_igualar_lleva_camaras_al_mismo_blanco():
    from hofman.color.look import Look, _balance
    from hofman.podcast.igualar import OBJETIVO, ajuste
    for n in ([.42, .35, .24], [.38, .36, .33]):
        t, m = ajuste(np.array(n))
        r = _balance(np.array(n), Look(temperatura=t, tinte=m))
        assert np.allclose([r[0] / r[1], r[2] / r[1]], OBJETIVO, atol=1e-6)


def test_reacciones_no_dejan_planos_cortos():
    from hofman.podcast import multicam as mc
    for largo in (27.6, 29.4, 29.5, 56, 57, 340):
        pl = mc._con_reacciones([{"cam": 1, "inicio": 0.0, "fin": largo}], 2)
        assert pl[-1]["fin"] == largo
        assert all(a["fin"] == b["inicio"] for a, b in zip(pl, pl[1:]))
        for p in pl:
            minimo = mc.REACCION_DUR if p.get("reaccion") else mc.PLANO_MIN
            assert p["fin"] - p["inicio"] >= minimo - 1e-6


def test_reaccion_cae_donde_gesticula_quien_escucha():
    from hofman.podcast import multicam as mc
    oye = np.full(600, 0.002)
    oye[290:314] = 0.03                       # sonríe a los 29 s
    r = [p for p in mc._con_reacciones([{"cam": 1, "inicio": 0.0, "fin": 45.0}], 2, [oye, np.zeros(600)])
         if p.get("reaccion")]
    assert len(r) == 1 and r[0]["cam"] == 0 and abs(r[0]["inicio"] - 29) < 0.2
    sin_cara = np.full(600, np.nan)
    assert len(mc._con_reacciones([{"cam": 1, "inicio": 0.0, "fin": 60.0}], 2, [sin_cara, oye])) == 1
