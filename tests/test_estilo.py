import subprocess

from hofman.estilos.analizar import cortes, ritmo


def test_ritmo_cuenta_planos():
    r = ritmo([2.0, 5.0], 9.0)
    assert r["cortes"] == 2 and r["plano_mediano_s"] == 3.0 and r["cortes_por_minuto"] == 13.3


def test_detecta_un_corte(tmp_path):
    v = tmp_path / "dos_planos.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=320x240:d=1:r=25",
                    "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1:r=25", "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", str(v)], check=True)
    t = cortes(v)
    assert len(t) == 1 and abs(t[0] - 1.0) < 0.1
