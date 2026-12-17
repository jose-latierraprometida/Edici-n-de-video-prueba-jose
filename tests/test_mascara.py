"""Mapa de foco por tramos: solo se calcula lo que usa el plan y se completa después."""
import json
import subprocess

import numpy as np

from hofman.color import mascara as ma

MW, MH, FPS = 16, 16, 10
TAM = MW * MH * 3


def _leer(ruta):
    crudo = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ruta), "-f", "rawvideo",
                            "-pix_fmt", "yuv444p", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(crudo, np.uint8).reshape(-1, 3, MH, MW)


def _info(seg):
    return {"duracion_s": seg, "video": {"resolucion": f"{MW}x{MH}", "fps": FPS, "rotacion": 0}}


def test_rangos_con_margen_unidos_y_lo_que_falta():
    tramos = [{"inicio": 5.0, "fin": 6.0}, {"inicio": 1.0, "fin": 2.0}, {"inicio": 2.6, "fin": 3.0}]
    r = ma.rangos_de_tramos(tramos, FPS, 100)
    assert r == [[5, 35], [45, 65]]  # 1-2 y 2,6-3 se tocan con el margen de 0,5 s
    assert ma.rangos_de_tramos([{"inicio": 0.2, "fin": 9.9}], FPS, 100) == [[0, 100]]
    assert ma.restar([[0, 100]], [[10, 20], [50, 60]]) == [[0, 10], [20, 50], [60, 100]]
    assert ma.restar([[10, 20]], [[0, 30]]) == []


def test_calcula_solo_los_tramos_y_completa_los_que_faltan(tmp_path, monkeypatch):
    pedidos = []

    def falsa(video, mw, mh, fps, cada, suavizado, profundidad):
        def fuente(a, b):
            pedidos.append((a, b))
            for i in range(a, b):
                yield bytes([100 + len(pedidos)]) * TAM
        return fuente

    monkeypatch.setattr(ma, "_fuente_modelos", falsa)
    salida = tmp_path / "foco.mkv"
    info = _info(10)

    ma.generar(tmp_path / "x.mov", info, salida, tramos=[{"inicio": 2.0, "fin": 3.0}], ancho=MW)
    assert pedidos == [(15, 35)]
    f = _leer(salida)
    assert len(f) == 100  # duración completa del original
    assert f[15:35].min() == 101 and f[:15].max() == 0 and f[35:].max() == 0
    assert json.loads((tmp_path / "foco.tramos.json").read_text())["rangos"] == [[15, 35]]

    # el mismo tramo otra vez: no recalcula nada
    ma.generar(tmp_path / "x.mov", info, salida, tramos=[{"inicio": 2.0, "fin": 3.0}], ancho=MW)
    assert pedidos == [(15, 35)]

    # un plan que también usa 6-7 s: calcula solo eso y conserva lo anterior
    ma.generar(tmp_path / "x.mov", info, salida, tramos=[{"inicio": 2.0, "fin": 3.0}, {"inicio": 6.0, "fin": 7.0}], ancho=MW)
    assert pedidos == [(15, 35), (55, 75)]
    f = _leer(salida)
    assert len(f) == 100
    assert f[15:35].min() == 101 and f[55:75].min() == 102
    assert f[35:55].max() == 0 and f[75:].max() == 0
    assert json.loads((tmp_path / "foco.tramos.json").read_text())["rangos"] == [[15, 35], [55, 75]]
    assert not (tmp_path / "foco.tmp.mkv").exists()
