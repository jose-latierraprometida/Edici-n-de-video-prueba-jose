"""Sonido de un testimonio de la marca: piano a la medida del reel, cuerdas, destellos en las palabras grandes, lápiz del cierre y pájaros.
Uso: python sonido.py CARPETA_DEL_REEL VIDEO MUNDO HERRAMIENTAS   (MUNDO: una pieza de sonido/melancolia.py, distinta en cada reel)
   (HERRAMIENTAS: carpeta con `toca` y cinta.png)
Deja CARPETA/final.mp4 (calidad completa) y CARPETA/celular.mp4."""
import json, random, subprocess, sys
from pathlib import Path
import numpy as np
from hofman.reels import detras as dt, subtitulos as st
from hofman.sonido.ambiente import ambiente
from hofman.sonido.cine import SR, banda, cuerdas
from hofman.sonido.escritura import trazos
from hofman.sonido.foley import aire
from hofman.sonido import melancolia as mel
from hofman.sonido.musica import a_rms, guardar_wav
from hofman.sonido.sintesis import hz, reverb
from hofman.sonido.limpieza import aislada
from hofman.sonido.mezcla import mezclar
from hofman.reels.cinta import poner
from PIL import Image

D, VIDEO, M, H = Path(sys.argv[1]), Path(sys.argv[2]), mel.MUNDOS[sys.argv[3]], Path(sys.argv[4])
T = D / "sonido"; T.mkdir(exist_ok=True)
plan = json.loads((D / "plan.json").read_text())["tramos"]
portal = json.loads((D / "portal.json").read_text()); tc = portal["tc"]
O = sum(t["fin"] - t["inicio"] for t in plan) - portal["solape"]
DUR = round(O + len(tc) / 30 + .08, 3); n = int(DUR * SR)
k = lambda f: round(O + next(i for i, x in enumerate(tc) if x * 30 >= f) / 30, 3)
# cuadros del cierre en que se escribe cada renglón (medidos en el cierre de 12 s del 21 dic 2026)
Z = {"RETIRO": (53, 66), "SANACIÓN": (68, 82), "DEL NIÑO": (82, 100), "INTERIOR": (100, 114), "ORIENTE ANTIOQUEÑO": (148, 180),
     "26 O 27 DICIEMBRE": (194, 220), "—": (256, 266), "RESERVA TU LUGAR": (266, 280), "BY COLOREANDO": (284, 300)}
titulos, fechas = ("SANACIÓN", "DEL NIÑO", "INTERIOR"), ("ORIENTE ANTIOQUEÑO", "26 O 27 DICIEMBRE", "RESERVA TU LUGAR")
if "renglones" in portal:      # otro cierre: sus renglones y tiempos van en portal.json
    Z, titulos, fechas = portal["renglones"], portal["titulos"], portal["fechas"]
E = {a: (k(x), k(y)) for a, (x, y) in Z.items()}
CINTA = D / "cinta.png" if (D / "cinta.png").exists() else H / "cinta.png"      # un reel puede traer su propia cinta

# ---- la partitura: el compás se estira un poco para que el cierre entre justo en su acorde
R = random.Random(len(M.nombre) * 7 + M.tonica); T0 = .35; CLASE = list(mel.MUNDOS).index(M.nombre)
part = mel.partitura(M, DUR, T0, O - 1.2 - T0, CLASE); comp = part["compases"]; ini = [x[0] for x in comp]
L = []
for t, p, v, d in part["piano"]: L += [(max(t, 0), 144, p, int(max(18, min(100, v)))), (max(t, 0) + d, 128, p, 0)]
for i, t in enumerate(ini): L += [(max(t - .03, 0), 176, 64, 0), (t + .09, 176, 64, 127)]

# ---- destellos: en las palabras grandes, el título de detrás, el arco y los renglones del cierre
W = st.palabras_en_salida(json.loads((D / "transcripcion.json").read_text())["palabras"], plan)
grupos = json.loads((D / "grupos.json").read_text())
def alt(t, lo=76):
    i = max(j for j, x in enumerate(ini) if x <= max(t, T0) + .05); pc = mel.clases(M, comp[i][1]); return [p for p in range(lo, 102) if p % 12 in pc]
G = [(0, 176, 64, 127)]
def g(t, p, v, d=2.5): G.append((t, 144, p, max(18, v + R.randint(-3, 3)))); G.append((t + d, 128, p, 0))
def arpegio(t, m=6, paso=.13, v=30, lo=69):
    for i, p in enumerate(alt(t, lo)[:m]): g(t + i * paso, p, v + i * 2)
for q in grupos:
    w = [x for x in q["palabras"] if not x.get("chica")]
    if q.get("acento") and w: t = w[0]["inicio"]; h = alt(t); g(t + .06, h[0], 36); g(t + .2, h[2], 30)
tit = dt.ubicar(dt.leer(D / "detras.txt"), W, plan); arc = dt.ubicar([x.split() for x in dt.leer_arcos(D / "detras.txt")], W, plan)
for x in tit: arpegio(x["inicio"] - .08, 3, .09, 36, 74)
for x in arc: arpegio(x["inicio"], 6, .15, 28)
arpegio(O + .06, 8, .16, 30)
for q in titulos: g(E[q][0], alt(E[q][0])[0], 32)
for q, j, v in zip(fechas, (1, 2, 3), (40, 36, 32)): g(E[q][0], alt(E[q][0])[j], v)

def tocar(notas, nombre):
    notas.sort(key=lambda x: (x[0], x[1] != 176)); txt = "\n".join(f"{max(t, 0):.4f} {a} {p} {v}" for t, a, p, v in notas) + "\n"
    (T / f"{nombre}.txt").write_text(txt); f = open(T / f"{nombre}.txt")
    return subprocess.Popen([str(H / "toca"), "Vds9", "RoCl", str((T / f"{nombre}.wav").resolve()), str(int(DUR + 4))], stdin=f, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=H)
ps = [tocar(L, "tema"), tocar(G, "destellos")]
for p in ps: p.wait(timeout=DUR + 45)

def lee(p, ac=2):
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", str(ac), "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout, np.float32).astype(float)
    x = x.reshape(-1, ac)[:n]; return np.pad(x, ((0, n - len(x)), (0, 0)))
cu = np.zeros((n, 2)); gui = np.zeros((n, 2)); che = np.zeros((n, 2)); rn = np.random.default_rng(CLASE)
f_de = lambda p: 440 * 2 ** ((p - 69) / 12)
def pon(b, x, t, pan=0.0):
    j = max(0, int(t * SR)); x = x[: max(0, n - j)]; b[j: j + len(x), 0] += x * (1 - pan) * .7; b[j: j + len(x), 1] += x * (1 + pan) * .7
nB = len(comp) - 4
for i, (t, a, e) in enumerate(comp):
    if i == 0: continue
    fza = .25 + .75 * i / nB if i < nB else [.8, .6, .55, .45][i - nB]
    d = (ini[i + 1] - t + 1.3) if i < len(comp) - 1 else DUR - t
    for j, q in enumerate(sorted(mel.acompana(M, a)[2:])): pon(cu, banda(cuerdas([f_de(q + (12 if q < 52 else 0))], d, .28, 1.1, seed=i * 5 + j), 110, 4200) * fza, t - .35, (-.45, 0, .45)[j])
for t, p, v, d in part["guitarra"]: pon(gui, mel.guitarra(f_de(p), d + .6, min(.95, v / 62), rn), t, .12 * ((p % 5) - 2))
for i, (t, p, v, d) in enumerate(part["chelo"]): pon(che, banda(cuerdas([f_de(p)], d + .5, .34, .38, seed=90 + i), 70, 3000) * v, t, -.1)
tema = lee(T / "tema.wav"); assert np.abs(tema).max() > .01, "el piano salió mudo"
suma = a_rms(reverb(banda(tema, 38, M.brillo), 2.8, .27), -21 if M.mano == "piano" else -24)[:n]
if part["guitarra"]: suma += a_rms(reverb(banda(gui, 70, 5200), 2.2, .2), -22)[:n]
if part["chelo"]: suma += a_rms(reverb(che, 3.0, .34), -22.5 if M.canta == "chelo" else -27)[:n]
t = np.arange(n) / SR; fin = np.clip((DUR - .05 - t) / 1.5, 0, 1)[:, None] ** 1.2
m = mel.cinta_vieja(suma + a_rms(reverb(cu, 3.2, .45), -29 + 20 * np.log10(M.cuerdas))[:n], M.cinta) * fin
e = a_rms(reverb(lee(T / "destellos.wav"), 3.4, .5, seed=8), -33)[:n]
for tt, d in [(x["inicio"] - .4, .7) for x in tit] + [(O - .24, 1.5)]:
    x = aire(d, 260, 1900, seed=3, lado=.4) * .10; i = int(tt * SR); e[i: i + len(x)] += x[: n - i]
roce = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", "/Library/Application Support/Native Instruments/Massive X/Noisetables/Friction/Paper.wav",
                                     "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
fz = portal.get("fuerza") or {"RETIRO": .55, "26 O 27 DICIEMBRE": .8, "—": .5, "RESERVA TU LUGAR": .6, "BY COLOREANDO": .35}
lap = reverb(trazos([(a, *v, fz.get(a, 1)) for a, v in E.items()], DUR, roce, seed=5) * .2, .7, .12)[:n]; e[: len(lap)] += lap
aves = ambiente(DUR, -46)[:n] * np.interp(t, [O, O + 2], [1, .6])[:, None]; e = e * fin; e[: len(aves)] += aves / .8
guardar_wav(m / max(1, np.abs(m).max() / .9), T / "musica.wav"); guardar_wav(e, T / "efectos.wav")
mezclar(VIDEO, T / "musica.wav", T / "efectos.wav", T / "mezcla.mp4", .6, .8, aislada=aislada(Path(json.loads((D / "origen.json").read_text())["archivo"])))
poner(VIDEO, CINTA, Image.open(CINTA).width, D / "final.mp4", T / "mezcla.mp4", hasta=O + .2)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(D / "final.mp4"), "-c:v", "h264_videotoolbox", "-b:v", "2800k", "-maxrate", "3300k", "-bufsize", "6000k",
                "-c:a", "copy", "-movflags", "+faststart", str(D / "celular.mp4")], check=True)
print(f"listo: {DUR} s, pieza «{M.nombre}», {nB} compases de {ini[2] - ini[1]:.2f} s, cierre en {O:.2f}")
