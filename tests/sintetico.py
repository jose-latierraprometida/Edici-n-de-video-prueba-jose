"""Genera clips de prueba: imagen codificada en Apple Log (HEVC 10 bits, Rec.2020) y audio estéreo."""
import subprocess
from pathlib import Path

import numpy as np

from hofman.color import transfer as tf


def clip_applelog(ruta: Path, seg: int = 4, ancho: int = 640, alto: int = 360, fps: int = 30, audio: str = "estereo"):
    ruta = Path(ruta)
    # 1) Imagen de referencia Rec.709 (cuadros de color + degradado)
    src = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=s={ancho}x{alto}:r={fps}:d={seg}",
         "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], capture_output=True, check=True).stdout
    rgb = np.frombuffer(src, dtype=np.uint16).reshape(-1, alto, ancho, 3) / 65535.0
    # 2) A luz de escena, Rec.2020, y a Apple Log
    lin = tf.rec709_a_lineal(rgb) * 0.9
    lin2020 = lin @ np.linalg.inv(tf.M_2020_A_709).T
    log = tf.lineal_a_applelog(np.clip(lin2020, 0, None))
    datos = (np.clip(log, 0, 1) * 65535).astype("<u2").tobytes()
    # 3) Audio: izquierda habla los segundos pares, derecha los impares
    if audio == "estereo":
        a = "aevalsrc='0.3*sin(2*PI*220*t)*lt(mod(t,2),1)|0.3*sin(2*PI*330*t)*gte(mod(t,2),1)':s=48000:d=%d" % seg
    elif audio == "duplicado":
        a = "aevalsrc='0.3*sin(2*PI*220*t)|0.3*sin(2*PI*220*t)':s=48000:d=%d" % seg
    elif audio == "mezclado":  # ambas voces en ambos canales, con poca diferencia de nivel
        a = ("aevalsrc='0.3*sin(2*PI*220*t)*lt(mod(t,2),1)+0.2*sin(2*PI*330*t)*gte(mod(t,2),1)|"
             "0.24*sin(2*PI*220*t)*lt(mod(t,2),1)+0.17*sin(2*PI*330*t)*gte(mod(t,2),1)':s=48000:d=%d" % seg)
    else:
        a = "aevalsrc='0.3*sin(2*PI*220*t)':s=48000:d=%d" % seg
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{ancho}x{alto}",
         "-r", str(fps), "-i", "-", "-f", "lavfi", "-i", a,
         "-vf", "scale=out_color_matrix=bt2020:out_range=tv,format=yuv420p10le,setparams=color_primaries=bt2020:colorspace=bt2020nc:range=tv",
         "-c:v", "libx265", "-x265-params", "log-level=error", "-crf", "16", "-tag:v", "hvc1",
         "-color_primaries", "bt2020", "-colorspace", "bt2020nc", "-color_trc", "unknown",
         "-c:a", "aac", "-shortest", str(ruta)],
        input=datos, check=True)
    return ruta
