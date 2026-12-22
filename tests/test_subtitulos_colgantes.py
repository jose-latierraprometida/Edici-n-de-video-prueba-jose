"""Ningún renglón de subtítulos termina en «de» o «que», y una voz ya aislada no se vuelve a limpiar."""
import subprocess

import numpy as np

from hofman.reels.subtitulos import agrupar, trazos_js
from hofman.sonido.limpieza import aislada


def w(t, a, b, **k):
    return {"texto": t, "inicio": a, "fin": b, **k}


def test_el_enlace_se_va_con_lo_que_sigue():
    g = agrupar([w("vengo", 0, .5), w("de", .5, .7), w("lejos,", 1.2, 1.8)], 5, 26)
    assert [" ".join(x["texto"] for x in q["palabras"]) for q in g] == ["vengo", "de lejos,"]


def test_el_enlace_sube_encima_de_la_palabra_grande():
    g = agrupar([w("vengo", 0, .5), w("de", .5, .7), w("un", 1.1, 1.2, acento=True, chica=True), w("camino", 1.2, 1.9, acento=True)], 5, 26)
    assert [x["texto"] for x in g[1]["palabras"]] == ["de", "un", "camino"] and g[1]["palabras"][0]["chica"]


def test_trazos_de_la_letra():
    js = "  A:{w:80,d:'M0 0 L40 -100 M10 -30 L70 -30'},\n  ' ':{w:34,d:''},\n"
    t = trazos_js("A A", js, 24, 16)
    assert len(t) == 4 and t[2]["x"] > t[0]["x"] and trazos_js("Z", js, 24, 16) == []


def test_reconoce_una_voz_ya_aislada(tmp_path):
    sr = 16000
    t = np.arange(sr * 4) / sr
    voz = .2 * np.sin(2 * np.pi * 700 * t) * ((t % 1) < .6)
    for nombre, x, si in (("limpia", voz, True), ("normal", voz + np.random.default_rng(1).normal(0, .003, len(t)), False)):
        f = tmp_path / f"{nombre}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", "-c:a", "pcm_f32le", str(f)],
                       input=x.astype(np.float32).tobytes(), check=True)
        assert aislada(f) is si
