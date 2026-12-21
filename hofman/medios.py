"""Lectura de archivos de video con ffprobe."""
import json
import shutil
import subprocess
from pathlib import Path


def requiere(programa: str):
    if not shutil.which(programa):
        raise SystemExit(f"Falta '{programa}'. En Mac: brew install ffmpeg")


def sondear(ruta: Path) -> dict:
    requiere("ffprobe")
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(ruta)],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(salida)


def _fps(texto: str) -> float:
    a, _, b = texto.partition("/")
    return float(a) / float(b or 1) if float(b or 1) else 0.0


def resumen(ruta: Path) -> dict:
    d = sondear(ruta)
    video = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    audios = [s for s in d["streams"] if s["codec_type"] == "audio"]
    tam = int(d["format"].get("size", 0))
    dur = float(d["format"].get("duration", 0))
    r = {
        "archivo": str(ruta),
        "duracion_s": round(dur, 2),
        "tamano_mb": round(tam / 1e6, 1),
        "mb_por_minuto": round(tam / 1e6 / (dur / 60), 1) if dur else None,
        "audio": [
            {"codec": a.get("codec_name"), "canales": a.get("channels"),
             "disposicion": a.get("channel_layout"), "muestreo_hz": int(a.get("sample_rate", 0))}
            for a in audios
        ],
    }
    if video:
        r["video"] = {
            "codec": video.get("codec_name"),
            "resolucion": f'{video.get("width")}x{video.get("height")}',
            "fps": round(_fps(video.get("avg_frame_rate", "0/1")), 3),
            "pix_fmt": video.get("pix_fmt"),
            "bits": 10 if "10" in (video.get("pix_fmt") or "") else 8,
            "rango": video.get("color_range"),
            "matriz": video.get("color_space"),
            "primarios": video.get("color_primaries"),
            "transferencia": video.get("color_transfer"),
            "rotacion": next((sd.get("rotation") for sd in video.get("side_data_list", []) if "rotation" in sd), 0),
        }
    avisos = []
    if video:
        fps = r["video"]["fps"]
        if fps and abs(fps - round(fps)) < 0.05 and round(fps) not in (30, 60):
            avisos.append(f"Grabado a {fps:g} fps. Lo acordado es 30 fps (luz de 60 Hz en Colombia).")
        elif fps and abs(fps - 29.97) < 0.01:
            avisos.append("Grabado a 29,97 fps. Mejor 30 exactos y igual en todas las cámaras.")
    if audios and audios[0].get("channels") == 1:
        avisos.append("Audio mono: las dos voces quedan mezcladas.")
    r["avisos"] = avisos
    return r


def exigir(ruta: Path, audio: bool = True) -> dict:
    """resumen() con mensajes claros: que el archivo exista, se pueda leer y traiga video (y sonido)."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise SystemExit(f"No encuentro el video: {ruta}")
    try:
        info = resumen(ruta)
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"No puedo leer {ruta.name}: parece incompleto o no es un video. "
                         f"({(e.stderr or '').strip().splitlines()[-1:] or 'sin detalle'})")
    if "video" not in info:
        raise SystemExit(f"{ruta.name} no tiene imagen, solo sonido.")
    if audio and not info["audio"]:
        raise SystemExit(f"{ruta.name} no tiene sonido: Hofman corta el reel por la voz. Usa la toma con audio.")
    return info


def tamano(v: dict) -> tuple[int, int]:
    """(ancho, alto) como se ve el video, ya girado. v: info["video"]."""
    w, h = (int(n) for n in v["resolucion"].split("x"))
    return (h, w) if abs(v.get("rotacion") or 0) in (90, 270) else (w, h)


def detectar_entrada(info: dict) -> tuple[str, str]:
    """Adivina el perfil de color de la cámara. Devuelve (entrada, explicación)."""
    v = info.get("video") or {}
    trc, prim = v.get("transferencia"), v.get("primarios")
    if trc == "arib-std-b67":
        return "hlg", "HDR HLG (cámara normal del iPhone): lo paso a Rec.709 con curva fílmica."
    if trc == "smpte2084":
        return "hdr", "El video es HDR PQ. Hofman trabaja con HLG, LOG o Rec.709."
    if prim == "bt2020":
        return "applelog", "Primarios Rec.2020 sin HDR: lo trato como Apple Log. Si no lo es, usa --entrada."
    return "rec709", "Video normal (Rec.709)."
