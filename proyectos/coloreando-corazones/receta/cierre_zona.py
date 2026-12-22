"""Mete un cierre ya hecho (cierre_portal.mov + portal.json) en la zona segura de Instagram: lo reduce un poco y extiende el fondo.
Uso: python cierre_zona.py CARPETA_DE_ORIGEN CARPETA_DEL_REEL Y0 Y1   (Y0, Y1: primera y última fila con contenido en el cierre original)"""
import json, subprocess, sys
from pathlib import Path
import cv2, numpy as np
from hofman.reels.zona import ARRIBA, CIERRE_ABAJO
O, D, y0, y1 = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
k = min(1.0, (CIERRE_ABAJO - ARRIBA - 5) / (y1 - y0)); dy = ARRIBA + 5 - k * y0
M = np.float32([[k, 0, 540 * (1 - k)], [0, k, dy]]); W, H = 1080, 1920
e = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(O / "cierre_portal.mov"), "-vf", "scale=in_color_matrix=bt709:in_range=tv", "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
s = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", "1080x1920", "-r", "30", "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                      "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(D / "cierre_portal.mov")], stdin=subprocess.PIPE)
while len(b := e.stdout.read(W * H * 4)) == W * H * 4:
    f = np.frombuffer(b, np.uint8).reshape(H, W, 4)
    s.stdin.write(cv2.warpAffine(f, M, (W, H), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101).tobytes())
s.stdin.close(); s.wait()
p = json.loads((O / "portal.json").read_text())
if m := p.get("medidas"):
    p["medidas"] = {**{q: round(k * m[q] + 540 * (1 - k)) for q in ("x0", "x1")}, **{q: round(k * m[q] + dy) for q in ("tope", "base", "sol")}}
(D / "portal.json").write_text(json.dumps(p, ensure_ascii=False)); print(f"escala {k:.3f}", p.get("medidas"))
