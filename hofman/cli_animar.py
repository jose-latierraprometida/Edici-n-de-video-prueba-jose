"""Comando `animar`: pone animaciones en un video terminado, cada una en la palabra que se dice.

  python -m hofman --proyecto X animar VIDEO --pedidos animaciones.json [--borrador]

animaciones.json: lista de pedidos {"cuando", "aparicion", "tipo", "props", "dura", "zona"} (ver hofman/animar.py).
"""
import argparse
import json
from pathlib import Path


def _palabras(video: Path, ruta: str | None, carpeta: Path) -> list[dict]:
    """Las palabras en el tiempo de ESTE video: del archivo que se indique o transcritas del propio video."""
    from .animar import _firma
    if ruta:
        archivo = Path(ruta)
        if not archivo.is_file():
            raise SystemExit(f"No encuentro la transcripción: {archivo}")
    else:
        archivo = carpeta / f"palabras_{_firma(video)}.json"
        if not archivo.exists():
            from .reels.transcribir import transcribir
            print("Escuchando el video para saber en qué segundo va cada palabra…", flush=True)
            datos = transcribir(video)
            tmp = archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(archivo)
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    return datos["palabras"] if isinstance(datos, dict) else datos


def cmd_animar(a):
    from . import animar, proyecto
    from .medios import exigir, tamano
    if a.tipos:
        for t, x in animar.TIPOS.items():
            print(f"{t}  (zona habitual: {x['zona']}; obligatorio: {', '.join(x['exige'])})\n   {', '.join([*animar.COMUNES, *x['valores']])}")
        return
    if not a.video or not a.pedidos:
        raise SystemExit("Faltan el video y --pedidos animaciones.json. Con --tipos ves qué animaciones hay.")
    video = Path(a.video)
    info = exigir(video, audio=False)
    p = proyecto.cargar(a.proyecto)
    carpeta = Path(a.carpeta) if a.carpeta else p.salidas() / video.stem / "animaciones"
    carpeta.mkdir(parents=True, exist_ok=True)
    try:
        pedidos = json.loads(Path(a.pedidos).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"No encuentro los pedidos: {a.pedidos}")
    except json.JSONDecodeError as e:
        raise SystemExit(f"{a.pedidos} tiene un error de escritura en la línea {e.lineno}: {e.msg}")
    pedidos = pedidos.get("pedidos", []) if isinstance(pedidos, dict) else pedidos
    # las rutas de imágenes y videos se pueden escribir relativas al archivo de pedidos
    base = Path(a.pedidos).resolve().parent
    for x in pedidos:
        for k in animar.MEDIOS:
            r = (x.get("props") or {}).get(k)
            if r and not Path(r).expanduser().is_absolute():
                x["props"][k] = str(base / r)
    capas = animar.plan(_palabras(video, a.transcripcion, carpeta), pedidos, float(info["duracion_s"]))
    if not a.solo_plan:
        capas = animar.apoyar_detras(capas, video, carpeta)
    for c in capas:
        print(f"{animar._seg(c['inicio'])} a {animar._seg(c['fin'])}  {c['tipo']} ({c['zona']}), en «{c['frase']}» a las {animar._seg(c['palabra'])}")
        for x in c["avisos"]:
            print(f"    ojo: {x}")
    if a.solo_plan:
        return
    w, h = tamano(info["video"])
    base_w = 1080 if h > w else 1920   # se dibuja a este ancho y ffmpeg lo lleva al tamaño del video
    lw, lh = base_w, round(base_w * h / w / 2) * 2
    from fractions import Fraction
    from .medios import sondear
    v = next(s for s in sondear(video)["streams"] if s["codec_type"] == "video")
    fps = float(Fraction(v["avg_frame_rate"]))
    listas = animar.capas(capas, p.marca, carpeta, lw, lh, fps, str(p.carpeta / "fuentes") if p.carpeta else "",
                          escala=0.5 if a.borrador else 1.0, procesos=a.procesos)
    salida = Path(a.salida) if a.salida else video.with_name(f"{video.stem}_animado{'_borrador' if a.borrador else ''}{video.suffix}")
    print(f"Listo: {animar.poner(video, listas, salida, a.borrador)}")


def registrar(subparsers):
    s = subparsers.add_parser("animar", help="animaciones que caen en la palabra, sobre un video terminado",
                              description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s.add_argument("video", nargs="?")
    s.add_argument("--proyecto", default=argparse.SUPPRESS, help="carpeta en proyectos/ (marca)")
    s.add_argument("--pedidos", help="JSON con las animaciones que se quieren")
    s.add_argument("--transcripcion", help="JSON de palabras en el tiempo de este video; sin él, se transcribe el video")
    s.add_argument("--carpeta", help="dónde guardar las capas ya dibujadas")
    s.add_argument("-o", "--salida")
    s.add_argument("--borrador", action="store_true", help="rápido y a media resolución, para revisar")
    s.add_argument("--solo-plan", action="store_true", help="solo dice en qué segundo entra cada una")
    s.add_argument("--procesos", type=int, help="cuántos cuadros dibuja a la vez (2 si el Mac está ocupado)")
    s.add_argument("--tipos", action="store_true", help="lista las animaciones y lo que acepta cada una")
    s.set_defaults(f=cmd_animar)
    return s
