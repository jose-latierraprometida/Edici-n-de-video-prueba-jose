import argparse
import re
import subprocess

import pytest

from hofman import animar as an


def W(frase, paso=0.4, desde=1.0):
    out, t = [], desde
    for w in frase.split():
        out.append({"texto": w, "inicio": round(t, 3), "fin": round(t + paso * 0.8, 3)})
        t += paso
    return out


def pedir(cuando, tipo="PalabraGigante", **x):
    return {"cuando": cuando, "tipo": tipo, "props": x.pop("props", {"texto": "Hola"}), **x}


def test_encuentra_sin_tildes_mayusculas_ni_signos():
    c = an.plan(W("Bueno, ¡Tres Pasós! y ya"), [pedir("tres pasos")])[0]
    assert c["palabra"] == 1.4 and c["inicio"] == pytest.approx(1.4 - an.ADELANTO)


def test_numeros_en_letras_o_cifras():
    assert an.plan(W("son 3 pasos y el 20% más"), [pedir("tres pasos")])[0]["palabra"] == 1.4
    assert an.plan(W("son 3 pasos y el 20% más"), [pedir("veinte por ciento")])[0]["palabra"] == 3.0


def test_tolera_una_letra_y_avisa():
    c = an.plan(W("vamos a la cosecha juntoz hoy"), [pedir("cosecha juntos")])[0]
    assert c["palabra"] == 2.2 and "no está igual" in c["avisos"][0]


def test_aparicion():
    ws = W("la casa es la casa")
    assert an.plan(ws, [pedir("la casa", aparicion=2)])[0]["palabra"] == 2.2
    with pytest.raises(SystemExit, match="solo se dice 2 veces"):
        an.plan(ws, [pedir("la casa", aparicion=3)])


def test_error_claro_con_lo_mas_parecido():
    with pytest.raises(SystemExit, match="No encuentro «sembrar tomates».*sembrar"):
        an.plan(W("hoy vamos a sembrar todos"), [pedir("sembrar tomates")])


def test_cada_elemento_entra_cuando_se_nombra():
    ws = W("tres ideas escuchar primero de ahí ordenar la casa y compartir con todos")
    c = an.plan(ws, [pedir("tres ideas", "Tarjetas", props={"texto": "Tres ideas", "items": [
        "Escuchar primero", {"titulo": "Ordenar"}, {"titulo": "Regalar", "cuando": "compartir"}]})])[0]
    assert c["tiempos"] == [1.8, 3.4, 5.0]
    assert all("cuando" not in x for x in c["props"]["items"])


def test_elemento_que_no_se_oye_se_reparte_y_avisa():
    ws = W("tres ideas escuchar primero de ahí ordenar la casa")
    c = an.plan(ws, [pedir("tres ideas", "Pasos", props={"texto": "Ideas", "pasos": ["Escuchar", "Respirar hondo", "Ordenar"]})])[0]
    assert c["tiempos"][0] < c["tiempos"][1] < c["tiempos"][2] == 3.4 and "Respirar hondo" in c["avisos"][0]


def test_sin_titulo_la_capa_espera_al_primer_elemento():
    c = an.plan(W("antes todo era siempre correr y ahora calma"), [pedir("antes todo", "Comparacion", props={
        "izquierda": "Correr", "derecha": "Calma"})])[0]
    assert c["tiempos"] == [2.6, 3.8] and c["inicio"] == pytest.approx(2.6 - an.ADELANTO)


def test_cita_palabra_por_palabra():
    ws = W("dice que lo que se hace despacio se queda")
    c = an.plan(ws, [pedir("lo que se hace", "Cita", props={"texto": "«Lo que se hace, despacio, se queda»"})])[0]
    assert c["tiempos"] == pytest.approx([1.8, 2.2, 2.6, 3.0, 3.4, 3.8, 4.2]) and not c["avisos"]
    c = an.plan(ws, [pedir("lo que se hace", "Cita", props={"texto": "Lo que se hace lento se queda"})])[0]
    assert "lento" in c["avisos"][0]


def test_no_se_pisan():
    ws = W("uno " * 5 + "arriba " + "dos " * 5 + "abajo " + "tres " * 10)
    a, b = an.plan(ws, [pedir("abajo"), pedir("arriba", dura=9)], duracion=12)
    assert a["frase"] == "arriba" and a["fin"] <= b["inicio"] and b["fin"] <= 12
    with pytest.raises(SystemExit, match="se pisan"):
        an.plan(W("hola mundo grande"), [pedir("hola"), pedir("mundo")])


def test_textos_nunca_inventados():
    with pytest.raises(SystemExit, match="falta «items»"):
        an.plan(W("hola mundo"), [pedir("hola", "Tarjetas", props={})])
    with pytest.raises(SystemExit, match="no conoce titulo"):
        an.plan(W("hola mundo"), [pedir("hola", "Cifra", props={"valor": 3, "titulo": "x"})])
    c = an.plan(W("esto es ¡Constancia! pura"), [pedir("constancia", props={})])[0]
    assert c["props"]["texto"] == "Constancia" and c["props"]["subtexto"] == ""
    # todo lo que el catálogo trae de muestra tiene su valor vacío aquí, para que nunca salga en un video
    indice = (an.REMOTION / "src/mg/index.ts").read_text(encoding="utf-8")
    for tipo, x in an.TIPOS.items():
        muestra = re.search(rf'"MG-{tipo}".*?ejemplo: {{(.*?)}} }},\n', indice, re.S).group(1)
        claves = set(re.findall(r"(?:^|[ {])(\w+):", re.sub(r"\[.*?\]|{.*?}", "0", muestra, flags=re.S)))
        assert claves <= set(an.COMUNES) | set(x["valores"]) | {"duracion_s", "golpe", "tiempos"}, tipo


def test_estilo_de_la_marca():
    e = an.estilo_marca({"colores": {"a": "#101820", "b": "#F2EFE8", "acento": "#C8E0D0"}, "tipografia": {"titulos": "Inter"},
                         "subtitulos": {"posicion_y": 0.7}}, True)
    assert (e["color"], e["acento"], e["superficie"], e["titulos"]) == ("#F2EFE8", "#C8E0D0", "#101820", "Inter")
    assert e["piso"] == 0.645
    assert an.estilo_marca({"colores": {"principal": "#000000"}}, False)["acento"] == "#F4D3B4"  # negro no se leería


def test_poner_cae_en_el_cuadro_exacto_y_no_toca_el_audio(tmp_path):
    fps = "24000/1001"
    video, capa, salida = tmp_path / "v.mp4", tmp_path / "c.mov", tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=gray:s=160x90:r={fps}:d=3", "-f", "lavfi", "-i", "sine=440:d=3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(video)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=white:s=160x90:r={fps}", "-frames:v", "10",
                    "-pix_fmt", "yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444", str(capa)], check=True)
    an.poner(video, [{"tipo": "Cifra", "archivo": str(capa), "cuadro": 20, "cuadros": 10}], salida, borrador=True)
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(salida), "-vf", "scale=1:1,format=gray", "-f", "rawvideo", "-"],
                           capture_output=True, check=True).stdout
    assert [i for i, x in enumerate(crudo) if x > 200] == list(range(20, 30))
    md5 = [subprocess.run(["ffmpeg", "-v", "error", "-i", str(x), "-map", "0:a", "-c", "copy", "-f", "md5", "-"], capture_output=True,
                          check=True).stdout for x in (video, salida)]
    assert md5[0] == md5[1]
    with pytest.raises(SystemExit, match="mismo video"):
        an.poner(video, [], video)


def test_la_persona_queda_delante_de_la_palabra(tmp_path):
    video, capa, masc, salida = (tmp_path / x for x in ("v.mp4", "c.mov", "m.mkv", "s.mp4"))
    def crear(fuente, ruta, *enc):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", fuente, *enc, str(ruta)], check=True)
    crear("color=gray:s=160x90:r=30:d=1", video, "-pix_fmt", "yuv420p", "-c:v", "libx264")
    crear("color=white:s=160x90:r=30:d=0.5", capa, "-pix_fmt", "yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444")
    crear("color=black:s=160x90:r=30:d=0.5,drawbox=x=0:y=0:w=80:h=90:c=white:t=fill", masc, "-pix_fmt", "gray", "-c:v", "ffv1")
    an.poner(video, [{"tipo": "PalabraGigante", "archivo": str(capa), "mascara": str(masc), "cuadro": 5, "cuadros": 15}], salida, borrador=True)
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(salida), "-vf", "select='eq(n,10)',format=gray", "-frames:v", "1",
                            "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    izquierda, derecha = crudo[45 * 160 + 30], crudo[45 * 160 + 130]
    assert abs(izquierda - 128) < 8 and derecha > 225


def test_comando_registrado():
    from hofman.cli_animar import registrar
    p = argparse.ArgumentParser()
    registrar(p.add_subparsers())
    a = p.parse_args(["animar", "v.mp4", "--pedidos", "x.json", "--borrador"])
    assert a.f.__name__ == "cmd_animar" and a.borrador
