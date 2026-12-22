import numpy as np
import pytest

from hofman.reels import bordes, detras
from hofman.reels.subtitulos import agrupar


def _w(*ts):
    return [{"texto": t, "inicio": a, "fin": b} for t, a, b in ts]


def test_una_palabra_que_pasa_volando_se_une_a_la_de_al_lado():
    g = agrupar(_w(("no", 0, .3), ("lo", .3, .6), ("pensé,", .6, 1), ("no,", 1, 1.12), ("yo", 1.12, 1.4), ("dije", 1.4, 2)), 4, 22)
    assert all(x["fin"] - x["inicio"] >= 0.3 for x in g)
    assert " ".join(p["texto"] for x in g for p in x["palabras"]) == "no lo pensé, no, yo dije"


def test_la_cola_callada_no_cuenta_como_final():
    t = [{"inicio": 1.0, "fin": 5.0, "calla": [[3.4, 5.0]]}, {"inicio": 7.0, "fin": 8.0}]
    assert bordes.cortes(t) == [(0, "inicio", 1.0), (0, "fin", 3.4), (1, "inicio", 7.0), (1, "fin", 8.0)]


def test_letra_sobre_lo_oscuro_pasa_a_clara(tmp_path):
    pytest.importorskip("cv2")
    from PIL import Image
    t = np.zeros((60, 200, 4), np.uint8)
    for x in (10, 60, 110, 160):
        t[20:40, x:x + 20] = (43, 36, 32, 255)
    f = np.full((60, 200, 3), 230, np.uint8)
    f[:, :50] = 20
    Image.fromarray(t).save(tmp_path / "t.png")
    Image.fromarray(f).save(tmp_path / "f.png")
    assert detras.aclarar(tmp_path / "t.png", tmp_path / "f.png", "#F7EFDD") == 1
    r = np.asarray(Image.open(tmp_path / "t.png"))
    assert tuple(r[30, 20, :3]) == (247, 239, 221) and tuple(r[30, 70, :3]) == (43, 36, 32)
