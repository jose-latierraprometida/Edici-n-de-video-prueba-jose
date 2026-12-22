"""Subtítulos con palabra grande, arcos detrás de la persona, tramos que callan y partituras."""
import json

from hofman.reels import detras, subtitulos as st
from hofman.reels.encuadre import planificar_encuadre
from hofman.sonido.instrumento import eventos


def _palabras(texto):
    return [{"texto": p, "inicio": i * .4, "fin": i * .4 + .35, "tramo": 0, "desde_tramo": 0.0, "corte": False}
            for i, p in enumerate(texto.split())]


def test_acento_con_texto_arriba_y_abajo(tmp_path):
    (tmp_path / "acentos.txt").write_text("es un > sueño < estar en paz\n")
    w = _palabras("hoy es un sueño estar en paz")
    st.marcar_acentos(w, st.leer_acentos(tmp_path / "acentos.txt"))
    assert [x["texto"] for x in w if x.get("abajo")] == ["estar", "en", "paz"]
    assert [x["texto"] for x in w if x.get("chica") and not x.get("abajo")] == ["es", "un"]
    assert not w[3].get("chica")


def test_arcos_no_se_confunden_con_titulos(tmp_path):
    f = tmp_path / "detras.txt"
    f.write_text("Uno / Dos\narco: tres cuatro\n")
    assert detras.leer_arcos(f) == ["tres cuatro"]
    assert len(detras.leer(f)) == 1


def test_cerca_acerca_solo_ese_tramo():
    caras = [{"t": i * .5, "caras": [{"x": .5, "y": .4, "w": .12, "h": .1}]} for i in range(12)]
    def z(tramos):
        return planificar_encuadre(tramos, caras, 1080, 1920)
    a = z([{"inicio": 0, "fin": 2}, {"inicio": 2, "fin": 4}])
    b = z([{"inicio": 0, "fin": 2, "cerca": 1.2}, {"inicio": 2, "fin": 4}])
    assert a[0] != b[0] and a[1] == b[1]


def test_partitura_ordena_y_pisa_el_pedal_antes_de_la_nota():
    e = eventos([(1.0, 60, 200, .5), (0.0, 64, 50, .5)], pedal=[1.03])
    assert [x[0] for x in e] == sorted(x[0] for x in e)
    en1 = [x[1] for x in e if abs(x[0] - 1.0) < 1e-6]
    assert en1 == [176, 144]
    assert max(x[3] for x in e) <= 127


def test_escritura_suena_solo_mientras_se_escribe():
    import numpy as np
    from hofman.sonido.cine import SR
    from hofman.sonido.escritura import trazos
    y = trazos([("HOLA", .5, .9, 1)], 2, np.random.default_rng(1).normal(0, 1, SR))
    fuerza = lambda a, b: float(np.abs(y[int(a * SR):int(b * SR)]).max())
    assert y.shape == (2 * SR, 2) and fuerza(.45, 1) > .99
    assert fuerza(0, .45) == 0 and fuerza(1.2, 2) == 0


def test_portal_es_opcional(tmp_path):
    from hofman.__main__ import _portal
    assert _portal(tmp_path) == {}
    (tmp_path / "portal.json").write_text(json.dumps({"solape": 1.0}))
    assert _portal(tmp_path)["solape"] == 1.0


def test_donde_el_tramo_calla_no_hay_subtitulo():
    w = [{"texto": "hola", "inicio": 0.2, "fin": 0.6}, {"texto": "gracias", "inicio": 2.2, "fin": 2.6}]
    assert [x["texto"] for x in st.palabras_en_salida(w, [{"inicio": 0, "fin": 3, "calla": 2.0}])] == ["hola"]
    assert len(st.palabras_en_salida(w, [{"inicio": 0, "fin": 3}])) == 2


def test_la_palabra_grande_se_queda_y_la_y_no_aparece_sola():
    w = [{"texto": "heridas", "inicio": 1.0, "fin": 1.3, "acento": 1}, {"texto": "y", "inicio": 1.3, "fin": 3.0},
         {"texto": "aprender", "inicio": 3.0, "fin": 3.4}]
    g = st.agrupar(w, 4, 22)
    assert g[0]["fin"] >= 2.5 and g[1]["inicio"] > 2.6


def test_un_enlace_no_cierra_el_renglon():
    w = [{"texto": t, "inicio": i * .3, "fin": i * .3 + .3} for i, t in enumerate("muy feliz y muy agradecida".split())]
    assert [" ".join(p["texto"] for p in g["palabras"]) for g in st.agrupar(w, 4, 22)] == ["muy feliz", "y muy agradecida"]


def test_calla_por_ratos():
    assert st.callados({"inicio": 0, "fin": 9}) == [] and st.callados({"fin": 9, "calla": 5}) == [[5, 9]]
    w = [{"texto": "voz", "inicio": 1, "fin": 1.4}, {"texto": "gracias", "inicio": 3, "fin": 3.5}]
    assert [x["texto"] for x in st.palabras_en_salida(w, [{"inicio": 0, "fin": 5, "calla": [[.8, 2]]}])] == ["gracias"]


def test_titulo_con_una_letra_por_renglon(tmp_path):
    from PIL import Image, ImageFont
    f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 10).path if __import__("os").path.exists(
        "/System/Library/Fonts/Supplemental/Arial.ttf") else __import__("pytest").skip("sin fuente")
    p = detras.dibujar(["Uno", "Dos"], [f, f], 540, 960, "#000000", 400, tmp_path / "t.png", [.8, .5], [0, -.03])
    a, _, b, _ = Image.open(p).getbbox()
    assert abs((b - a) - .8 * 540) < 12


def test_letra_propia_dibujada_por_su_js(tmp_path):
    import pytest
    from PIL import Image
    if not detras.navegador():
        pytest.skip("sin navegador")
    js = tmp_path / "x.js"
    js.write_text("""window.measureX=(t,o)=>t.length*o.cap;
window.drawX=(s,t,o)=>{const r=document.createElementNS('http://www.w3.org/2000/svg','rect'),w=t.length*o.cap;
for(const [k,v] of Object.entries({x:o.x-w/2,y:o.y-o.cap,width:w,height:o.cap,fill:o.color}))r.setAttribute(k,v);s.appendChild(r);}""")
    p = detras.dibujar_js(["abcd", "ab"], js, "X", 540, 960, "#2B2420", 500, tmp_path / "t.png", 0.8, 0.1, 0.3)
    im = Image.open(p)
    a, _, b, _ = im.getbbox()
    assert im.size == (540, 960) and abs((b - a) - .8 * 540) < 4 and im.getpixel((270, im.getbbox()[1] + 20))[:3] == (0x2B, 0x24, 0x20)


class _Mapa:
    def __init__(self, islas):
        self.islas = islas

    def islas_de_voz(self, a, b, unir=.25, minimo=.04):
        return [x for x in self.islas if a <= x[0] < b]


def test_gagueo_que_el_texto_no_muestra():
    from hofman.reels.control import gagueos
    w = [{"texto": "en", "inicio": 1.0, "fin": 3.1}, {"texto": "tranquilidad", "inicio": 3.1, "fin": 4.2}]
    t = [{"inicio": 0, "fin": 5}]
    assert len(gagueos(w, t, _Mapa([(1.2, 1.5), (1.7, 1.9), (3.1, 4.2)]))) == 1
    assert not gagueos(w, t, _Mapa([(1.2, 3.0), (3.1, 4.2)])) and not gagueos(w, [{"inicio": 6, "fin": 9}], _Mapa([(1.2, 1.5), (1.7, 1.9)]))


def test_acercamiento_timido_avisa():
    from hofman.reels.control import revisar_plan
    plan = lambda c: {"tramos": [{"inicio": 0, "fin": 3, "texto": "a"}, {"inicio": 5, "fin": 8, "texto": "b", "cerca": c}]}
    assert any("parece un error" in x for x in revisar_plan(plan(1.1))) and not revisar_plan(plan(1.24))


def test_solo_se_limpia_la_toma_ruidosa():
    from hofman.sonido.limpieza import emparejar
    f = emparejar([-52, -60, -61, float("nan"), -60])
    assert f[0].startswith("afftdn") and f[1:] == ["", "", "", ""]


def test_letra_de_marca_solo_en_acentos(monkeypatch, tmp_path):
    from PIL import Image
    from hofman.reels import detras, subtitulos as st
    pedidos = []
    monkeypatch.setattr(st, "REMOTION", tmp_path)
    monkeypatch.setattr(detras, "tinta_js", lambda textos, *a, **k: pedidos.extend(textos) or [(Image.new("L", (80, 40), 255), 30.0) for _ in textos])
    w = lambda t, **k: {"texto": t, "inicio": 0, "fin": 1, **k}
    g = [{"acento": True, "palabras": [w("la", chica=True), w("calma,")]}, {"acento": False, "palabras": [w("hola")]}]
    e = {"color": "#FFFFFF", "_carpeta_fuentes": str(tmp_path), "acento_js": "x.js", "acento_nombre": "X"}
    st.letra_de_marca(g, e)
    assert pedidos == ["CALMA"] and (tmp_path / "public" / g[0]["letra"]["archivo"]).exists() and "letra" not in g[1]
    assert "letra" not in st.letra_de_marca([{"acento": True, "palabras": [w("a")]}], {"color": "#FFFFFF"})[0]
