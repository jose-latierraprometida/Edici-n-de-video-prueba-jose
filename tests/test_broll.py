from hofman.broll import coverr


def test_coverr_sin_clave_explica(monkeypatch, tmp_path):
    monkeypatch.delenv("COVERR_API_KEY", raising=False)
    monkeypatch.setattr(coverr, "CLAVES", tmp_path / "no.toml")
    try:
        coverr.clave()
        assert False
    except SystemExit as e:
        assert "claves.toml" in str(e)


def test_coverr_parametros_y_resumen():
    p = coverr.parametros("niebla", vertical=True)
    assert p["query"] == "niebla" and p["urls"] == "true" and "is_vertical:true" in p["filter"]
    r = coverr.resumir({"hits": [{"id": "S1", "title": "Niebla", "duration": 11.6, "is_vertical": True,
                                  "aspect_ratio": "9:16", "thumbnail": "t", "urls": {"mp4_download": "u"}}]})
    assert r == [{"id": "S1", "titulo": "Niebla", "duracion": 11.6, "vertical": True, "aspecto": "9:16",
                  "miniatura": "t", "mp4": "u"}]
