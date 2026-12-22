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
    e = planificar_encuadre(tramos, muestras, 3840, 2160, punch=1.15)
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


def con_hablante(ws, quien):
    for w in ws:
        w["hablante"] = quien
    return ws


def test_podcast_corte_por_turno_y_contenido():
    # Ana pregunta; Jose responde mal, dice «corte» y lo reformula con otras palabras
    ws = con_hablante(frase("y cómo empezaste con el negocio?", 0), "der")
    ws += con_hablante(frase("bueno lo que más me costó fue dejar el trabajo y eh corte", 2.2), "izq")
    ws += con_hablante(frase("lo más difícil para mí fue renunciar al trabajo.", 6.5), "izq")
    plan = planificar(ws, largo=True)
    assert textos(plan) == "y cómo empezaste con el negocio? lo más difícil para mí fue renunciar al trabajo."
    assert "contenido+turno" in " ".join(d["motivo"] for d in plan["descartes"])


def test_podcast_baja_confianza_va_a_revisar_sin_borrar():
    ws = frase("hablamos de muchas cosas en la vida y todo eso corte", 0)
    ws += frase("cambiando de tema te quería preguntar algo.", 5)
    plan = planificar(ws, largo=True)
    assert "hablamos de muchas cosas" in textos(plan)  # no se borró
    r = plan["revisar"][0]
    assert r["tipo"] == "corte" and r["confianza"] == "baja" and not r["aplicado"]
    # Jose acepta la sugerencia
    plan2 = planificar(ws, largo=True, decisiones={r["id"]: "aceptar"})
    assert textos(plan2) == "cambiando de tema te quería preguntar algo."


def test_marca_explicita():
    ws = frase("esto queda. marca y ahora intento algo raro corte", 0) + frase("algo distinto.", 5)
    assert textos(planificar(ws, largo=True)) == "esto queda. algo distinto."


def test_rechazar_corte_deja_todo_menos_la_palabra():
    ws = frase("todo esto vale corte", 0) + frase("seguimos.", 3)
    r = planificar(ws, largo=True)["revisar"][0]
    plan = planificar(ws, largo=True, decisiones={r["id"]: "rechazar"})
    assert textos(plan) == "todo esto vale seguimos."


def test_palabra_corta_real_no_es_tartamudeo():
    ws = frase("si uno ama realmente a alguien", 0)
    assert textos(planificar(ws)) == "si uno ama realmente a alguien"


def test_zooms_solo_fuerte_y_suave(tmp_path):
    from hofman.reels.encuadre import leer_zooms, respira_de, ubicar_zooms, expresion_zoom, filtro_encuadre
    (tmp_path / "zooms.txt").write_text("fuerte: hola mundo\nimpacto: adiós\nsuave 1.04x 20s\n", encoding="utf-8")
    zs = leer_zooms(tmp_path / "zooms.txt")
    assert respira_de(zs) == {"zoom": 1.04, "periodo": 20.0}
    assert respira_de([{"tipo": "respira", "no": True}]) is None
    assert respira_de([]) == {"zoom": 1.05, "periodo": 24.0}  # el suave va siempre
    palabras = [{"texto": "hola", "inicio": 0.5, "fin": 0.8}, {"texto": "mundo", "inicio": 0.8, "fin": 1.2},
                {"texto": "adiós", "inicio": 2.6, "fin": 3.0}]
    tramos = [{"inicio": 10, "fin": 12}, {"inicio": 20, "fin": 25}]
    ev = ubicar_zooms(zs, palabras, tramos, 1.5)
    assert ev[0]["dur"] == 2 and ev[0]["zoom"] == 1.43 and ev[0]["t"] == 0  # toma corta: usa toda la toma
    assert ev[1]["dur"] == 3.6 and ev[1]["zoom"] == 1.43 and ev[1]["curva"] == "cine" and ev[1]["t"] == 0.6
    # respira usa el tiempo del reel: el segundo tramo continúa la fase donde quedó el primero
    e = {"duracion": 2, "fps": 30, "foco": (0.5, 0.4), "t_salida": 2.0, "respira": {"zoom": 1.1, "periodo": 16}}
    assert "cos(2*PI*(2.000+(in/30))/16.000)" in expresion_zoom(e)["x0"]
    assert "perspective" in filtro_encuadre(dict(e, ancho=1080, alto=1920, x=[(0, 0)], y=[(0, 0)]))


def test_control_avisa_errores_ya_senalados():
    from hofman.reels.control import revisar_plan, revisar_render
    plan = {"tramos": [{"inicio": 0, "fin": 0.45, "texto": "la", "parte": 0},
                       {"inicio": 0.7, "fin": 3, "texto": "sanación que", "parte": 0},
                       {"inicio": 2.5, "fin": 5, "texto": "otra", "parte": 1}]}
    av = " ".join(revisar_plan(plan))
    assert "muy corto" in av and "no ahorra tiempo" in av and "mismo pedazo" in av
    assert revisar_render({"efectos": False, "desenfoque": False, "punch": 1.0}) == []
    assert len(revisar_render({"efectos": True, "desenfoque": True, "punch": 1.15})) == 3


def test_cortes_organicos_no_cortan_pausas_normales():
    ws = [{"texto": t, "inicio": a, "fin": b} for t, a, b in
          [("la", 0, 0.3), ("verdad,", 0.3, 0.7), ("era", 1.2, 1.4), ("un", 1.4, 1.5), ("regalo", 1.5, 2.0),
           ("después", 4.0, 4.5)]]
    plan = planificar(ws)
    assert len(plan["tramos"]) == 2  # la pausa de 0,5 s se queda; la de 2 s se acorta
    a, b = plan["tramos"]
    assert abs(a["fin"] - 2.2) < 0.01 and abs(b["inicio"] - 3.85) < 0.01  # 0,2 s después y 0,15 s antes
