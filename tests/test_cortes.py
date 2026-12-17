from hofman.reels.cortes import planificar, tartamudeos


def P(texto, ini, fin):
    return {"texto": texto, "inicio": ini, "fin": fin, "prob": 0.9}


def frase(texto, ini, ritmo=0.3):
    out, t = [], ini
    for w in texto.split():
        out.append(P(w, t, t + ritmo - 0.05))
        t += ritmo
    return out


def textos(plan):
    return " ".join(t["texto"] for t in plan["tramos"])


def test_tartamudeo():
    ws = frase("yo yo creo que la ca- casa", 0)
    ws[5]["texto"] = "ca-"
    assert [ws[i]["texto"] for i in tartamudeos(ws)] == ["yo", "ca-"]


def test_toma_repetida_deja_la_ultima():
    ws = frase("hoy les voy a contar.", 0) + frase("hoy les voy a contar algo increíble.", 3)
    assert textos(planificar(ws)) == "hoy les voy a contar algo increíble."


def test_camarografo_y_corte():
    ws = (frase("la clave es la constancia", 0) + frase("espera ¿quedó grabando?", 3)
          + frase("lo importante es mmm la", 6) + frase("corte", 8)
          + frase("lo importante es la disciplina.", 10))
    out = textos(planificar(ws))
    assert out == "la clave es la constancia lo importante es la disciplina."


def test_desde_el_principio():
    ws = frase("bueno hoy vamos a", 0) + frase("desde el principio", 3) + frase("hoy vamos a hablar de dinero.", 6)
    assert textos(planificar(ws)) == "hoy vamos a hablar de dinero."


def test_silencio_largo_se_acorta():
    ws = frase("primera frase.", 0) + frase("segunda frase.", 4)
    plan = planificar(ws)
    assert len(plan["tramos"]) == 2 and plan["duracion_final_s"] < 2


def test_frases_parecidas_completas_no_se_quitan():
    ws = frase("probando el micrófono uno.", 0) + frase("probando el micrófono dos.", 3)
    plan = planificar(ws)
    assert textos(plan) == "probando el micrófono uno. probando el micrófono dos."
    assert plan["revisar"]


def test_encuadre_vertical_y_punch():
    from hofman.reels.encuadre import planificar_encuadre, expresion
    tramos = [{"inicio": 0, "fin": 2}, {"inicio": 3, "fin": 5}]
    muestras = [{"t": t / 2, "caras": [{"x": 0.7, "y": 0.4, "w": 0.1, "h": 0.2, "conf": 0.9}]} for t in range(12)]
    e = planificar_encuadre(tramos, muestras, 3840, 2160)
    assert (e[0]["ancho"], e[0]["alto"]) == (1214, 2160) and e[1]["zoom"] == 1.15
    centro = e[0]["x"][0][1] + e[0]["ancho"] / 2
    assert abs(centro - 0.7 * 3840) < 5
    assert "if(lt(t" in expresion([(0, 10), (1, 20)])


def test_corte_sin_pausa_usa_la_repeticion():
    # Sin pausa larga entre lo bueno y el intento fallido: antes se borraba todo el bloque
    ws = frase("bienvenidos a mi canal hoy les voy a contar mi error corte", 0, ritmo=0.3)
    ws += frase("hoy les voy a contar mi historia.", 4.5)
    assert textos(planificar(ws)) == "bienvenidos a mi canal hoy les voy a contar mi historia."


def test_corte_sin_repeticion_usa_la_pausa():
    ws = frase("esto quedó bien.", 0) + frase("y entonces eh no sé corte", 2.5) + frase("lo segundo es ahorrar.", 5)
    assert textos(planificar(ws)) == "esto quedó bien. lo segundo es ahorrar."


def test_palabra_suelta_en_frase_normal_no_se_quita():
    ws = frase("espera a ver lo que pasa después del cambio.", 0)
    assert textos(planificar(ws)) == "espera a ver lo que pasa después del cambio."


def test_pregunta_corta_al_camarografo_si_se_quita():
    ws = frase("lo primero es ahorrar.", 0) + frase("¿quedó?", 2) + frase("lo segundo es invertir.", 4)
    assert textos(planificar(ws)) == "lo primero es ahorrar. lo segundo es invertir."
