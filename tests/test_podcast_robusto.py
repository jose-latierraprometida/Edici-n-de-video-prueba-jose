"""El podcast con cámaras, archivos y grabaciones que no son los de siempre."""
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from hofman.audio.leer import leer_audio
from hofman.color import lut, proceso
from hofman.podcast import carpeta as cp, montaje as mo, multicam as mc, voz

SR = voz.SR


def _ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def _f(nombre, reloj=0.0, dur=1800.0, carpeta="/a", modelo="?", **k):
    gp = cp._gopro(Path(nombre).stem)
    num = gp[0] if gp else int("".join(c for c in Path(nombre).stem.split("_")[-1] if c.isdigit()) or 0)
    return {"archivo": f"{carpeta}/{nombre}", "nombre": nombre, "bytes": 100, "duracion": dur, "reloj": reloj, "audio": True,
            "modelo": modelo, "prefijo": "GOPRO" if gp else nombre[0], "numero": num, "editado": False,
            **({"capitulo": gp[1]} if gp else {}), **k}


def _ruido(seg, sr, semilla):
    r = np.random.default_rng(semilla)
    return (r.normal(0, .2, int(seg * 8) * (sr // 8)) * np.repeat(r.random(int(seg * 8)) ** 2, sr // 8)).astype(np.float32)


# ---- carpeta

@pytest.mark.parametrize("a, b", [
    (_f("C0001.MP4"), _f("C0001.MP4", 3, carpeta="/b", bytes=90)),
    (_f("IMG_1200.MOV", modelo="iPhone 17 Pro"), _f("IMG_1500.MOV", 4, modelo="iPhone 17 Pro", bytes=90))])
def test_dos_camaras_iguales_no_son_una_copia(monkeypatch, a, b):
    monkeypatch.setattr(cp, "_huella", lambda p: p)
    monkeypatch.setattr(cp, "_misma_toma", lambda f, g, env=None: False)
    assert cp._quitar_duplicados([a, b]) == []
    cp.camaras([a, b])
    assert a["camara"] != b["camara"]


def test_cada_tarjeta_sigue_en_su_camara():
    fs = [_f(n, r, 600, c) for c in ("/a", "/b") for n, r in (("C0001.MP4", 0), ("C0002.MP4", 700))]
    cp.camaras(fs)
    assert fs[0]["camara"] == fs[1]["camara"] != fs[2]["camara"] == fs[3]["camara"]


def test_la_copia_exportada_se_reconoce_por_la_imagen(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.mp4", "b.mp4", "c.mp4"))
    _ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=4", "-preset", "ultrafast", a)
    _ff("-i", a, "-vf", "scale=160:90", "-crf", "30", "-preset", "ultrafast", b)
    _ff("-i", a, "-vf", "hflip", "-preset", "ultrafast", c)
    f = lambda p: _f(p.name, 0, 4.0, str(tmp_path))
    assert cp._misma_toma(f(a), f(b)) and not cp._misma_toma(f(a), f(c))


def test_capitulos_de_gopro_son_una_sola_camara():
    fs = [_f("GH010123.MP4", 0, 500), _f("GH020123.MP4", 0, 500), _f("GH030123.MP4", 0, 90), _f("GH010124.MP4", 2000, 60)]
    cp._capitulos(fs)
    cp.camaras(fs)
    assert [f["reloj"] for f in fs] == [0, 500, 1000, 2000] and len({f["camara"] for f in fs}) == 1


@pytest.fixture(scope="module")
def set_con_relojes_malos(tmp_path_factory):
    d = tmp_path_factory.mktemp("set") / "Jose's podcast"
    d.mkdir()
    base = _ruido(140, 16000, 1)
    otro = _ruido(70, 16000, 7)

    def graba(nombre, x, hora, fuente):
        w = d / "x.f32"
        w.write_bytes(x.tobytes())
        _ff("-f", "lavfi", "-i", f"{fuente}=s=64x36:r=5", "-f", "f32le", "-ar", "16000", "-ac", "1", "-i", w, "-shortest",
            "-preset", "ultrafast", "-metadata", f"creation_time={hora}", d / nombre)
        w.unlink()
    graba("IMG_1001.MOV", base, "2026-12-01T10:00:00Z", "testsrc2")
    graba("C0001.MP4", base[5 * 16000:], "2026-12-01T17:00:05Z", "smptebars")     # la misma sesión, reloj 7 h corrido
    graba("MVI_0009.MP4", otro, "2026-11-20T09:00:00Z", "rgbtestsrc")             # de verdad es de otro día
    (d / "ZOOM0001.WAV").write_bytes(b"x")
    return d


def test_el_audio_manda_sobre_un_reloj_malo(set_con_relojes_malos, tmp_path):
    r = cp.leer(set_con_relojes_malos, tmp_path, avisar=lambda *_: None)
    assert len(r["bloques"]) == 1
    pos = {f["nombre"]: f["pos"] for f in r["bloques"][0]["clips"]}
    assert set(pos) == {"IMG_1001.MOV", "C0001.MP4"} and abs(pos["C0001.MP4"] - pos["IMG_1001.MOV"] - 5) < 0.003
    motivos = {f["nombre"]: f["motivo"] for f in r["descartados"]}
    assert motivos["MVI_0009.MP4"] == "grabado otro día" and "solo audio" in motivos["ZOOM0001.WAV"]
    json.loads((tmp_path / "carpeta.json").read_text())


def test_video_girado_se_mide_como_se_ve(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    _ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=0.5", "-preset", "ultrafast", a)
    _ff("-display_rotation", "90", "-i", a, "-c", "copy", b)
    assert [(f["ancho"], f["alto"]) for f in (cp.ficha(a), cp.ficha(b))] == [(320, 180), (180, 320)]
    # y el recorte calculado con esas medidas sirve en ffmpeg tal como lo usa el montaje
    _ff("-i", b, "-filter_complex", "[0:v:0]crop=180:100:0:200[o]", "-map", "[o]", "-frames:v", "1", "-f", "null", "-")


# ---- sonido

def test_audio_que_entra_despues_que_la_imagen(tmp_path):
    v = tmp_path / "v.mov"
    _ff("-f", "lavfi", "-i", "testsrc2=s=64x64:r=10:d=3", "-itsoffset", "0.5", "-f", "lavfi", "-i", "sine=1000:d=2.5",
        "-preset", "ultrafast", "-c:a", "pcm_s16le", v)
    empieza = lambda **k: int(np.argmax(np.abs(leer_audio(v, 16000, 1, **k)[:, 0]) > .05)) / 16000
    assert abs(empieza() - .5) < .002 and abs(empieza(desde=.2, duracion=2) - .3) < .002


def test_por_pedazos_suena_igual_que_entero(monkeypatch):
    x = np.stack([_ruido(20, SR, 1), _ruido(20, SR, 2)], 1)
    hay = np.ones(2001, bool)
    hay[500:900] = False
    entero = voz.mezclar_canales(x)[0], voz.calidad(x[:, 0], hay)
    monkeypatch.setattr(voz, "TROZO", voz.MARCO * 7)
    y, sep = voz.mezclar_canales(x)
    assert sep and y.dtype == np.float32 and np.allclose(y, entero[0], atol=1e-6)
    assert voz.calidad(x[:, 0], hay) == entero[1] == voz.calidad(x[:, 0][np.repeat(hay, voz.MARCO)[:len(x)]])


def _dos_personas():
    a, b = _ruido(120, SR, 1), _ruido(120, SR, 2)
    turno = np.repeat(np.arange(12) % 2, 10 * SR)
    r = np.random.default_rng(5)
    return a * (turno == 0), b * (turno == 1), turno, [r.normal(0, 2e-4, len(a)).astype(np.float32) for _ in range(2)]


def _elegir(monkeypatch, pistas, **k):
    monkeypatch.setattr(voz, "leer_audio", lambda f, sr, c=None: pistas[f][:, None])
    clips = [{"archivo": f, "camara": i, "pos": 0.0, "ppm": 0.0, "audio": True, "sincronia": "audio", "error_ms": 1.0, **k}
             for i, f in enumerate(pistas)]
    return voz.elegir(clips, 120.0)


def test_microfono_de_cada_persona_en_su_camara(monkeypatch):
    a, b, turno, (r1, r2) = _dos_personas()
    x, inf = _elegir(monkeypatch, {"1": a + .1 * b + r1, "2": b + .1 * a + r2})
    assert inf["mezcla"] == [0, 1] or inf["mezcla"] == [1, 0]
    nivel = lambda z, q: np.sqrt((z[turno == q] ** 2).mean())
    assert .7 < nivel(x, 0) / nivel(a, 0) < 1.4 and .7 < nivel(x, 1) / nivel(b, 1) < 1.4


def test_microfonos_de_camara_no_se_mezclan(monkeypatch):
    a, b, _, (r1, r2) = _dos_personas()
    pistas = {"1": a + .6 * b + r1, "2": b + .6 * a + r2}          # los dos oyen a todos
    assert "mezcla" not in _elegir(monkeypatch, pistas)[1]
    a, b, _, (r1, r2) = _dos_personas()                              # separados, pero sin sincronía firme
    assert "mezcla" not in _elegir(monkeypatch, {"1": a + r1, "2": b + r2}, error_ms=None)[1]


# ---- montaje

def _clip(cam, pos, dur, n="x"):
    return {"camara": cam, "pos": pos, "duracion": dur, "nombre": f"{n}{pos}"}


def _planos(clips, dur, cams=(0,), gen=()):
    n = int(dur * 10)
    C = mo.cobertura(clips, {c: i for i, c in enumerate(cams)}, n)
    tr = mo.a_cuadros(mo.quitar_huecos([(0.0, dur - .3)], clips), 24000 / 1001)
    cam = mo.pintar(np.zeros(n, int), [np.full(n, .05)], np.ones(n, bool), [0], list(gen), C, tr[0][0], tr[-1][1])
    return tr, mo.con_archivo(mo.armar(cam, tr, C, list(gen)), clips, list(cams), list(gen))


def test_una_camara_que_parte_la_toma_en_dos_archivos():
    clips = [_clip(0, 0.0, 300.0), _clip(0, 300.03, 300.0)]
    tr, pl = _planos(clips, 600.0)
    assert len(tr) == 1 and pl[-2]["clip"] is clips[0] and pl[-1]["clip"] is clips[1]
    assert pl[-2]["fin"] == pl[-1]["inicio"] == 300.03 and pl[-1]["sigue"] and not any(p.get("salto") for p in pl)
    assert abs(sum(p["fin"] - p["inicio"] for p in pl) - (tr[0][1] - tr[0][0])) < 1e-6


@pytest.mark.parametrize("hueco", (0.13, 0.5, 0.51, 3.0))
def test_donde_nadie_grababa_se_corta(hueco):
    clips = [_clip(0, 0.0, 300.0), _clip(0, 300.0 + hueco, 300.0)]
    tr, pl = _planos(clips, 600.0 + hueco)
    assert len(tr) == 2 and all(p["clip"] for p in pl)
    # con otra cámara grabando no hay hueco
    igual = [(0.0, 500.0)]
    assert mo.quitar_huecos(igual, clips + [_clip(1, 0.0, 600.0)]) is igual


# ---- quién habla

def _bocas(n=6000):
    r = np.random.default_rng(4)
    turno = np.repeat(r.integers(0, 2, n // 50), 50)
    gesto = np.convolve(np.abs(r.normal(.06, .05, n)), np.ones(4) / 4, "same")
    return turno, np.where(turno == 0, gesto, .004) + r.normal(0, .001, n), np.where(turno == 1, gesto, .004) + r.normal(0, .001, n), r


def test_la_misma_persona_desde_dos_angulos():
    turno, a, b, r = _bocas()
    a2 = a * r.uniform(.8, 1.2, len(a))
    v = np.ones(len(a), bool)
    assert mc.personas_de([a, b, a2], v) == [[0, 2], [1]] and mc.personas_de([a, b], v) == [[0], [1]]
    q = mc.hablantes([a, b, a2], v)
    assert set(q) <= {-1, 0, 1} and (q[turno == 0] == 0).mean() > .8
    # una sola persona, dos ángulos: antes salía «nadie habla» y casi todo en la primera cámara
    q = mc.hablantes([a, a2], v)
    cam = mo.pintar(q, [a, a2], v, [0, 1], [], np.ones((2, len(a)), bool))
    assert (q == 0).mean() > .4 and .2 < (cam == 1).mean() < .6


def test_primer_plano_solo_no_muestra_a_quien_calla():
    n = 1200
    m, v = np.full(n, .05), np.ones(n, bool)
    m[500:700] = .004                            # 20 s de voz con la boca quieta: pregunta alguien sin cámara
    q = mc.hablantes([m], v)
    assert (q[510:690] == -1).all() and (q[:490] == 0).all()
    cam = mo.pintar(q, [m], v, [0], [1], np.ones((2, n), bool))
    assert (cam[510:690] == 1).all() and (cam[200:400] == 0).all()


def test_reacciona_quien_escucha_y_no_quien_habla():
    q = np.r_[np.zeros(600, int), np.full(600, 2)]
    movs = [np.full(1200, .01), np.full(1200, .02), np.full(1200, .01)]
    re = [p["cam"] for p in mc.planos(q, True, movs) if p.get("reaccion")]
    assert re and set(re) == {1}


# ---- rutas y LUT

def test_carpeta_con_apostrofo(tmp_path):
    d = tmp_path / "Jose's pod, [1]; año:2"
    d.mkdir()
    _ff("-f", "lavfi", "-i", "testsrc2=s=64x64:r=10:d=0.3", "-preset", "ultrafast", d / "a.mp4")
    l = lut.escribir_cube(d / "l.cube", lut.rejilla(2), 2, 'Cálido "ñ"')
    assert lut.leer_cube(l)[1].shape == (8, 3)
    f = proceso.cadena_color([l], None, None)
    _ff("-i", d / "a.mp4", "-vf", f, "-f", "null", "-")
    _ff("-i", d / "a.mp4", "-filter_complex", f"[0:v:0]{f}[o]", "-map", "[o]", "-f", "null", "-")
    (d / "lista.txt").write_text(proceso.linea_concat(d / "a.mp4") * 2)
    _ff("-f", "concat", "-safe", "0", "-i", d / "lista.txt", "-c", "copy", d / "b.mp4")


def test_las_rutas_normales_no_cambian_el_filtro():
    """Los planos ya hechos se reconocen por el texto del filtro: con otra letra habría que repetirlos."""
    assert proceso._esc(Path("/Volumes/BACKUP JOSE/ep, 2/l.cube")) == "'/Volumes/BACKUP JOSE/ep, 2/l.cube'"
    assert proceso.linea_concat(Path("/x y/a.mp4")) == "file '/x y/a.mp4'\n"
