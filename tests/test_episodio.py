"""Podcast desde una carpeta: línea de tiempo, limpieza, montaje, sonido y repaso."""
import json

import numpy as np
import pytest

from hofman.podcast import carpeta as cp
from hofman.podcast import control, limpieza as li, montaje as mo, repaso, vista, voz
from hofman.reels.energia import MapaEnergia


def _voz_falsa(seg, sr, semilla=1):
    r = np.random.default_rng(semilla)
    env = np.repeat(r.random(int(seg * 8)) ** 2, sr // 8)
    return (r.normal(0, 0.2, len(env)) * env).astype(np.float32)


def _palabras(texto, t=0.0, paso=0.4, quien=0):
    out = []
    for w in texto.split():
        out.append({"texto": w, "inicio": round(t, 3), "fin": round(t + paso * 0.8, 3), "quien": quien})
        t += paso
    return out


def _mapa(palabras, dur):
    db = np.full(int(dur * 100), -60.0)
    for p in palabras:
        db[int(p["inicio"] * 100): int(p["fin"] * 100)] = -20
    return MapaEnergia(db, -60.0, -20.0)


# ---- carpeta

def test_ubica_y_mide_deriva(monkeypatch):
    sr = cp.SR_FINO
    base = _voz_falsa(400, sr)
    ppm = 40e-6                                  # la cámara b corre distinto: 14 ms en 6 minutos
    t = np.arange(int(380 * sr)) / sr
    b = np.interp((12.5 + t / (1 - ppm)) * sr, np.arange(len(base)), base).astype(np.float32)
    datos = {"a": base, "b": b}
    monkeypatch.setattr(cp, "leer_audio", lambda f, s, c, desde=0, duracion=None:
                        datos[f][int(round(desde * sr)): int(round((desde + duracion) * sr))][:, None])
    r = cp.fino("a", "b", 12.46, 400, 380)
    assert abs(r["pos"] - 12.5) < 0.002 and abs(r["ppm"] - 40) < 6


def test_camara_partida_y_duplicados():
    f = lambda n, reloj, dur, **k: {"nombre": n, "archivo": n, "modelo": "iPhone", "prefijo": "IMG", "numero": int(n[4:8]), "reloj": reloj,
                                    "duracion": dur, "editado": False, "bytes": 1, **k}
    fs = [f("IMG_1001", 0, 100), f("IMG_1002", 105, 100), f("IMG_6001", 2, 200)]
    cp.camaras(fs)
    assert fs[0]["camara"] == fs[1]["camara"] != fs[2]["camara"]


def test_bloques_une_archivos_que_se_pisan():
    f = lambda pos, dur, s="audio": {"pos": pos, "duracion": dur, "audio": True, "sincronia": s}
    bl, sueltas = cp.bloques([f(0, 300), f(310, 900), f(5, 1200), f(3000, 8), f(4000, 500)])
    assert [round(b["fin"] - b["inicio"]) for b in bl] == [1210, 500] and len(sueltas) == 1


def test_no_baja_archivos_de_la_nube(tmp_path):
    (tmp_path / "a.mov").write_bytes(b"x" * 9000)
    assert not cp.en_la_nube(tmp_path / "a.mov")


# ---- limpieza

def test_conversacion_normal_no_se_toca():
    ps = _palabras("yo le dije perdón espera un momento otra vez me equivoqué y no no no eso fue muy duro para mí.", 1)
    ps += _palabras("De nuevo volvimos a hablar y cerramos ese corte con mi marca.", ps[-1]["fin"] + 0.8, quien=1)
    dur = ps[-1]["fin"] + 0.3
    cs = li.proponer(ps, _mapa(ps, dur), dur)
    assert all(c["motivo"] in ("antes de empezar", "después de terminar") for c in cs), cs


def test_arranque_verdadero_despues_de_los_intentos():
    ps = _palabras("tres dos uno hola a todas las que están ahí.", 5)
    ps += _palabras("No me gustó, más paisa. Tres dos uno.", ps[-1]["fin"] + 1)
    t = ps[-1]["fin"] + 1.5
    ps += _palabras("Hola a todas las que están ahí bienvenidas a este episodio " + "bla " * 300, t)
    dur = ps[-1]["fin"] + 1
    m = _mapa(ps, dur)
    ap, _ = li.decidir(li.proponer(ps, m, dur))
    tr = li.tramos(ap, dur, ps, m)
    assert t - 0.3 <= tr[0][0] <= t


def test_repetida_deja_la_ultima_y_silencio_se_acorta():
    ps = _palabras("La primera vez que llegué a la casa de mi abuela", 1)
    ps += _palabras("ay perdón otra vez", ps[-1]["fin"] + 0.8)
    t = ps[-1]["fin"] + 0.8
    ps += _palabras("La primera vez que llegué a la casa de mi abuela tenía siete años.", t)
    t2 = ps[-1]["fin"] + 6
    ps += _palabras("Y ahí entendí todo lo que había pasado.", t2)
    dur = ps[-1]["fin"] + 0.5
    m = _mapa(ps, dur)
    cs = li.proponer(ps, m, dur)
    rep = next(c for c in cs if "repetida" in c["motivo"])
    assert rep["confianza"] >= li.AUTO and abs(rep["fin"] - t) < 0.01
    ap, _ = li.decidir(cs)
    tr = li.tramos(ap, dur, ps, m)
    dentro = lambda p: any(a - 1e-6 <= p["inicio"] and p["fin"] <= b + 1e-6 for a, b in tr)
    partidas = [p for p in ps if not dentro(p) and any(a < p["fin"] and p["inicio"] < b for a, b in tr)]
    assert not partidas                          # ninguna palabra queda mordida
    sil = next(c for c in cs if c["motivo"] == "silencio largo")
    assert 0.8 < 6.08 - (sil["fin"] - sil["inicio"]) < 1.1


def test_decisiones_de_claude_y_jose():
    cs = [{"id": "c1", "inicio": 1, "fin": 2, "confianza": .6, "motivo": "x", "texto": ""},
          {"id": "c2", "inicio": 3, "fin": 4, "confianza": .9, "motivo": "x", "texto": ""},
          {"id": "c3", "inicio": 5, "fin": 6, "confianza": .5, "motivo": "x", "texto": ""}]
    ap, du = li.decidir(cs)
    assert [c["id"] for c in ap] == ["c2"] and [c["id"] for c in du] == ["c1", "c3"]
    ap, du = li.decidir(cs, {"leido": True, "aceptar": ["c1"], "dejar": ["c2"], "preguntar": [{"id": "c3", "pregunta": "¿?"}]})
    assert [c["id"] for c in ap] == ["c1"] and [c["id"] for c in du] == ["c3"]


def test_voz_detras_de_camara():
    n = 100
    voz_ = np.ones(n, bool)
    quieta, habla = np.full(n, 0.003), np.full(n, 0.003)
    habla[50:] = 0.08
    assert [(round(a), round(b)) for a, b in li.voz_fuera([quieta, habla], voz_)] == [(0, 5)]


# ---- montaje

def _escena(n=1200):
    quien = np.zeros(n, int)
    quien[400:800] = 1
    movs = [np.where(quien == i, 0.08, 0.004) for i in (0, 1)]
    return quien, movs, np.ones(n, bool)


def test_tres_camaras_abre_general_y_nunca_queda_sin_imagen():
    quien, movs, v = _escena()
    C = np.ones((3, 1200), bool)
    C[0, 100:200] = False                        # la cámara 1 dejó de grabar un rato
    cam = mo.pintar(quien, movs, v, [0, 1], [2], C)
    assert (cam[:49] == 2).all() and (cam >= 0).all()
    assert C[cam, np.arange(1200)].all()
    pl = mo.armar(cam, [(0.0, 60.0), (70.0, 119.0)], C, [2])
    assert abs(sum(p["fin"] - p["inicio"] for p in pl) - 109) < 1e-6
    assert all(p["fin"] - p["inicio"] >= 1.2 for p in pl)


def test_corte_se_tapa_cambiando_de_camara():
    quien, movs, v = np.zeros(600, int), [np.full(600, .08), np.full(600, .004)], np.ones(600, bool)
    C = np.ones((3, 600), bool)
    cam = np.zeros(600, int)
    pl = mo.armar(cam, [(0.0, 20.0), (25.0, 60.0)], C, [2])
    i = next(k for k, p in enumerate(pl) if p["inicio"] == 25.0)
    assert pl[i]["cam"] == 2 and pl[i - 1]["cam"] == 0 and pl[i + 1]["cam"] == 0
    solo = mo.armar(cam, [(0.0, 20.0), (25.0, 60.0)], C[:1], [])
    assert any(p.get("salto") for p in solo)     # con una sola cámara se avisa


def test_imagen_y_sonido_suman_lo_mismo():
    from hofman.podcast.episodio import FPS, _contar
    r = np.random.default_rng(3)
    tr = mo.a_cuadros([(a, a + r.uniform(1, 40)) for a in range(0, 5000, 50)], FPS)
    pl = _contar([{"inicio": a, "fin": b} for a, b in tr])
    assert abs(sum(p["cuadros"] for p in pl) / FPS - sum(b - a for a, b in tr)) < 1e-3


def test_encuadre_del_general_no_corta_personas():
    w, h, x, y = vista.encuadre({"tipo": "general", "caras": [[.41, .47, .034], [.58, .45, .032]]}, 3840, 2880)
    assert abs(w / h - 16 / 9) < 0.01 and w >= 1920
    for cx, cy in ((.41 * 3840, .47 * 2880), (.58 * 3840, .45 * 2880)):
        assert x + 0.1 * w < cx < x + 0.9 * w and y + 0.1 * h < cy < y + 0.6 * h


# ---- sonido

def test_union_sin_clic_ni_cambio_de_duracion():
    t = np.arange(voz.SR * 10) / voz.SR
    x = (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    y = voz.cortar(x, [(1.0, 3.0013), (5.0021, 8.0)])
    assert len(y) == int(round(3.0013 * voz.SR)) - voz.SR + 8 * voz.SR - int(round(5.0021 * voz.SR))
    assert np.abs(np.diff(y)).max() < 0.03


def test_iguala_el_volumen_de_las_dos_personas():
    x = _voz_falsa(40, voz.SR) + np.random.default_rng(2).normal(0, 1e-4, 40 * voz.SR).astype(np.float32)
    x[20 * voz.SR:] *= 0.5
    q = np.r_[np.zeros(200, int), np.ones(200, int)]
    y, g = voz.igualar_voces(x, q)
    rms = lambda z: 20 * np.log10(np.sqrt((z ** 2).mean()))
    assert abs(rms(y[2 * voz.SR:18 * voz.SR]) - rms(y[22 * voz.SR:38 * voz.SR])) < 1.5 and g[0] == 0


def test_dos_microfonos_baja_el_que_no_habla():
    a, b = _voz_falsa(20, voz.SR, 1), _voz_falsa(20, voz.SR, 9)
    a[10 * voz.SR:] = 0
    b[:10 * voz.SR] = 0
    x = np.stack([a + 0.3 * b, b + 0.3 * a], 1)
    y, sep = voz.mezclar_canales(x)
    assert sep and len(y) == len(a)


# ---- color, control y repaso

def test_imagen_gris_se_reconoce_y_se_recupera():
    from hofman.podcast import igualar as ig
    r = np.random.default_rng(0)
    y = r.random((5000, 1))
    normal_ = np.clip(y + r.normal(0, 0.12, (5000, 3)), 0, 1)
    gris = 0.12 + 0.6 * (y + 0.2 * (normal_ - y))
    assert ig.es_gris(gris) and not ig.es_gris(normal_)
    v = ig.niveles(gris, {"negro": 0.12, "blanco": 0.72, "gama": 1.0, "sat": 1.3})
    assert v.min() < 0.05 and v.max() > 0.95


def test_control_oye_las_palabras_perdidas():
    esp = _palabras("hoy vamos a hablar de sexualidad con Natalia", 0)
    oid = [p for p in esp if p["texto"] != "sexualidad"]
    m = control.palabras_perdidas(esp, oid, [esp[5]["fin"]])
    assert [x["palabra"] for x in m] == ["sexualidad"]
    assert not control.palabras_perdidas(esp, esp, [1.0])


def test_respuestas_de_jose(tmp_path):
    pts = [{"n": 1, "bloque": 1, "id": "c4", "inicio": 1, "fin": 2, "motivo": "m"},
           {"n": 2, "bloque": 1, "id": None, "inicio": 5, "fin": 9, "motivo": "m"}]
    (tmp_path / "resumen.json").write_text(json.dumps({"puntos": pts}))
    (tmp_path / "decisiones.json").write_text(json.dumps({"1": {"leido": True, "preguntar": [{"id": "c4"}, {"inicio": 5, "fin": 9}]}}))
    assert repaso.responder(tmp_path, {1: False, 2: True}) == 2
    d = json.loads((tmp_path / "decisiones.json").read_text())["1"]
    assert d["preguntar"] == [] and d["dejar"] == ["c4"] and d["quitar"][0]["fin"] == 9


def test_el_archivo_de_voz_respeta_estereo(tmp_path):
    from hofman.audio.leer import leer_audio
    voz.escribir(np.zeros((voz.SR, 2), np.float32), tmp_path / "e.wav")
    voz.escribir(np.zeros(voz.SR, np.float32), tmp_path / "m.wav")
    assert leer_audio(tmp_path / "e.wav", voz.SR).shape == (voz.SR, 2)
    assert leer_audio(tmp_path / "m.wav", voz.SR).shape == (voz.SR, 1)


def test_ningun_plano_eterno():
    n = 3000                                     # 5 minutos de monólogo y a quien escucha no se le ve la cara
    movs = [np.full(n, .08), np.full(n, np.nan)]
    for C, gen in ((np.ones((3, n), bool), [2]), (np.ones((2, n), bool), [])):
        cam = mo.pintar(np.zeros(n, int), movs, np.ones(n, bool), [0, 1], gen, C)
        largo = np.diff(np.r_[0, np.where(np.diff(cam))[0] + 1, n]).max() * 0.1
        assert largo <= mo.PLANO_MAX + 8


def test_blusa_no_es_cara(monkeypatch):
    por = [[(.69, .43, .157), (.71, .62, .13)]] * 8 + [[(.69, .43, .157)]] * 2
    monkeypatch.setattr(vista, "caras_en", lambda v, ts: por)
    r = vista.mirar("x", 100)
    assert r["tipo"] == "persona" and abs(r["caras"][0][1] - .43) < .01
    monkeypatch.setattr(vista, "caras_en", lambda v, ts: [[(.41, .47, .034), (.58, .45, .032)]] * 10)
    assert vista.mirar("x", 100)["tipo"] == "general"


def test_metafora_del_microfono_no_es_produccion():
    ps = _palabras("y te vas a dar cuenta que quizás el micrófono lo tomó fue tu abuelo cuando quieras.", 1)
    dur = ps[-1]["fin"] + 0.3
    assert not [c for c in li.proponer(ps, _mapa(ps, dur), dur) if "producción" in c["motivo"]]


def test_color_sigue_la_deriva_de_la_camara(tmp_path):
    from hofman.color.look import Look
    from hofman.podcast import igualar as ig
    calido, frio = [.42, .35, .24], [.33, .36, .40]
    col = ig.Colorista(Look(), tmp_path, {"meta": .35, "camaras": {"0": {"entrada": "rec709", "niveles": None, "tecnico": None}},
                                          "series": {"a": {"t": [0, 1000], "n": [calido, frio]}}})
    f = {"camara": 0, "nombre": "a"}
    from hofman.color.lut import leer_cube
    sal = [ig._aplicar_cube(np.array([n]) ** (1 / 2.4), *leer_cube(col.lut(f, t)[-1]))[0] for n, t in ((calido, 0), (frio, 1000))]
    assert np.abs(sal[0] - sal[1]).max() < 0.05  # la misma pared, igual al principio y al final


def test_perder_el_hilo_se_marca_pero_no_se_quita():
    ps = _palabras("El tema de la piel es protección. Espérate que se me fue la idea.", 1)
    ps += _palabras("Entonces la piel habla.", ps[-1]["fin"] + 1)
    dur = ps[-1]["fin"] + 0.3
    cs = [c for c in li.proponer(ps, _mapa(ps, dur), dur) if "hilo" in c["motivo"]]
    assert len(cs) == 1 and cs[0]["confianza"] < li.AUTO


def test_los_intentos_no_se_comen_el_saludo_bueno():
    ps = _palabras("Hola a todas las que están ahí viéndonos a solas o acompañadas.", 1)
    ps += _palabras("Bienvenidas a este nuevo episodio de hoy.", ps[-1]["fin"] + 1)
    ps += _palabras("No me gustó. Tres dos uno.", ps[-1]["fin"] + 1)
    t = ps[-1]["fin"] + 1.5
    ps += _palabras("Hola a todas las que están ahí a solas o acompañadas.", t)
    ps += _palabras("Bienvenidas a este nuevo episodio de hoy. " + "bla " * 300, ps[-1]["fin"] + 1)
    dur = ps[-1]["fin"] + 1
    m = _mapa(ps, dur)
    ap, _ = li.decidir(li.proponer(ps, m, dur))
    assert t - 0.3 <= li.tramos(ap, dur, ps, m)[0][0] <= t


def test_el_rostro_queda_igual_entre_camaras(tmp_path):
    """Una cámara gris y dos de color distinto: misma cara, misma pared y negros negros al final."""
    from hofman.color import piel
    from hofman.color.look import Look
    from hofman.podcast import igualar as ig
    caras = {"gris": [.42, .33, .30], "roja": [.60, .39, .31], "clara": [.72, .47, .40]}
    paredes = {"gris": [.44, .46, .48], "roja": [.62, .58, .54], "clara": [.66, .65, .60]}
    niv = {"negro": .06, "blanco": .95, "gama": 1.0, "sat": 1.3}
    cams, series = {}, {}
    for i, k in enumerate(caras):
        n = niv if k == "gris" else None
        cams[str(i)] = {"entrada": "rec709", "niveles": n, "tecnico": None}
        w = np.array(paredes[k])
        w = ig.niveles(w, niv) if n else w
        series[k] = {"t": [0, 100], "n": [(w ** 2.4).tolist()] * 2}
    col = ig.Colorista(Look(), tmp_path, {"meta": .3, "camaras": cams, "series": series, "pieles": caras})
    sal = {}
    for i, k in enumerate(caras):
        n = np.array(series[k]["n"][0])
        v = col._con_rostro({"camara": i, "nombre": k}, n, cams[str(i)]["niveles"], np.array([caras[k], paredes[k]]))
        sal[k] = [piel.a_lab(x) for x in v]
    c = np.array([v[0] for v in sal.values()])
    p = np.array([v[1] for v in sal.values()])
    assert np.ptp(c[:, 0]) < 5 and np.ptp(c[:, 1]) < 5 and np.ptp(c[:, 2]) < 5, c
    assert np.ptp(p[:, 0]) < 6 and np.abs(p[:, 1:]).max() < 10, p


def test_la_curva_nunca_se_devuelve():
    from hofman.color import piel
    x = np.linspace(0, 1, 200)
    g = np.stack([x] * 3, -1)
    for cara, pared in (([.42, .33, .30], [.6, .6, .6]), ([.8, .6, .5], [.7, .7, .7]), ([.25, .18, .15], [.8, .8, .8])):
        y = piel.brillo(g, np.array(cara), np.array(pared)) @ piel.LUMA
        assert (np.diff(y) > -1e-6).all() and y[0] < 0.01 and y[-1] > 0.98


def test_cocina_rota_entre_las_camaras_abiertas():
    from hofman.podcast import montaje
    n = 1200
    voz = np.ones(n, bool)
    voz[::17] = False
    cam = montaje.rotar(voz, np.ones((3, n), bool), [2, 1, 0], 0, 120)
    cortes = [i for i in range(1, n) if cam[i] != cam[i - 1]]
    assert set(cam) == {0, 1, 2} and cam[0] != 2                    # abre abierto y usa las tres
    assert (cam == 2).mean() > 0.5                                  # manda la más cercana
    assert min(np.diff([0] + cortes)) >= 30 and all(not voz[i] for i in cortes)


def test_toma_de_apoyo_tapa_la_imagen_sin_cambiar_el_tiempo(monkeypatch):
    from hofman.podcast import carpeta, episodio as ep
    monkeypatch.setattr(carpeta, "ficha", lambda p: {"nombre": p.name, "duracion": 6.0, "ancho": 3840, "alto": 2160})
    pl = [{"clip": {"n": 1}, "camara": 0, "inicio": 0.0, "fin": 10.0, "tramo": 0}, {"clip": {"n": 2}, "camara": 1, "inicio": 10.0, "fin": 20.0, "tramo": 0}]
    r = ep._insertar(pl, [{"archivo": "x.mov", "toma": 1.0, "inicio": 8.0, "fin": 12.0}])
    assert [(p["inicio"], p["fin"], bool(p.get("inserto"))) for p in r] == [(0, 8, False), (8, 12, True), (12, 20, False)]
    with pytest.raises(SystemExit):
        ep._insertar(pl, [{"archivo": "x.mov", "toma": 3.0, "inicio": 8.0, "fin": 12.0}])
