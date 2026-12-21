"""Fallas reales del módulo de reels que no deben volver (auditoría del 20-dic-2026)."""
import json
import shutil
import subprocess
import sys

import numpy as np
import pytest

from hofman.reels.cortes import elegir_toma, planificar, tomas_repetidas

con_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")


def frase(texto, ini, ritmo=0.3):
    return [{"texto": w, "inicio": round(ini + k * ritmo, 3), "fin": round(ini + (k + 1) * ritmo - 0.05, 3), "prob": 0.9}
            for k, w in enumerate(texto.split())]


def seguidas(*textos, pausa=0.7):
    out, t = [], 0.0
    for x in textos:
        out += frase(x, t)
        t = out[-1]["fin"] + pausa
    return out


def textos(plan):
    return " ".join(t["texto"] for t in plan["tramos"])


# ---- 1. Una frase normal nunca se borra ----

@pytest.mark.parametrize("dichas", [
    ("Hola soy Ana.", "Empecé mi negocio desde cero hace tres años.", "Hoy vendo en todo el país."),
    ("No tenía nada.", "Empecé desde cero.", "Y hoy vendo en todo el país."),
    ("Lo supe desde el principio.", "Era él."),
    ("Me caí y otra vez volví a intentarlo.", "Hoy vendo mucho."),
    ("Quiero hablar de nuevo con mi mamá sobre eso.", "La extraño."),
    ("La familia es todo.", "La vida es muy corta para esperar.", "Hoy vendo mucho."),
    ("La familia es todo.", "La vida es muy corta.", "Hoy vendo mucho."),
    ("Me hice un corte de pelo distinto.", "Me encantó."),
    ("Este es mi primer corte.", "Este es mi segundo intento."),
    ("Uso una falda corta.", "Me gusta."),
    ("Hoy te enseño a construir tu marca personal.", "La marca es confianza."),
    ("Me equivoqué.", "Pensé que él iba a cambiar."),
    ("Perdón.", "Esa palabra me costó años."),
    ("Yo le dije no, no, no.", "Y él se fue."),
    ("Este vestido es muy muy lindo.", "No, no lo creo."),
    ("Quiero que te ames.", "Quiero que te cuides mucho hoy."),
    ("Yo quiero seguir viviendo así.", "Yo no quiero seguir viviendo así."),
    ("El mar Marta lo adora.",),
])
@pytest.mark.parametrize("pausa", [0.05, 0.7, 1.2])
def test_frases_normales_quedan_completas(dichas, pausa):
    assert textos(planificar(seguidas(*dichas, pausa=pausa))) == " ".join(dichas)


def test_desde_cero_dramatico_no_borra_y_se_avisa():
    plan = planificar(seguidas("No tenía plata ni amigos.", "Desde cero.", "Mi mamá me prestó la cocina."))
    assert textos(plan).startswith("No tenía plata") and "prestó la cocina." in textos(plan)
    r = plan["revisar"][0]
    assert r["orden"] == "Desde cero." and not r["aplicado"]
    acepta = planificar(seguidas("No tenía plata ni amigos.", "Desde cero.", "Mi mamá me prestó la cocina."),
                        decisiones={r["id"]: "aceptar"})
    assert textos(acepta) == "Mi mamá me prestó la cocina."


# ---- 2. Las órdenes de verdad siguen funcionando ----

def test_ordenes_solas_entre_pausas():
    assert textos(planificar(seguidas("lo primero es ahorrar.", "otra vez", "lo segundo es invertir."))) \
        == "lo primero es ahorrar. lo segundo es invertir."
    assert textos(planificar(seguidas("hoy vamos a hablar de", "vamos otra vez desde el principio",
                                      "hoy vamos a hablar de amor."))) == "hoy vamos a hablar de amor."
    assert textos(planificar(seguidas("esto queda.", "marca", "y esto también."))) == "esto queda. y esto también."
    plan = planificar(seguidas("esto quedó bien.", "y la idea es", "corte", "ahorrar es sencillo.", pausa=1.2))
    assert "corte" not in textos(plan) and textos(plan).startswith("esto quedó bien.")


def test_me_equivoque_se_quita_si_despues_repite():
    ws = seguidas("la clave de todo es la", "me equivoqué", "la clave de todo es la constancia diaria.")
    assert textos(planificar(ws)) == "la clave de todo es la constancia diaria."


def test_corte_dudoso_va_a_revisar_sin_borrar():
    ws = seguidas("ayer fuimos al salón e hicimos corte", "quedó hermoso todo.")
    plan = planificar(ws)
    assert textos(plan) == "ayer fuimos al salón e hicimos corte quedó hermoso todo."
    assert plan["revisar"][0]["tipo"] == "corte" and not plan["revisar"][0]["aplicado"]


def test_corte_sin_pistas_no_borra_un_bloque_largo():
    ws = seguidas(" ".join(f"palabra{k}" for k in range(80)), "corte", "seguimos.", pausa=0.6)
    plan = planificar(ws)
    assert "palabra0" in textos(plan) and plan["revisar"]


def test_otro_idioma_no_usa_ordenes_en_espanol():
    ws = seguidas("the corte was um beautiful.", "marca", "we loved it.")
    assert textos(planificar(ws, idioma="en")) == "the corte was beautiful. marca we loved it."


# ---- 3. La mejor toma ----

def test_queda_la_toma_con_menos_tropiezos_aunque_no_sea_la_ultima():
    ws = seguidas("hoy les cuento cómo sanar su corazón.", "hoy les eh cuento eh cómo sanar mmm su corazón.",
                  "Empecemos.", pausa=1.0)
    plan = planificar(ws)
    assert textos(plan) == "hoy les cuento cómo sanar su corazón. Empecemos."
    x = plan["tomas"][0]
    assert x["elegida"] == 1 and "menos tropiezos" in x["motivo"] and len(x["tomas"]) == 2


def test_empate_prefiere_la_ultima_y_la_completa_gana():
    a = "hoy les cuento cómo sanar su corazón."
    plan = planificar(seguidas(a, a, a, pausa=1.0))
    assert len(plan["tramos"]) == 1 and plan["tomas"][0]["elegida"] == 3 and "última" in plan["tomas"][0]["motivo"]
    plan = planificar(seguidas(a, "hoy les cuento cómo", pausa=1.0))
    assert textos(plan) == a and "única completa" in plan["tomas"][0]["motivo"]


def test_toma_de_varias_frases():
    uno = ("El perdón libera a quien perdona.", "Nadie más puede hacerlo por vos.")
    plan = planificar(seguidas(*uno, *uno, "Gracias.", pausa=1.0))
    assert textos(plan) == " ".join(uno) + " Gracias."


def test_tomas_en_conversacion_o_pegadas_solo_se_avisan_y_se_puede_decidir():
    a = "hoy les cuento cómo sanar su corazón."
    ws = seguidas(a, a, pausa=1.0)
    plan = planificar(ws, largo=True)
    assert textos(plan) == f"{a} {a}" and plan["revisar"]
    llave = plan["tomas"][0]["id"]
    assert planificar(ws, decisiones={llave: 1})["tramos"][0]["inicio"] == 0
    assert textos(planificar(ws, decisiones={llave: "rechazar"})) == f"{a} {a}"
    assert textos(planificar(ws, quitar_repetidas=False)) == f"{a} {a}"


def test_volumen_disparejo_resta():
    from hofman.reels.energia import MapaEnergia
    ws = seguidas(*["hoy les cuento cómo sanar su corazón."] * 2, pausa=1.0)
    db = np.full(700, -20.0)
    mapa = MapaEnergia(db, -60.0, -20.0)
    for k, w in enumerate(ws[7:]):
        if k % 2:
            db[mapa._i(w["inicio"]):mapa._i(w["fin"]) + 1] = -45
    r = elegir_toma(ws, tomas_repetidas(ws, [True] * len(ws))[0], [True] * len(ws), mapa)
    assert r["elegida"] == 0 and "pareja" in r["razon"]


# ---- 4. Subtítulos: lo que dice el plan ----

def test_subtitulos_salen_del_plan():
    from hofman.reels.subtitulos import palabras_en_salida
    crudas = [{"texto": "hola", "inicio": 0.0, "fin": 1.0}, {"texto": "eh", "inicio": 1.02, "fin": 1.45},
              {"texto": "amigos", "inicio": 1.6, "fin": 2.2}]
    afinadas = [dict(w, i=i) for i, w in enumerate(crudas)]
    afinadas[1]["inicio"] = 1.3  # el sonido empieza más tarde de lo que dijo Whisper
    tramos = planificar(afinadas)["tramos"]
    assert [w["texto"] for w in palabras_en_salida(crudas, tramos)] == ["hola", "amigos"]
    # si alguien mueve un tramo a mano, manda el tiempo
    tramos[0] = dict(tramos[0], inicio=0.0, fin=1.55)
    assert [w["texto"] for w in palabras_en_salida(crudas, tramos)] == ["hola", "eh", "amigos"]


def test_guion_cuenta_las_palabras_de_todo_el_video():
    from hofman.reels.guion import planificar_guion
    from hofman.reels.subtitulos import palabras_en_salida
    ws = seguidas("tu marca vale.", "nada que ver.", "hola a todos.", pausa=1.0)
    ws = [dict(w, i=i) for i, w in enumerate(ws)]
    partes = [{"inicio": ws[6]["inicio"], "fin": ws[-1]["fin"], "nombre": "b"},
              {"inicio": 0, "fin": ws[2]["fin"], "nombre": "a"}]
    plan = planificar_guion(ws, None, partes)
    assert " ".join(w["texto"] for w in palabras_en_salida(ws, plan["tramos"])) == "hola a todos. tu marca vale."


# ---- 5. Encuadre ----

def _cara(x, area=0.02):
    return {"x": x, "y": 0.4, "w": area ** 0.5 / 2, "h": area ** 0.5 * 2, "conf": 0.9}


def test_dos_personas_no_mueven_el_encuadre_por_el_medio():
    from hofman.reels.encuadre import planificar_encuadre
    # las dos siempre en cuadro; a ratos una se ve más grande que la otra
    muestras = [{"t": i * 0.2, "caras": sorted([_cara(0.25, 0.022 if (i // 4) % 2 else 0.018), _cara(0.75)],
                                               key=lambda c: -c["w"] * c["h"])} for i in range(110)]
    es = planificar_encuadre([{"inicio": 0, "fin": 10}, {"inicio": 11, "fin": 20}], muestras, 1920, 1080, punch=1.0)
    centros = {round((x + e["ancho"] / 2) / 1920, 1) for e in es for _, x in e["x"]}
    assert len(centros) == 1 and centros <= {0.2, 0.3, 0.7, 0.8}


def test_una_persona_que_se_mueve_se_sigue_completa():
    from hofman.reels.encuadre import _cara_principal
    muestras = [{"t": i * 0.2, "caras": [] if 20 < i < 30 else [_cara(0.2 if i < 25 else 0.8)]} for i in range(50)]
    assert len(_cara_principal(muestras, 0, 10)) == 41  # se tapó y reapareció lejos: es la misma


@con_ffmpeg
def test_tramo_de_tres_minutos_con_seguimiento():
    from hofman.reels.encuadre import expresion
    puntos = [(float(n), 500 + (n * 37) % 400) for n in range(181)]
    e = expresion(puntos)
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=1920x1080:r=5:d=0.4", "-vf",
                        f"crop=w=606:h=1080:x='{e}':y=0", "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]

    def valor(t):  # la misma cuenta, en Python
        py = e.replace("\\,", ",").replace("if(", "si(")
        return eval(py, {"t": t, "lt": lambda a, b: a < b, "si": lambda c, a, b: a if c else b})
    for t in (0, 0.5, 63.25, 120.9, 179.5, 200):
        assert abs(valor(t) - np.interp(t, *zip(*puntos))) < 1e-6


# ---- 6. Archivos: cada video con lo suyo ----

@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """4 s de 320x180 con la voz solo en el canal izquierdo."""
    f = tmp_path_factory.mktemp("clips") / "IMG_0001.mov"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=4", "-f",
                    "lavfi", "-i", "sine=f=300:d=4", "-filter_complex", "[1:a]pan=stereo|c0=c0|c1=0*c0[a]", "-map", "0:v",
                    "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-c:a", "pcm_s16le",
                    str(f)], check=True)
    return f


@pytest.fixture(scope="module")
def otro(tmp_path_factory):
    f = tmp_path_factory.mktemp("otro") / "IMG_0001.mov"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=red:s=180x320:r=10:d=2", "-f",
                    "lavfi", "-i", "sine=f=500:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(f)],
                   check=True)
    return f


@con_ffmpeg
def test_transcripcion_de_otro_video_no_se_reutiliza(tmp_path, clip, otro, monkeypatch):
    from hofman.reels import transcribir as tr
    pedidos = []
    monkeypatch.setattr(tr, "transcribir", lambda v, **k: pedidos.append(k) or {
        "idioma": k.get("idioma", "es"), "palabras": frase(v.parent.name, 0), "frases": []})
    tr.cargar_o_transcribir(clip, tmp_path, modelo=None, contexto=None, idioma=None)
    copia = tmp_path / "renombrado.mov"
    shutil.copy(clip, copia)
    tr.cargar_o_transcribir(copia, tmp_path)  # el mismo contenido con otro nombre: vale
    assert pedidos == [{}]
    tr.cargar_o_transcribir(clip, tmp_path, contexto="Aleja")
    tr.cargar_o_transcribir(clip, tmp_path)   # sin pedir nada, vale la que hay
    tr.cargar_o_transcribir(clip, tmp_path, contexto="Aleja", idioma="es")
    assert pedidos == [{}, {"contexto": "Aleja"}]
    tr.cargar_o_transcribir(otro, tmp_path)
    assert len(pedidos) == 3 and (tmp_path / "transcripcion_anterior.json").exists()
    # una de antes, sin huella: vale si cabe en el video
    ruta = tmp_path / "transcripcion.json"
    ruta.write_text(json.dumps({"palabras": frase("hola", 1)}))
    assert tr.cargar_o_transcribir(otro, tmp_path)["palabras"][0]["texto"] == "hola" and len(pedidos) == 3
    # el podcast siempre pasa contexto: no por eso se vuelve a transcribir lo viejo
    assert tr.cargar_o_transcribir(otro, tmp_path, contexto="Susi")["palabras"][0]["texto"] == "hola"
    assert len(pedidos) == 3
    ruta.write_text(json.dumps({"palabras": frase("hola", 60)}))
    tr.cargar_o_transcribir(otro, tmp_path)
    ruta.write_text('{"palabras": [{"tex')  # quedó a medias
    tr.cargar_o_transcribir(otro, tmp_path)
    assert len(pedidos) == 5


@con_ffmpeg
def test_caras_guardadas(tmp_path, clip, monkeypatch):
    from hofman.reels import caras
    from hofman.medios import resumen
    info, veces = resumen(clip), []
    monkeypatch.setattr(caras, "detectar", lambda v, i: veces.append(1) or [{"t": 3.8, "caras": []}])
    r = tmp_path / "caras.json"
    r.write_text("[]")  # lo que dejaba un fallo de lectura
    caras.cargar_o_detectar(clip, info, r)
    caras.cargar_o_detectar(clip, info, r)
    assert len(veces) == 1
    r.write_text(json.dumps([{"t": 3.8, "caras": []}]))  # lista completa de antes
    caras.cargar_o_detectar(clip, info, r)
    assert len(veces) == 1


def test_video_ilegible_no_se_guarda_como_sin_caras(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from hofman.reels import caras
    if not caras.MODELO.exists():
        pytest.skip("sin el modelo de caras")
    with pytest.raises(SystemExit, match="dañado"):
        caras.detectar(tmp_path / "no.mov", {"video": {"resolucion": "1920x1080"}})


@con_ffmpeg
def test_mensajes_claros(tmp_path, clip):
    from hofman.medios import exigir
    with pytest.raises(SystemExit, match="No encuentro"):
        exigir(tmp_path / "no.mov")
    (tmp_path / "roto.mov").write_bytes(b"nada")
    with pytest.raises(SystemExit, match="No puedo leer"):
        exigir(tmp_path / "roto.mov")
    mudo = tmp_path / "mudo.mov"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(clip), "-an", "-c", "copy", str(mudo)], check=True)
    with pytest.raises(SystemExit, match="no tiene sonido"):
        exigir(mudo)


def test_lut_igual_en_cada_corrida():
    cod = ("from hofman.color.aplicar import _huella; from hofman.color.look import Look;"
           "print(_huella(Look(nombre='x')), _huella(Look(nombre='x', contraste=.2)))")
    a, b = (subprocess.run([sys.executable, "-B", "-c", cod], capture_output=True, text=True, check=True).stdout
            for _ in range(2))
    assert a == b and len(set(a.split())) == 2


# ---- 7. Voz y render ----

def _rms(f):
    from hofman.audio.leer import leer_audio
    return np.sqrt((leer_audio(f, 16000) ** 2).mean(axis=0))


@con_ffmpeg
def test_voz_en_un_solo_canal_y_look_sin_vertical(tmp_path, clip):
    """Sin --vertical ni --subtitulos y con halos: antes ffmpeg fallaba por suponer 1280x720."""
    from hofman.medios import resumen
    from hofman.reels.energia import filtro_voz
    from hofman.reels.render import renderizar_plan
    tramos = [{"inicio": 0.2, "fin": 1.0}, {"inicio": 2.0, "fin": 3.0}]
    voz = filtro_voz(clip, tramos)
    assert voz == "pan=stereo|c0=c0|c1=c0" and filtro_voz(clip, tramos, canal=1) == "pan=stereo|c0=c1|c1=c1"
    f = renderizar_plan(clip, {"tramos": tramos}, tmp_path / "a.mov", resumen(clip), [], borrador=False,
                        acabado={"mist": 0.2, "glow": 0.2}, cine={"halation": 0.2, "vineta": 0.2}, voz=voz)
    assert resumen(f)["video"]["resolucion"] == "320x180"
    izq, der = _rms(f)
    assert izq > 0.01 and abs(izq - der) < 0.1 * izq
    f = renderizar_plan(clip, {"tramos": tramos}, tmp_path / "b.mov", resumen(clip), [], borrador=True,
                        acabado={"mist": 0.2})
    assert resumen(f)["video"]["resolucion"] == "1280x720"


@con_ffmpeg
def test_dos_microfonos_se_centran(clip, tmp_path):
    from hofman.reels.energia import filtro_voz
    f = tmp_path / "x.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(clip), "-vn", "-af", filtro_voz(clip, [], dos_mics=True),
                    str(f)], check=True)
    izq, der = _rms(f)
    assert izq > 0.01 and abs(izq - der) < 1e-3


@con_ffmpeg
def test_por_lotes_da_lo_mismo(tmp_path, clip):
    from hofman.medios import resumen
    from hofman.reels.render import renderizar_plan
    tramos = [{"inicio": 0.4 * k, "fin": 0.4 * k + 0.3} for k in range(7)]
    args = (clip, {"tramos": tramos})
    a = renderizar_plan(*args, tmp_path / "uno.mov", resumen(clip), [], borrador=True)
    b = renderizar_plan(*args, tmp_path / "lotes.mov", resumen(clip), [], borrador=True, lote=3)

    def cuadros(f):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(f), "-vf", "scale=160:90", "-pix_fmt", "gray", "-f",
                            "rawvideo", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(r, np.uint8).reshape(-1, 90, 160).astype(float)
    x, y = cuadros(a), cuadros(b)
    assert len(x) == len(y) == 21 and np.abs(x - y).mean() < 1.5
    assert abs(resumen(a)["duracion_s"] - resumen(b)["duracion_s"]) < 0.06
    assert sorted(p.name for p in tmp_path.iterdir()) == ["lotes.mov", "uno.mov"]  # sin restos


# ---- 8. La línea de comandos completa ----

@con_ffmpeg
def test_cli_mismo_nombre_y_opciones(tmp_path, clip, otro, monkeypatch, capsys):
    from hofman.__main__ import main
    from hofman.reels import transcribir as tr
    pedidos = []

    def falsa(v, **k):
        pedidos.append(k)
        return {"idioma": k.get("idioma", "es"), "palabras": frase("tu marca vale mucho.", 0.2), "frases": []}
    monkeypatch.setattr(tr, "transcribir", falsa)
    monkeypatch.chdir(tmp_path)
    main(["reel", "cortes", str(clip)])
    d = tmp_path / "salidas/general/IMG_0001"
    plan = json.loads((d / "plan.json").read_text())
    assert plan["tramos"][0]["texto"] == "tu marca vale mucho." and plan["tramos"][0]["palabras"]["i"] == [0, 1, 2, 3]
    main(["reel", "cortes", str(otro), "--idioma", "en"])
    carpetas = sorted(p.name for p in (tmp_path / "salidas/general").iterdir())
    assert len(carpetas) == 2 and carpetas[1].startswith("IMG_0001_") and pedidos == [{}, {"idioma": "en"}]
    main(["reel", "cortes", str(clip)])
    assert len(pedidos) == 2 and "Queda:" in capsys.readouterr().out
    # lo que está mal se dice antes de renderizar
    from hofman.color import aplicar
    from hofman.reels import render
    monkeypatch.setattr(aplicar, "GENERADOS", tmp_path / "luts")
    monkeypatch.setattr(render, "renderizar_plan", lambda *a, **k: pytest.fail("no debía llegar al render"))
    for op, dice in ((["--musica", "hofman", "--tono", "alegre"], "tono"), (["--musica", "pista"], "Falta --pista"),
                     (["--musica", "pista", "--pista", "no.mp3"], "No encuentro la canción")):
        with pytest.raises(SystemExit, match=dice):
            main(["reel", "render", str(clip), *op])
    monkeypatch.setattr(render, "renderizar_plan", lambda *a, **k: a[2])
    import hofman.__main__ as m
    monkeypatch.setattr(m, "_tarjeta", lambda v, d, a: a.cierre)
    main(["reel", "render", "--borrador", "--cierre", str(clip)])


@con_ffmpeg
def test_cli_sin_voz(tmp_path, clip, monkeypatch):
    from hofman.__main__ import main
    from hofman.reels import transcribir as tr
    monkeypatch.setattr(tr, "transcribir", lambda v, **k: {"idioma": "es", "palabras": [], "frases": []})
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="No oí a nadie"):
        main(["reel", "cortes", str(clip)])


def test_texto_inventado_por_whisper():
    from hofman.reels.energia import MapaEnergia
    from hofman.reels.transcribir import quitar_inventadas
    db = np.full(1000, -60.0)
    db[100:300] = -20
    mapa = MapaEnergia(db, -60.0, -20.0)
    ws = frase("hola a todos", 1.0) + [dict(w, prob=0.2) for w in frase("la", 6)] + frase("Amara.org", 8)
    si, no = quitar_inventadas(ws, [{"texto": "Subtítulos por la comunidad de Amara.org", "inicio": 8, "fin": 8.3}], mapa)
    assert [w["texto"] for w in si] == ["hola", "a", "todos"] and len(no) == 2
