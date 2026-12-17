import json

import numpy as np
import pytest

from hofman.__main__ import main
from hofman.audio.revisar import revisar
from hofman.medios import detectar_entrada, resumen
from tests.sintetico import clip_applelog


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return clip_applelog(tmp_path_factory.mktemp("c") / "log.mov")


def test_detecta_applelog(clip):
    info = resumen(clip)
    assert info["video"]["bits"] == 10
    assert detectar_entrada(info)[0] == "applelog"


def test_audio_estereo_bien(clip):
    r = revisar(clip)
    assert r["canales"] == 2
    assert any(d.startswith("BIEN") for d in r["diagnostico"])


def test_audio_duplicado(tmp_path):
    c = clip_applelog(tmp_path / "dup.mov", seg=2, audio="duplicado")
    assert any(d.startswith("PISTAS DUPLICADAS") for d in revisar(c)["diagnostico"])


def test_vista_y_render(clip, tmp_path, capsys):
    main(["color", "vista", str(clip), "--proyecto", "asolaz", "--salida", str(tmp_path), "--n", "2"])
    png = tmp_path / "vista_asolaz.png"
    assert png.exists() and png.stat().st_size > 10_000
    salida = tmp_path / "out.mov"
    main(["color", "render", str(clip), "--look", "natural", "-o", str(salida), "--duracion", "1"])
    info = resumen(salida)
    assert info["video"]["primarios"] == "bt709"
    assert info["audio"][0]["canales"] == 2


def test_audio_voces_mezcladas(tmp_path):
    c = clip_applelog(tmp_path / "mez.mov", seg=3, audio="mezclado")
    assert any(d.startswith("VOCES MEZCLADAS") for d in revisar(c)["diagnostico"])
