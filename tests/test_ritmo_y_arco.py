import numpy as np
from PIL import Image

from hofman.__main__ import _ritmo
from hofman.reels.detras import tinta_de_arco

MARCA = {"tinta": "#3A2A20", "acento": "#A3553A", "tinta_clara": "#F7EFDD"}


def test_todo_reel_sale_a_30():
    assert [_ritmo(f) for f in (59.94, 52.301, 30.0, None)] == [30.0] * 4
    assert _ritmo(29.97) == 29.97 and _ritmo(24) == 24


def test_el_arco_se_aclara_solo_sobre_lo_oscuro(tmp_path):
    f = tmp_path / "f.png"
    Image.fromarray(np.full((1920, 1080, 3), 40, np.uint8)).save(f)
    assert tinta_de_arco(MARCA, f) == {"tinta": "#F7EFDD", "acento": "#A3553A", "clara": True}
    Image.fromarray(np.full((1920, 1080, 3), 210, np.uint8)).save(f)
    assert tinta_de_arco(MARCA, f) == {"tinta": "#3A2A20", "acento": "#A3553A"}
