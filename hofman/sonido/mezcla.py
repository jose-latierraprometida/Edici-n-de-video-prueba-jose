"""Mezcla final: voz pulida + música que baja cuando se habla + efectos, a -14 LUFS."""
import subprocess
from pathlib import Path

# El limpiador va fijo: si se deja que «aprenda» (tn=1), los primeros segundos suenan con ruido y luego se limpia (Jose lo notó)
VOZ = ("highpass=f=80,afftdn=nr=12:nf=-45,"
       "equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1.2:g=2.5,"
       "acompressor=threshold=-22dB:ratio=3:attack=8:release=150:makeup=2,"
       "loudnorm=I=-16:TP=-2:LRA=9")


def mezclar(video: Path, musica: Path | None, efectos: Path | None, salida: Path,
            nivel_musica: float = 1.0, nivel_efectos: float = 1.0, lufs: float = -14, aislada: bool = False) -> Path:
    """Copia el video tal cual y reemplaza el audio por la mezcla. `aislada`: la voz ya viene limpia, no se le pasa otro limpiador."""
    voz = VOZ.replace("afftdn=nr=12:nf=-45,", "") if aislada else VOZ
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video)]
    partes = [f"[0:a]{voz},aformat=channel_layouts=stereo,asplit=2[voz][sc]"]
    entradas = ["[voz]"]
    pesos = ["1"]
    k = 1
    if musica:
        cmd += ["-i", str(musica)]
        # la música entra suave (2,5 s): sin voz que la baje, un arranque de golpe suena como un woosh
        partes.append(f"[{k}:a]afade=t=in:d=2.5:curve=qsin,volume={nivel_musica}[m0];"
                      "[m0][sc]sidechaincompress=threshold=0.05:ratio=2.5:attack=60:release=800:makeup=1[m]")
        entradas.append("[m]"); pesos.append("1"); k += 1
    else:
        partes[0] = partes[0].replace(",asplit=2[voz][sc]", "[voz]")
    if efectos:
        cmd += ["-i", str(efectos)]
        partes.append(f"[{k}:a]volume={nivel_efectos}[e]")
        entradas.append("[e]"); pesos.append("1"); k += 1
    partes.append("".join(entradas) + f"amix=inputs={len(entradas)}:normalize=0:duration=first:"
                  f"weights={' '.join(pesos)},loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[a]")
    cmd += ["-filter_complex", ";".join(partes), "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(salida)]
    subprocess.run(cmd, check=True)
    return salida
