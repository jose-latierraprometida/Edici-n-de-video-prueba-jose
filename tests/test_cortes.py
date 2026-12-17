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
