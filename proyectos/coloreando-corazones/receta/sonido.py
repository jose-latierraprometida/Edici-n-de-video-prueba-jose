"""Sonido de un testimonio de la marca: piano a la medida del reel, cuerdas, destellos en las palabras grandes, lápiz del cierre y pájaros.
Uso: python sonido.py CARPETA_DEL_REEL VIDEO SEMILLA HERRAMIENTAS   (HERRAMIENTAS: carpeta con `toca` y cinta.png)
Deja CARPETA/final.mp4 (calidad completa) y CARPETA/celular.mp4."""
import json, random, subprocess, sys
from pathlib import Path
import numpy as np
from hofman.reels import detras as dt, subtitulos as st
from hofman.sonido.ambiente import ambiente
from hofman.sonido.cine import SR, banda, cuerdas
from hofman.sonido.escritura import trazos
from hofman.sonido.foley import aire
from hofman.sonido.musica import a_rms, guardar_wav
from hofman.sonido.sintesis import hz, reverb
from hofman.sonido.mezcla import mezclar
from hofman.reels.cinta import poner
from PIL import Image

D, VIDEO, SEM, H = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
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
R = random.Random(SEM); T0 = .35
cuerpo = O - 2 - T0; nB = max(3, round(cuerpo / 3.554)); c = cuerpo / nB; b = c / 4
FORMAS = [["D", "G", "D", "Asus", "Bm", "G", "Dfa", "A", "Bm", "G", "D", "Asus", "G", "D"],
          ["D", "Dfa", "G", "D", "Bm", "A", "G", "Asus", "D", "Dfa", "G", "Bm", "G", "A"],
          ["D", "Asus", "Bm", "G", "Dfa", "G", "D", "A", "Bm", "Dfa", "G", "D", "G", "Asus"],
          ["D", "Bm", "G", "D", "Asus", "Bm", "G", "A", "D", "Dfa", "Bm", "G", "G", "D"]]
F = FORMAS[SEM % 4]; prog = [F[0]] + [F[1 + (i * 12) // max(1, nB - 2)] if nB < 14 else F[1 + i % 13] for i in range(nB - 1)]
AC = {"D": ["D2", "A2", "D3", "F#3", "A3"], "Bm": ["B1", "F#2", "B2", "D3", "F#3"], "G": ["G1", "D2", "G2", "B2", "D3"],
      "A": ["A1", "E2", "A2", "C#3", "E3"], "Dfa": ["F#1", "D2", "A2", "D3", "F#3"], "Asus": ["A1", "E2", "A2", "D3", "E3"]}
CEL = {"D": [[(0, "F#4"), (2, "A4"), (3, "E4")], [(0, "A4"), (2, "F#4")], [(0, "D4"), (1.5, "E4"), (3, "F#4")], [(0, "A4"), (1, "D5"), (3, "A4")]],
       "Dfa": [[(0, "A4"), (1.5, "F#4"), (3, "D4")], [(0, "F#4"), (2, "A4"), (3, "D5")]],
       "G": [[(0, "D4"), (2.5, "F#4")], [(0, "B3"), (2, "D4")], [(0, "B4"), (2, "A4"), (3, "F#4")], [(0, "G4"), (1.5, "A4"), (3, "B4")]],
       "A": [[(0, "E4"), (2, "C#4"), (3, "E4")], [(0, "C#5"), (2, "A4"), (3, "E4")]],
       "Asus": [[(0, "E4"), (3, "D4")], [(0, "D4"), (2, "E4")], [(0, "A4"), (2, "E4")]],
       "Bm": [[(0, "F#4"), (2, "D4"), (3, "E4")], [(0, "F#4"), (1.5, "A4"), (3, "B4")], [(0, "D5"), (2, "B4"), (3, "F#4")]]}
C, antes = [], None
for i, a in enumerate(prog):
    e = 0 if i == 0 else 1 if i < nB * .42 else 2 if i < nB * .84 else 3
    mel = R.choice([x for x in CEL[a] if x != antes]); antes = mel; C.append((a, e, mel))
C += [("G", 2, [(0, "B4"), (2, "A4")]), ("D", 1, [(0, "F#4"), (2, "A4")]), ("G", 1, [(0, "B3"), (2, "D4")]), ("D", 0, [(0, "D5")])]
CF = (DUR - (T0 + nB * c)) / 3.75; ini = [T0 + i * c for i in range(nB)] + [T0 + nB * c + i * min(CF, 3.65) for i in range(4)]   # el cierre dura siempre lo mismo
N = {x: i for i, x in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}
midi = lambda s: N[s[:-1]] + 12 * (int(s[-1]) + 1)
L = []
def nota(t, s, v, d=2.0):
    t += R.uniform(-.012, .014); v = int(max(18, min(100, v + R.uniform(-4, 4)))); L.append((t, 144, midi(s), v)); L.append((t + d, 128, midi(s), 0))
for i, (a, e, mel) in enumerate(C):
    t, q = ini[i], AC[a]; v = [34, 38, 46, 54][e]
    L.append((t - .03 if i else 0, 176, 64, 0)); L.append((t + .09, 176, 64, 127))
    if i == len(C) - 1:
        for j, p in enumerate(["D2", "A2", "F#3", "A3", "D4"]): nota(t + j * .09, p, 40 - j, 3.2)
    elif e == 0:
        nota(t, q[0], v, 3); nota(t + b, q[2], v - 6, 3); nota(t + 2 * b, q[4], v - 6, 2)
    else:
        for j, p in enumerate([0, 1, 2, 3, 4, 3, 2, 3] if e > 1 else [0, None, 2, 3, None, 4, None, 3]):
            if p is not None: nota(t + j * b / 2, q[p], v - (0 if j == 0 else 8) + (3 if j == 4 else 0), 1.6)
        if e == 3: nota(t, q[0], v - 4, 3)
    for p, s in mel:
        nota(t + p * b, s, v + 14, 1.8)
        if e == 3: nota(t + p * b + .01, s[:-1] + str(int(s[-1]) - 1), v, 1.8)

# ---- destellos: en las palabras grandes, el título de detrás, el arco y los renglones del cierre
W = st.palabras_en_salida(json.loads((D / "transcripcion.json").read_text())["palabras"], plan)
grupos = json.loads((D / "grupos.json").read_text())
AL = {"D": ["D", "F#", "A"], "Dfa": ["D", "F#", "A"], "G": ["G", "B", "D"], "A": ["A", "C#", "E"], "Asus": ["A", "D", "E"], "Bm": ["B", "D", "F#"]}
def alt(t, lo=76):
    i = max(j for j, x in enumerate(ini) if x <= max(t, T0) + .05); pc = [N[x] for x in AL[C[i][0]]]; return [p for p in range(lo, 102) if p % 12 in pc]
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
V = {"D": ["D3", "A3", "F#4"], "Dfa": ["D3", "A3", "F#4"], "G": ["G3", "B3", "D4"], "A": ["A3", "C#4", "E4"], "Asus": ["A3", "D4", "E4"], "Bm": ["B3", "D4", "F#4"]}
cu = np.zeros((n, 2))
for i, (a, e, _) in enumerate(C):
    if i == 0: continue
    fza = .25 + .75 * i / nB if i < nB else [.8, .6, .55, .45][i - nB]
    d = (ini[i + 1] - ini[i] + 1.3) if i < len(C) - 1 else DUR - ini[i]; j0 = int((ini[i] - .35) * SR)
    for j, q in enumerate(V[a]):
        x = banda(cuerdas([hz(q)], d, .28, 1.1, seed=i * 5 + j), 110, 4200) * fza; x = x[: max(0, n - j0)]; pan = (-.45, 0, .45)[j]
        cu[j0: j0 + len(x), 0] += x * (1 - pan) * .7; cu[j0: j0 + len(x), 1] += x * (1 + pan) * .7
tema = lee(T / "tema.wav"); assert np.abs(tema).max() > .01, "el piano salió mudo"
t = np.arange(n) / SR; fin = np.clip((DUR - .05 - t) / 1.5, 0, 1)[:, None] ** 1.2
m = (a_rms(reverb(banda(tema, 38, 7500), 2.6, .24), -21)[:n] + a_rms(reverb(cu, 3.2, .45), -29)[:n]) * fin
e = a_rms(reverb(lee(T / "destellos.wav"), 3.4, .5, seed=8), -33)[:n]
for tt, d in [(x["inicio"] - .4, .7) for x in tit] + [(O - .24, 1.5)]:
    x = aire(d, 260, 1900, seed=3, lado=.4) * .10; i = int(tt * SR); e[i: i + len(x)] += x[: n - i]
roce = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", "/Library/Application Support/Native Instruments/Massive X/Noisetables/Friction/Paper.wav",
                                     "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
fz = portal.get("fuerza") or {"RETIRO": .55, "26 O 27 DICIEMBRE": .8, "—": .5, "RESERVA TU LUGAR": .6, "BY COLOREANDO": .35}
lap = reverb(trazos([(a, *v, fz.get(a, 1)) for a, v in E.items()], DUR, roce, seed=5) * .2, .7, .12)[:n]; e[: len(lap)] += lap
aves = ambiente(DUR, -46)[:n] * np.interp(t, [O, O + 2], [1, .6])[:, None]; e = e * fin; e[: len(aves)] += aves / .8
guardar_wav(m / max(1, np.abs(m).max() / .9), T / "musica.wav"); guardar_wav(e, T / "efectos.wav")
mezclar(VIDEO, T / "musica.wav", T / "efectos.wav", T / "mezcla.mp4", .6, .8)
poner(VIDEO, CINTA, Image.open(CINTA).width, D / "final.mp4", T / "mezcla.mp4", hasta=O + .2)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(D / "final.mp4"), "-c:v", "h264_videotoolbox", "-b:v", "2800k", "-maxrate", "3300k", "-bufsize", "6000k",
                "-c:a", "copy", "-movflags", "+faststart", str(D / "celular.mp4")], check=True)
print(f"listo: {DUR} s, {nB} compases de {c:.2f} s, cierre en {O:.2f}")
