"""Biblioteca de tomas con videos sintéticos. Vision se reemplaza por respuestas fijas: aquí se prueba lo de Hofman."""
import json
import os
import shutil
import subprocess

import cv2
import numpy as np
import pytest

from hofman import cli_tomas, tomas as T

FPS, W, H = 24, 320, 180


def textura(seed, tono):
    r = np.random.default_rng(seed)
    im = cv2.resize(r.integers(0, 255, (30, 60, 3), np.uint8), (W * 3, H * 2), interpolation=cv2.INTER_NEAREST)
    return cv2.addWeighted(im, 0.5, np.full_like(im, tono), 0.5, 0)


def video(ruta, partes):
    """partes: [(segundos, función i -> imagen BGR)]"""
    datos = b"".join(f(i).astype(np.uint8).tobytes() for s, f in partes for i in range(int(s * FPS)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", str(ruta)], input=datos, check=True)
    return ruta


A, B = textura(1, (40, 60, 200)), textura(2, (200, 120, 40))
fija = lambda im: lambda i: im[90:90 + H, 200:200 + W]
paneo = lambda im, v: lambda i: im[90:90 + H, 20 + int(i * v):20 + int(i * v) + W]
borrosa = lambda im: lambda i: cv2.GaussianBlur(im, (0, 0), 14)[90:90 + H, 200:200 + W]
negra = lambda i: np.zeros((H, W, 3))


def sacudida(im):
    r = np.random.default_rng(5).integers(-70, 70, (400, 2))
    return lambda i: im[90 + r[i // 3, 0]:90 + r[i // 3, 0] + H, 200 + r[i // 3, 1]:200 + r[i // 3, 1] + W]


@pytest.fixture
def sin_vision(monkeypatch):
    monkeypatch.setattr(T, "ayudante", lambda: None)


def test_separa_escenas_y_descarta_lo_que_no_sirve(tmp_path, sin_vision):
    (tmp_path / "v").mkdir()
    video(tmp_path / "v/a.mp4", [(1, negra), (3, fija(A)), (3, paneo(B, 1.0)), (2, sacudida(A)), (2.5, fija(B)), (2, borrosa(B))])
    r = T.leer(tmp_path / "v", tmp_path / "bib", aviso=lambda x: None)
    ts = T.tomas(tmp_path / "bib")
    assert len(ts) == 3 == r["tomas"] and not r["errores"]
    for t, (a, b) in zip(ts, [(1, 4), (4, 7), (9, 11.5)]):
        assert abs(t["desde"] - a) < 0.5 and abs(t["hasta"] - b) < 0.5
        assert t["nitidez"] > 0.1 and 0 < t["calidad"] <= 1 and t["colores"] and t["etiquetas"] == []
    assert [t["movimiento"] for t in ts] == ["fijo", "paneo", "fijo"]
    motivos = {d["motivo"] for d in next(iter(T.cargar(tmp_path / "bib")["videos"].values()))["descartes"]}
    assert {"negro", "movido", "desenfocado"} <= motivos
    assert os.path.exists(r["hojas"][0]) and all(t["hoja"] == "hoja_001.jpg" for t in ts)


def test_no_relee_conserva_descripciones_y_reconoce_movidos(tmp_path, sin_vision, monkeypatch):
    v = tmp_path / "v"; (v / "otra").mkdir(parents=True)
    video(v / "IMG_1.mp4", [(2, fija(A))]); video(v / "otra/IMG_1.mp4", [(2, fija(B))])
    (v / "roto.mov").write_bytes(b"nada"); (v / "._IMG_1.mp4").write_bytes(b"x"); (v / "lejos.mov").symlink_to("/no/existe.mov")
    antes = sorted((p, p.lstat().st_mtime_ns) for p in v.rglob("*"))
    leer = lambda **k: T.leer(v, tmp_path / "bib", aviso=lambda x: None, **k)
    r = leer()
    assert len(r["nuevos"]) == 2 and len(r["errores"]) == 2 and any("disco" in e for e in r["errores"])
    assert antes == sorted((p, p.lstat().st_mtime_ns) for p in v.rglob("*"))     # en la carpeta no se escribe
    (v / "roto.mov").unlink()
    ids = [t["id"] for t in T.tomas(tmp_path / "bib")]
    assert len(set(ids)) == 2
    assert T.describir(tmp_path / "bib", {ids[0]: "perro  corriendo", "no": "x"}) == {"guardadas": 1, "desconocidas": ["no"]}
    with monkeypatch.context() as m:
        m.setattr(T, "_leer_uno", lambda *a: pytest.fail("releyó"))
        assert leer()["iguales"] == 2
        os.utime(v / "IMG_1.mp4")
        assert leer()["iguales"] == 2
        shutil.move(v / "IMG_1.mp4", v / "nuevo.mp4")
        assert leer()["iguales"] == 2 and leer()["hojas"] == []
    assert len(leer(de_nuevo=True)["nuevos"]) == 2
    hallado = T.buscar(tmp_path / "bib", "perros corre")[0]
    assert hallado["archivo"].endswith("nuevo.mp4") and hallado["seguro"] and hallado["disponible"]
    video(v / "nuevo.mp4", [(3, fija(B))])      # otro contenido: la descripción vieja ya no vale
    assert leer()["nuevos"] == ["nuevo.mp4"] and not T.buscar(tmp_path / "bib", "perro")
    assert not list((tmp_path / "bib").glob("*.tmp")) and json.loads((tmp_path / "bib/tomas.json").read_text())


def test_con_vision(tmp_path, monkeypatch):
    (tmp_path / "v").mkdir(); video(tmp_path / "v/a.mp4", [(2, fija(A))])
    monkeypatch.setattr(T, "ayudante", lambda: "x")
    monkeypatch.setattr(T, "_mirar", lambda fs, p: {str(f): {"etiquetas": {"onion": .9, "zzz_rara": .5, "structure": .9}, "caras": [[.5, .5, .2, .4]],
                                                             "manos": 2, "texto": ["Café Capiro"]} for f in fs})
    T.leer(tmp_path / "v", tmp_path / "bib", aviso=lambda x: None)
    t = T.tomas(tmp_path / "bib")[0]
    assert [e["es"] for e in t["etiquetas"]] == ["cebolla", "zzz rara"] and t["caras"] == 1 and t["cara_max"] == .4 and t["manos"] == 2
    for q in ("cebollas", "onion", "manos", "rostro", "capiro", "primer plano"):
        assert T.buscar(tmp_path / "bib", q)[0]["seguro"], q
    assert not T.buscar(tmp_path / "bib", "helicóptero") and not T.buscar(tmp_path / "bib", "de la")


def ficha(i, **k):
    return {"id": i, "desde": 0, "hasta": 3, "dur": 3, "nitidez": .4, "luz": .5, "movimiento": "fijo", "rapidez": 0, "calidad": .5, "colores": [],
            "etiquetas": [], "caras": 0, "cara_max": 0, "manos": 0, "manos_media": 0, "texto": [], "descripcion": ""} | k


def test_buscar_ordena(tmp_path):
    et = lambda **k: [{"en": e, "es": T.ESPANOL[e], "c": c} for e, c in k.items()]
    ts = [ficha("tazones", etiquetas=et(onion=.9, bowl=.9, cutting_board=.8)), ficha("lejana", etiquetas=et(vegetable=.8)),
          ficha("descrita", descripcion="Manos pican una cebolla morada", etiquetas=et(onion=.3)), ficha("carro", etiquetas=et(automobile=.9)),
          ficha("mejor", etiquetas=et(tomato=.5), calidad=.9), ficha("peor", etiquetas=et(tomato=.5), calidad=.3), ficha("mano", movimiento="en mano")]
    (tmp_path / "tomas.json").write_text(json.dumps({"carpetas": [], "videos": {"/x/v.mov": {"forma": "horizontal", "tomas": ts}}}))
    ids = lambda q, **k: [t["id"] for t in T.buscar(tmp_path, q, **k)]
    r = T.buscar(tmp_path, "MANOS PICANDO CEBOLLAS")
    assert r[0]["id"] == "descrita" and r[0]["seguro"] and not next(t for t in r if t["id"] == "tazones")["seguro"]
    assert ids("cebolla") == ["descrita", "tazones", "lejana"] and ids("cortar cebolla")[0] == "descrita"
    assert ids("tomates")[:2] == ["mejor", "peor"] and ids("coche") == ["carro"] and ids("mano") == ["descrita"]
    assert ids("tomate", n=1) == ["mejor"] and ids("tomate", min_s=5) == []


def test_raices():
    for a, b in (("manos", "mano"), ("picando", "picar"), ("tomates", "tomate"), ("tostadas", "tostada"), ("luces", "luz"), ("niñas", "niña"),
                 ("cocinando", "cocinar"), ("flores", "flor"), ("plantas", "planta"), ("comiendo", "comer")):
        assert T.raiz(a) == T.raiz(b), (a, b)
    assert T.raiz("cebolla") != T.raiz("cabello") and len(T.ESPANOL) > 400


def test_carpetas_con_el_mismo_nombre_no_se_mezclan(tmp_path, monkeypatch, sin_vision):
    monkeypatch.setattr(T, "RAIZ", tmp_path)
    for x in "ab":
        (tmp_path / x / "fuente").mkdir(parents=True); video(tmp_path / x / "fuente/v.mp4", [(1, fija(A))])
    r = [T.leer(tmp_path / x / "fuente", aviso=lambda x: None)["biblioteca"] for x in "ab"]
    assert r[0] != r[1] and r[0].endswith("salidas/biblioteca/fuente") and str(T.por_defecto(tmp_path / "b/fuente")) == r[1]


def test_comandos(tmp_path, sin_vision, capsys):
    (tmp_path / "v").mkdir(); video(tmp_path / "v/a.mp4", [(2, fija(A))])
    ir = lambda *a: (cli_tomas.main([*map(str, a)]), capsys.readouterr().out)[1]
    b = ("--biblioteca", tmp_path / "bib")
    assert "1 videos nuevos" in ir("tomas", "leer", tmp_path / "v", *b)
    ir("tomas", "describir", tmp_path / "v", "a_1", "gato dormido", *b)
    assert "a_1" in ir("tomas", "buscar", tmp_path / "bib", "gatos", "--hoja") and (tmp_path / "bib/busqueda.jpg").exists()
    assert "gato dormido" in ir("tomas", "lista", tmp_path / "bib") and ir("tomas", "lista", tmp_path / "bib", "--sin-describir") == ""


@pytest.mark.skipif(not shutil.which("swiftc"), reason="sin swiftc")
def test_vision_de_verdad(tmp_path):
    p = T.ayudante()
    if p is None:
        pytest.skip("Vision no compiló en este Mac")
    im = np.full((400, 900, 3), 255, np.uint8)
    cv2.putText(im, "TIERRA PROMETIDA", (40, 220), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (0, 0, 0), 6)
    cv2.imwrite(str(tmp_path / "a.jpg"), im)
    r = T._mirar([tmp_path / "a.jpg", tmp_path / "no.jpg"], p)
    assert len(r) == 1 and "PROMETIDA" in " ".join(r[str(tmp_path / "a.jpg")]["texto"]).upper()
