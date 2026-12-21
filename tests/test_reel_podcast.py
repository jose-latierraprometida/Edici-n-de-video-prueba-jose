import pytest

from hofman.podcast import episodio


def _w(t, a, b):
    return {"texto": t, "inicio": a, "fin": b}


WS = [_w("fuera", 0, .4), _w("Hola", 1, 1.3), _w("a", 1.4, 1.5), _w("todas", 1.6, 2.0), _w("otra", 3, 3.4)]


def test_el_reel_entra_y_sale_entre_palabras():
    a, b = episodio.ajustar_a_palabras(WS, 1.1, 2.1)
    assert .4 < a < 1 and 2 < b < 3
    with pytest.raises(SystemExit):
        episodio.ajustar_a_palabras(WS, 10, 12)


def test_subtitulos_se_apartan_de_la_animacion(tmp_path, monkeypatch):
    from hofman.reels import subtitulos as st
    visto = {}
    monkeypatch.setattr(st, "renderizar_capa", lambda g, *a, **k: visto.update(g=g) or tmp_path / "x.mov")
    monkeypatch.setattr(episodio.subprocess, "run", lambda *a, **k: None)
    episodio.subtitular(tmp_path / "v.mp4", WS, 4, {}, callar=[(.9, 2.2)])
    dicho = " ".join(w["texto"] for g in visto["g"] for w in g["palabras"])
    assert dicho == "fuera otra"
