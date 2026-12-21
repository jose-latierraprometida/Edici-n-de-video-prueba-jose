"""Canciones de mentira hechas con numpy: se sabe exactamente dónde cae cada golpe."""
import numpy as np
import pytest

from hofman.sonido import pista
from hofman.sonido.musica import guardar_wav
from hofman.sonido.sintesis import SR

# (compases, nivel, batería completa)
FORMA = [(4, 0.12, False), (8, 0.35, True), (8, 1.0, True), (4, 0.15, False), (8, 1.0, True), (4, 0.2, False)]


def cancion(ruta, bpm=100, inicio=0.37, tiempos=4, forma=FORMA, deriva=0.0, seed=1):
    """Bombo en el 1 (y suave en el 3), caja en los pares, platillo en corcheas y bajo con acorde nuevo cada compás."""
    rng = np.random.default_rng(seed)
    paso, compases = 60 / bpm, sum(f[0] for f in forma)
    x = np.zeros(int((inicio + compases * tiempos * paso * (1 + abs(deriva)) + 1.5) * SR))
    env = lambda d, c: np.exp(-np.arange(int(d * SR)) / SR / c)
    t = lambda d: np.arange(int(d * SR)) / SR
    bombo = np.sin(2 * np.pi * (50 * t(.25) + 4 * (1 - np.exp(-t(.25) * 40)))) * env(.25, .08)
    caja = (rng.normal(size=int(.15 * SR)) * .5 + np.sin(2 * np.pi * 190 * t(.15))) * env(.15, .04)
    plato = np.diff(rng.normal(size=int(.05 * SR) + 1)) * env(.05, .012)
    poner = lambda s, y, g: x.__setitem__(slice(int(s * SR), int(s * SR) + len(y)), x[int(s * SR):int(s * SR) + len(y)] + g * y)
    ahora, unos, inicios, k = inicio, [], [], 0
    for n, nivel, bateria in forma:
        inicios.append(ahora)
        for _ in range(n):
            unos.append(ahora)
            p = paso * (1 + deriva * k / (compases * tiempos))
            f = [110, 87.3, 130.8, 98][(len(unos) - 1) % 4]
            d = p * tiempos
            bajo = sum(np.sin(2 * np.pi * f * m * t(d)) / m for m in (1, 2, 3, 5)) * np.minimum(1, t(d) / .01) * np.exp(-t(d) / 1.5)
            poner(ahora, bajo[:int(d * SR)], .22 * nivel)
            for b in range(tiempos):
                if bateria:
                    if b in (0, 2) and (b == 0 or tiempos == 4):
                        poner(ahora, bombo, nivel * (.9 if b == 0 else .7))
                    else:
                        poner(ahora, caja, .5 * nivel)
                    poner(ahora + p / 2, plato, .2 * nivel)
                poner(ahora, plato, .25 * nivel)
                ahora += p
                k += 1
    guardar_wav(np.stack([x, x], 1) * .5, ruta)
    return np.array(unos), np.array(inicios), paso


def cerca(t, rejilla):
    return float(np.abs(np.asarray(rejilla) - t).min())


@pytest.mark.parametrize("bpm,inicio", [(100, 0.37), (124, 0.0), (76, 1.1), (92.5, 0.2)])
def test_tempo_pulsos_y_unos(tmp_path, bpm, inicio):
    unos, _, paso = cancion(tmp_path / "c.wav", bpm, inicio)
    a = pista.analizar(tmp_path / "c.wav")
    assert abs(a["bpm"] - bpm) < 0.5 and a["pulso_claro"] and a["tiempos"] == 4
    rejilla = unos[0] + np.arange(len(unos) * 4) * paso
    err = np.array([cerca(p, rejilla) for p in a["pulsos"] if unos[0] - .05 < p < rejilla[-1]])
    assert np.percentile(err, 95) < 0.03
    dentro = [u for u in a["unos"] if unos[0] - .05 < u < unos[-1] + .05]
    assert np.mean([cerca(u, unos) < 0.04 for u in dentro]) > 0.95


def test_compas_de_tres(tmp_path):
    unos, _, _ = cancion(tmp_path / "vals.wav", 110, 0.3, tiempos=3)
    a = pista.analizar(tmp_path / "vals.wav")
    assert a["tiempos"] == 3 and np.mean([cerca(u, unos) < 0.04 for u in a["unos"][2:-2]]) > 0.9


def test_sigue_a_una_banda_que_se_va_frenando(tmp_path):
    unos, _, _ = cancion(tmp_path / "viva.wav", 100, 0.3, deriva=0.05)
    a = pista.analizar(tmp_path / "viva.wav")
    assert np.mean([cerca(u, unos) < 0.05 for u in a["unos"][1:-1]]) > 0.9


def test_secciones(tmp_path):
    _, inicios, paso = cancion(tmp_path / "c.wav")
    s = pista.analizar(tmp_path / "c.wav")["secciones"]
    for i in inicios[1:]:
        assert cerca(i, [x["desde"] for x in s]) < 4 * paso + 0.1
    en = lambda t: next(x for x in s if x["desde"] <= t < x["hasta"])["nivel"]
    assert en(inicios[2] + 8) == "fuerte" and en(inicios[3] + 4) != "fuerte" and en(inicios[0] + 4) == "suave"


def test_mejor_parte(tmp_path):
    unos, ini, paso = cancion(tmp_path / "c.wav")
    a = pista.analizar(tmp_path / "c.wav")
    f = pista.mejor_parte(tmp_path / "c.wav", 15, "fuerte", a)
    assert min(abs(f["desde"] - ini[2]), abs(f["desde"] - ini[4])) < 0.05      # entra justo en un coro
    c = pista.mejor_parte(tmp_path / "c.wav", 25, "crece", a)
    assert cerca(c["desde"], unos) < 0.05 and c["desde"] < ini[2] < c["desde"] + 25
    s = pista.mejor_parte(tmp_path / "c.wav", 8, "suave", a)
    assert not any(max(s["desde"], ini[k]) + 1 < min(s["hasta"], ini[k] + 32 * paso) for k in (2, 4))
    for r in (f, c, s):
        assert r["alcanza"] and r["seguro"] and r["hasta"] <= a["dur"] + 0.01
        assert cerca(r["golpe_final"], unos[0] + np.arange(200) * 2 * paso) < 0.05 and r["golpe_final"] < r["hasta"] - 0.3
        assert abs(r["dur_redonda"] / (4 * paso) - round(r["dur_redonda"] / (4 * paso))) < 0.02


def test_preparar_entra_con_el_golpe_y_sale_en_silencio(tmp_path):
    cancion(tmp_path / "c.wav")
    x = pista.preparar(tmp_path / "c.wav", 12.4, salida=tmp_path / "corte.wav")
    assert x.shape == (int(round(12.4 * SR)), 2) and np.isfinite(x).all() and (tmp_path / "corte.wav").exists()
    assert np.abs(x[:20]).max() < 0.01 and np.abs(x[-20:]).max() < 0.01
    assert np.abs(x[:int(.12 * SR)]).max() > 0.6 * np.abs(x).max()      # el primer golpe está completo
    y = pista.preparar(tmp_path / "c.wav", 5, desde=10.0)
    assert len(y) == 5 * SR


def test_cancion_corta_sin_pulso_y_errores(tmp_path):
    cancion(tmp_path / "corta.wav", forma=[(4, 1.0, True)])
    r = pista.mejor_parte(tmp_path / "corta.wav", 30)
    assert not r["alcanza"] and "más corta" in r["motivo"] and r["dur"] < 13
    assert 5 < len(pista.preparar(tmp_path / "corta.wav", 30)) / SR < 13
    n = np.arange(30 * SR) / SR
    ambiente = np.sin(2 * np.pi * 220 * n) * (0.2 + 0.2 * np.sin(2 * np.pi * n / 30 - 1.5))
    guardar_wav(np.stack([ambiente, ambiente], 1), tmp_path / "amb.wav")
    r = pista.mejor_parte(tmp_path / "amb.wav", 8)
    assert not r["seguro"] and "pulso claro" in r["motivo"] and 6 < r["desde"] < 20
    guardar_wav(np.zeros((3 * SR, 2)), tmp_path / "mudo.wav")
    for f in ("mudo.wav", "nada.wav"):
        with pytest.raises(SystemExit):
            pista.analizar(tmp_path / f)
    with pytest.raises(SystemExit):
        pista.mejor_parte(tmp_path / "corta.wav", 5, "otro")
