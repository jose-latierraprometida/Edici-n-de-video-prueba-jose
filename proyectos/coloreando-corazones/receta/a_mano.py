"""Corte a mano: `tramos.txt` con «inicio fin cerca | texto exacto» por renglón. Ajusta cada borde al punto más callado (±0,12 s),
transcribe cada frase sola para tener el tiempo real de cada palabra y escribe plan.json y transcripcion.json.
Uso: python a_mano.py CARPETA VIDEO"""
import difflib, json, os, re, subprocess, sys, unicodedata
from pathlib import Path
import numpy as np
os.environ["HF_HUB_OFFLINE"] = "1"
import mlx_whisper
D, V = Path(sys.argv[1]), sys.argv[2]
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", V, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
y = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", V, "-vn", "-af", "highpass=f=120", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
niv = lambda t: 20 * np.log10(np.sqrt((y[int((t - .015) * 16000): int((t + .015) * 16000)] ** 2).mean()) + 1e-9)
norm = lambda s: re.sub(r"[^a-z0-9ñ]", "", "".join(c for c in unicodedata.normalize("NFD", s.lower().replace("ñ", "~")) if unicodedata.category(c) != "Mn").replace("~", "ñ"))
pal, tr, tot = [], [], 0
for r in (D / "tramos.txt").read_text().splitlines():
    if not r.strip() or r.startswith("#"): continue
    m, texto = r.split("|", 1); m = m.split(); a, b, cerca = float(m[0]), float(m[1]), float(m[2]); fijo = "=" in m[3:]; cola = next((float(q[5:]) for q in m[3:] if q.startswith("cola=")), 0)
    if not fijo:
        a = min(np.arange(a - .12, a + .121, .01), key=lambda t: niv(max(t, .02)) + abs(t - a) * 15)
        b = min(np.arange(b - .12, b + .121, .01), key=lambda t: niv(t) + abs(t - b) * 15)
    s = mlx_whisper.transcribe(x[int(a * 16000): int(b * 16000)], path_or_hf_repo="mlx-community/whisper-large-v3-turbo", language="es", word_timestamps=True,
                               condition_on_previous_text=False, initial_prompt=None)
    w = [(q["word"].strip(), a + q["start"], a + q["end"]) for z in s["segments"] for q in z["words"]]; mio = texto.split()
    tm = [None] * len(mio)
    for o, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [norm(q) for q in mio], [norm(q[0]) for q in w], autojunk=False).get_opcodes():
        if o == "equal":
            for k in range(i2 - i1): tm[i1 + k] = w[j1 + k][1:]
        elif i2 > i1:
            t0 = w[j1][1] if j2 > j1 else (w[j1 - 1][2] if j1 else a); t1 = w[j2 - 1][2] if j2 > j1 else (w[j1][1] if j1 < len(w) else b); t1 = max(t1, t0 + .08 * (i2 - i1))
            largo = [len(q) + 1 for q in mio[i1:i2]]; ac = np.cumsum([0] + largo) / sum(largo)
            for k in range(i2 - i1): tm[i1 + k] = (t0 + (t1 - t0) * ac[k], t0 + (t1 - t0) * ac[k + 1])
    pal += [{"texto": q, "inicio": round(float(max(a, p[0])), 3), "fin": round(float(min(b, max(p[1], p[0] + .06))), 3), "prob": 1.0} for q, p in zip(mio, tm)]
    tr.append({"inicio": round(float(a), 3), "fin": round(float(b), 3), "texto": texto.strip(), "parte": len(tr), "cerca": cerca, "palabras": {"total": len(mio)}})
    if cola: tr[-1]["calla"] = [[round(float(b), 3), round(float(b) + cola, 3)]]; tr[-1]["fin"] = round(float(b) + cola, 3); tr[-1]["quieta"] = round(float(b) + .07, 3); tot += cola      # la última imagen queda quieta mientras entra el cierre: nadie mueve los labios sin sonido
    oye = " ".join(q[0] for q in w); dif = [q for q in difflib.ndiff([norm(q) for q in mio], [norm(q[0]) for q in w]) if q[0] in "+-"]
    print(f"{len(tr) - 1} {tot:5.2f} [{a:.2f}-{b:.2f}] bordes {niv(a):.0f}/{niv(b):.0f} dB | {oye}" + (f"\n      distinto: {' '.join(dif)}" if dif else "")); tot += b - a
    q = [t for t in np.arange(a + .05, b - .05, .03)]; c = [niv(t) < -48 for t in q]; run = 0
    for i, z in enumerate(c + [False]):
        if z: run += 1
        else:
            if run * .03 > .7: print(f"      pausa de {run * .03:.1f} s en {q[i - run]:.2f}")
            run = 0
viejo = json.loads((D / "plan.json").read_text()) if (D / "plan.json").exists() else {}
json.dump({**viejo, "tramos": tr, "descartes": [], "revisar": [], "tomas": [], "duracion_final_s": round(float(tot), 2), "opciones": viejo.get("opciones", {})}, open(D / "plan.json", "w"), ensure_ascii=False, indent=1)
t = json.loads((D / "transcripcion.json").read_text()); o = D / "transcripcion_original.json"
if not o.exists(): o.write_text(json.dumps(t, ensure_ascii=False))
t["palabras"] = sorted(pal, key=lambda p: p["inicio"]); (D / "transcripcion.json").write_text(json.dumps(t, ensure_ascii=False)); print("dura", round(float(tot), 1))
