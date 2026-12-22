"""Dibuja el sonido alrededor de cada corte: la línea blanca es el corte. Si la voz la cruza, la palabra quedó a medias.
    python -m hofman.reels.bordes VIDEO plan.json salida.png
Arriba los comienzos, abajo los finales. Whisper da por terminada una palabra antes de tiempo; esto no."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ANTES, TOTAL, SR = 0.6, 1.3, 16000


def cortes(tramos: list[dict]) -> list[tuple[int, str, float]]:
    """(tramo, lado, segundo). Si el final del tramo va callado, cuenta donde empieza el silencio."""
    out = []
    for i, t in enumerate(tramos):
        c = t.get("calla")
        cola = [r[0] for r in c if abs(r[1] - t["fin"]) < 0.02] if isinstance(c, list) else ([c] if c else [])
        out += [(i, "inicio", t["inicio"]), (i, "fin", cola[0] if cola else t["fin"])]
    return out


def dibujar(video: Path, tramos: list[dict], salida: Path) -> Path:
    import cv2
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                           capture_output=True, check=True).stdout
    x, n, filas = np.frombuffer(crudo, np.float32), int(TOTAL * SR), []
    for lado in ("inicio", "fin"):
        f = []
        for i, l, s in cortes(tramos):
            if l != lado:
                continue
            a = int((s - ANTES) * SR)
            p = np.concatenate([np.zeros(max(0, -a), np.float32), x[max(a, 0):a + n]])
            p = np.pad(p, (0, max(0, n - len(p))))[:n]
            m = np.lib.stride_tricks.sliding_window_view(p, 512)[::80] * np.hanning(512)
            m = 20 * np.log10(np.abs(np.fft.rfft(m))[:, :160].T[::-1] + 1e-4)
            im = cv2.applyColorMap((np.clip((m - m.max() + 62) / 62, 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
            im = cv2.resize(im, (230, 190))
            im[:, int(230 * ANTES / TOTAL)] = 255
            cv2.putText(im, f"{i} {s:.2f}", (4, 14), 0, .45, (255, 255, 255), 1)
            f.append(cv2.copyMakeBorder(im, 2, 2, 2, 2, cv2.BORDER_CONSTANT))
        while len(f) % 9:
            f.append(np.zeros_like(f[0]))
        filas += [np.hstack(f[k:k + 9]) for k in range(0, len(f), 9)] + [np.full((8, 234 * 9, 3), 255, np.uint8)]
    cv2.imwrite(str(salida), np.vstack(filas))
    return salida


if __name__ == "__main__":
    print(dibujar(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["tramos"], Path(sys.argv[3])))
