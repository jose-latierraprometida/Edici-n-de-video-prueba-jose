"""Hofman desde la terminal:  python -m hofman <comando> ...

Opción común: --proyecto NOMBRE (carpeta en proyectos/) para usar la marca y los looks de ese proyecto.

  proyectos                          Lista los proyectos
  info VIDEO                         Datos técnicos (códec, fps, color, canales, peso)
  audio VIDEO                        ¿Cada micrófono en su pista? Niveles, saturación, ruido
  color vista VIDEO [--look X]       Fotogramas antes/después para revisar el color
  color looks VIDEO                  El mismo fotograma con todos los looks
  color render VIDEO [--look X]      Exporta el video con el color aplicado
  color lut --entrada E --look X     Exporta el LUT .cube (para DaVinci, Premiere, etc.)
"""
import argparse
import json
import sys
from pathlib import Path

from .audio.revisar import revisar
from .color.look import ENTRADAS, Look
from .color.lut import construir_lut
from .color import proceso
from .medios import detectar_entrada, resumen
from . import proyecto as proy

RAIZ = proy.RAIZ
OFICIALES = RAIZ / "luts" / "oficiales"


def _salidas(video: Path, args) -> Path:
    d = Path(args.salida) if args.salida else proy.cargar(args.proyecto).salidas() / video.stem
    d.mkdir(parents=True, exist_ok=True)
    return d


def cargar_look(nombre: str | None, args) -> Look:
    p = proy.cargar(args.proyecto)
    nombre = nombre or p.look_por_defecto
    ruta = Path(nombre) if nombre.endswith(".toml") else p.buscar_look(nombre)
    if not ruta or not ruta.exists():
        raise SystemExit(f"No existe el look '{nombre}'. Disponibles: {', '.join(p.looks())}")
    return Look.desde_toml(ruta).con(exposicion=args.exposicion, temperatura=args.temperatura, tinte=args.tinte)


def preparar(video: Path, args, look: Look):
    """Devuelve (info, luts) para aplicar al video."""
    info = resumen(video)
    entrada = args.entrada
    if entrada == "auto":
        entrada, nota = detectar_entrada(info)
        print(f"[color] {nota}", file=sys.stderr)
    if entrada == "hdr":
        raise SystemExit("Video HDR: no soportado todavía.")
    luts = []
    if entrada == "dlogm" or args.lut_tecnico:
        tecnico = Path(args.lut_tecnico) if args.lut_tecnico else next(iter(sorted(OFICIALES.glob("*[Dd]-*[Ll]og*[Mm]*.cube"))), None)
        if not tecnico or not tecnico.exists():
            raise SystemExit("Para D-Log M pon el LUT oficial de DJI (D-Log M a Rec.709) en luts/oficiales/ "
                             "o usa --lut-tecnico RUTA.cube")
        luts.append(tecnico)
        entrada = "rec709"  # después del LUT técnico la imagen ya es Rec.709
    cache = RAIZ / "luts" / "generados" / f"{entrada}__{look.nombre}__{abs(hash(repr(look))) % 10**8}.cube"
    if not cache.exists():
        construir_lut(entrada, look, cache)
    luts.append(cache)
    return info, luts


def _instantes(dur: float, n: int):
    return [dur * (0.1 + 0.8 * i / max(n - 1, 1)) for i in range(n)] if n > 1 else [dur / 2]


def cmd_proyectos(a):
    for n in proy.disponibles():
        p = proy.cargar(n)
        print(f"{n}: {p.marca.get('nombre', n)} (look: {p.look_por_defecto}; looks: {', '.join(p.looks())})")


def cmd_info(a):
    print(json.dumps(resumen(Path(a.video)), ensure_ascii=False, indent=2))


def cmd_audio(a):
    r = revisar(Path(a.video), a.pista)
    print(json.dumps(r, ensure_ascii=False, indent=2))


def cmd_vista(a):
    video = Path(a.video)
    look = cargar_look(a.look, a)
    info, luts = preparar(video, a, look)
    d = _salidas(video, a)
    fotos = [proceso.fotograma(video, t, d / f"_vista_{i}.png", luts, info)
             for i, t in enumerate(_instantes(info["duracion_s"], a.n))]
    final = proceso.mosaico(fotos, d / f"vista_{look.nombre}.png")
    for f in fotos:
        f.unlink()
    print(final)


def cmd_looks(a):
    video = Path(a.video)
    info0 = resumen(video)
    t = a.t if a.t is not None else info0["duracion_s"] / 2
    d = _salidas(video, a)
    fotos = []
    for nombre, ruta in proy.cargar(a.proyecto).looks().items():
        look = cargar_look(str(ruta), a)
        info, luts = preparar(video, a, look)
        fotos.append(proceso.fotograma(video, t, d / f"look_{look.nombre}.png", luts, info, ancho=640, comparar=False))
    print("\n".join(map(str, fotos)))


def cmd_render(a):
    video = Path(a.video)
    look = cargar_look(a.look, a)
    info, luts = preparar(video, a, look)
    salida = Path(a.o) if a.o else _salidas(video, a) / f"{video.stem}_{look.nombre}.mov"
    proceso.renderizar(video, salida, luts, info, a.desde, a.duracion)
    print(salida)


def cmd_lut(a):
    look = cargar_look(a.look, a)
    salida = Path(a.o or f"salidas/luts/{a.entrada}_a_{look.nombre}.cube")
    print(construir_lut(a.entrada, look, salida, a.tamano))


def main(argv=None):
    p = argparse.ArgumentParser(prog="hofman", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--proyecto", help="carpeta en proyectos/ (marca y looks)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("proyectos"); s.set_defaults(f=cmd_proyectos)

    s = sub.add_parser("info"); s.add_argument("video"); s.set_defaults(f=cmd_info)
    s = sub.add_parser("audio"); s.add_argument("video"); s.add_argument("--pista", type=int, default=0); s.set_defaults(f=cmd_audio)

    color = sub.add_parser("color").add_subparsers(dest="sub", required=True)

    def comunes(s, video=True):
        if video:
            s.add_argument("video")
            s.add_argument("--entrada", default="auto", choices=["auto", *ENTRADAS, "dlogm"])
            s.add_argument("--lut-tecnico", help="LUT oficial de la cámara (LOG a Rec.709)")
            s.add_argument("--salida", help="carpeta de salida (por defecto salidas/<video>/)")
        s.add_argument("--look", help="nombre del look (por defecto, el de la marca del proyecto)")
        s.add_argument("--proyecto", default=argparse.SUPPRESS, help="carpeta en proyectos/")
        s.add_argument("--exposicion", type=float, help="ajuste en pasos, ej. 0.3 o -0.5")
        s.add_argument("--temperatura", type=float, help="-1 frío ... 1 cálido")
        s.add_argument("--tinte", type=float, help="-1 verde ... 1 magenta")

    s = color.add_parser("vista"); comunes(s); s.add_argument("--n", type=int, default=3); s.set_defaults(f=cmd_vista)
    s = color.add_parser("looks"); comunes(s); s.add_argument("--t", type=float, help="segundo del fotograma"); s.set_defaults(f=cmd_looks)
    s = color.add_parser("render"); comunes(s); s.add_argument("-o"); s.add_argument("--desde", type=float); s.add_argument("--duracion", type=float); s.set_defaults(f=cmd_render)
    s = color.add_parser("lut"); comunes(s, video=False); s.add_argument("--entrada", required=True, choices=ENTRADAS)
    s.add_argument("-o"); s.add_argument("--tamano", type=int, default=65); s.set_defaults(f=cmd_lut)

    a = p.parse_args(argv)
    a.proyecto = getattr(a, "proyecto", None)
    a.f(a)


if __name__ == "__main__":
    main()
