"""Aplicar el color a videos e imágenes con ffmpeg."""
import shutil
import subprocess
from pathlib import Path

from ..medios import requiere


def _esc(ruta: Path) -> str:
    s = str(Path(ruta).resolve())
    # el apóstrofo se escapa dos veces: ffmpeg lee primero el grafo y después las opciones del filtro
    return "'" + s.replace("\\", "\\\\").replace("'", "'\\\\\\''").replace(":", "\\:") + "'"


def linea_concat(ruta: Path) -> str:
    """Renglón de una lista de `-f concat`, también para carpetas con apóstrofo («Jose's podcast»)."""
    return "file '" + str(Path(ruta).resolve()).replace("'", "'\\''") + "'\n"


def cadena_color(luts: list[Path], matriz: str | None, rango: str | None) -> str:
    """Filtro: YUV de cámara -> RGB 16 bits -> LUTs -> (sale en RGB)."""
    m = {"bt2020nc": "bt2020", "bt2020c": "bt2020", "bt709": "bt709", "smpte170m": "bt601"}.get(matriz or "", "auto")
    rg = {"tv": "tv", "pc": "pc"}.get(rango or "", "tv")
    partes = [f"scale=in_color_matrix={m}:in_range={rg}", "format=rgb48le"]
    partes += [f"lut3d=file={_esc(l)}:interp=tetrahedral" for l in luts]
    return ",".join(partes)


def _salida_yuv() -> str:
    return "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"


def codificador() -> list[str]:
    encs = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "hevc_videotoolbox" in encs:  # Mac: usa el chip de Apple
        return ["-c:v", "hevc_videotoolbox", "-q:v", "70", "-profile:v", "main10", "-tag:v", "hvc1"]
    return ["-c:v", "libx265", "-crf", "18", "-preset", "medium", "-tag:v", "hvc1"]


def renderizar(video: Path, salida: Path, luts: list[Path], info: dict, desde=None, duracion=None):
    requiere("ffmpeg")
    v = info.get("video", {})
    filtro = cadena_color(luts, v.get("matriz"), v.get("rango")) + "," + _salida_yuv()
    cmd = ["ffmpeg", "-hide_banner", "-y"]
    if desde is not None:
        cmd += ["-ss", str(desde)]
    cmd += ["-i", str(video)]
    if duracion is not None:
        cmd += ["-t", str(duracion)]
    cmd += ["-map", "0:v:0", "-map", "0:a?", "-vf", filtro, *codificador(),
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "copy", str(salida)]
    salida.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd, check=True)
    return salida


def fotograma(video: Path, t: float, salida: Path, luts: list[Path], info: dict,
              ancho: int = 960, comparar: bool = True, acabado: dict | None = None):
    """PNG del instante t. Con comparar=True: original a la izquierda, con color a la derecha."""
    requiere("ffmpeg")
    v = info.get("video", {})
    color = cadena_color(luts, v.get("matriz"), v.get("rango"))
    base = cadena_color([], v.get("matriz"), v.get("rango"))
    esc = f"scale={ancho}:-2"
    from .acabado import filtro as filtro_acabado
    ac = filtro_acabado(acabado or {}, ancho, ancho)
    if ac:  # el acabado se calcula sobre la imagen ya escalada, para que se vea igual que en el video final
        color_esc = f"{color},{esc}[cc0];[cc0]{ac}[cc1];[cc1]format=rgb24"
    else:
        color_esc = f"{color},{esc},format=rgb24"
    if comparar:
        grafo = f"[0:v]split[a][b];[a]{base},{esc},format=rgb24[o];[b]{color_esc}[c];[o][c]hstack"
    else:
        grafo = f"[0:v]{color_esc}"
    salida.parent.mkdir(parents=True, exist_ok=True)
    base_cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    resto = ["-frames:v", "1", "-filter_complex", grafo, str(salida)]
    if salida.exists():
        salida.unlink()
    # Búsqueda rápida (antes de -i); si no sale el fotograma, búsqueda exacta (después de -i).
    subprocess.run(base_cmd + ["-ss", f"{t:.3f}", "-i", str(video)] + resto, check=True)
    if not salida.exists():
        subprocess.run(base_cmd + ["-i", str(video), "-ss", f"{t:.3f}"] + resto, check=True)
    if not salida.exists():
        raise RuntimeError(f"No se pudo extraer el fotograma {t:.2f}s de {video}")
    return salida


def mosaico(imagenes: list[Path], salida: Path, columnas: int = 1):
    """Une varias PNG en una sola (en filas)."""
    if len(imagenes) == 1:
        shutil.copy(imagenes[0], salida)
        return salida
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for im in imagenes:
        cmd += ["-i", str(im)]
    n = len(imagenes)
    def pos(k, letra):
        return "+".join([f"{letra}0"] * k) or "0"
    disposicion = "|".join(f"{pos(i % columnas, 'w')}_{pos(i // columnas, 'h')}" for i in range(n))
    cmd += ["-filter_complex", f"{''.join(f'[{i}:v]' for i in range(n))}xstack=inputs={n}:layout={disposicion}:fill=black",
            str(salida)]
    subprocess.run(cmd, check=True)
    return salida
