"""Revelado final: película sutil, pieles sin amarillo ni palidez, y sin saltos entre planos vecinos."""
import subprocess

import numpy as np

from hofman.color import piel as pl
from hofman.color.lut import leer_cube
from hofman.color.pelicula import pelicula
from hofman.podcast import revelado as rv

AJ = {"croma": 30.5, "tono": 49.0, "pelicula": .6}


def _por(cubo, v):
    k, tabla = leer_cube(cubo)
    i = np.clip(np.round(np.asarray(v) * (k - 1)).astype(int), 0, k - 1)
    return tabla[i[2] * k * k + i[1] * k + i[0]]


def _lab(L, c, h):
    return pl.de_lab(np.array([L, c * np.cos(np.radians(h)), c * np.sin(np.radians(h))]))


def test_pelicula_no_mueve_los_extremos_y_es_ordenada():
    g = np.repeat(np.linspace(0, 1, 33)[:, None], 3, axis=1)
    x = pelicula(g, .6)
    assert np.abs(x[0] - g[0]).max() < .03 and np.abs(x[-1] - g[-1]).max() < .03
    assert (np.diff(x.mean(axis=1)) >= -1e-6).all()
    assert np.abs(x - g).max() < .08                      # sutil


def test_acerca_pieles_distintas_sin_igualarlas_del_todo(tmp_path):
    amarilla, palida = (52., 36., 54.), (52., 27., 50.)
    r = []
    for m in (amarilla, palida):
        L, a, b = pl.a_lab(_por(rv.lut(m, AJ, tmp_path), _lab(*m)))
        r.append((np.hypot(a, b), np.degrees(np.arctan2(b, a))))
    assert abs(r[0][0] - r[1][0]) < 6 and abs(r[0][1] - r[1][1]) < 5
    assert all(26 < c < 38 for c, _ in r)


def test_suavizar_quita_el_plano_raro_y_rellena_el_que_no_tiene_cara():
    m = [(50, 31, 50), (50, 31, 50), (50, 40, 60), None, (50, 31, 50), (50, 31, 50)]
    s = rv.suavizar(m)
    assert all(abs(x[1] - 31) < .1 for x in s)
    assert rv.suavizar([None, None]) == [rv.TIPICA] * 2


def test_pasar_conserva_los_cuadros(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24000/1001", "-frames:v", "30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(a)], check=True)
    rv.pasar([(a, b, rv.lut(None, AJ, tmp_path))])
    n = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries", "stream=nb_read_packets",
                        "-of", "csv=p=0", str(b)], capture_output=True, text=True).stdout.strip().strip(",")
    assert n == "30"
