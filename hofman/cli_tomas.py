"""Comandos «tomas» (biblioteca de tomas propias) y «pista» (qué pedazo de una canción usar).

  tomas leer CARPETA [--solo IMG_19* ...]     lee los videos nuevos y deja hojas de contacto
  tomas buscar CARPETA "manos picando cebolla" [-n 8] [--hoja]
  tomas lista CARPETA [--sin-describir]       ids, segundos y lo que se ve
  tomas describir CARPETA ID "texto"          o --json textos.json con {id: texto}
  pista analizar CANCION                      tempo, compás y secciones
  pista parte CANCION --dur 30 [--modo fuerte|crece|suave] [-o corte.wav]

CARPETA puede ser la de los videos o la de la biblioteca. Con --biblioteca se guarda donde uno diga.
"""
import argparse
import json
from pathlib import Path


def _biblioteca(a) -> Path:
    from . import tomas as T
    if a.biblioteca:
        return Path(a.biblioteca)
    return Path(a.carpeta) if (Path(a.carpeta) / "tomas.json").exists() else T.por_defecto(a.carpeta)


def _linea(t: dict) -> str:
    ve = t["descripcion"] or ", ".join(e["es"] for e in t["etiquetas"][:7])
    gente = "".join(f" · {t[k]} {k}" for k in ("caras", "manos") if t[k])
    return f"{t['id']}  {t['desde']:.1f}-{t['hasta']:.1f} s  {t['movimiento']}  calidad {t['calidad']:.2f}{gente}  {ve}"


def cmd_leer(a):
    from . import tomas as T
    r = T.leer(a.carpeta, a.biblioteca, a.solo, a.de_nuevo)
    print(f"{len(r['nuevos'])} videos nuevos, {r['iguales']} ya leídos, {r['tomas']} tomas en {r['biblioteca']}")
    for e in r["errores"]:
        print("Ojo:", e)
    for h in r["hojas"]:
        print("Hoja:", h)


def cmd_buscar(a):
    from . import tomas as T
    b = _biblioteca(a)
    r = T.buscar(b, a.consulta, a.n, a.min)
    if a.json:
        return print(json.dumps(r, ensure_ascii=False, indent=1))
    if not r:
        return print("Nada parecido.")
    for t in r:
        print(f"{t['puntos']:.2f}{'' if t['seguro'] else ' ?'}  {_linea(t)}\n      {t['archivo']}{'' if t['disponible'] else '  (no está: ¿disco desconectado?)'}")
    if not all(t["seguro"] for t in r):
        print("«?» = alguna palabra no se encontró tal cual: mirar la toma antes de usarla.")
    if a.hoja:
        print("Hoja:", T.hoja(b, r, b / "busqueda.jpg"))


def cmd_lista(a):
    from . import tomas as T
    for t in T.tomas(_biblioteca(a), a.sin_describir):
        print(_linea(t))


def cmd_describir(a):
    from . import tomas as T
    if not a.json and not (a.id and a.texto is not None):
        raise SystemExit("Falta ID y texto, o --json archivo.json con {id: texto}.")
    textos = json.loads(Path(a.json).read_text(encoding="utf-8")) if a.json else {a.id: a.texto}
    r = T.describir(_biblioteca(a), textos)
    print(f"{r['guardadas']} descripciones guardadas")
    if r["desconocidas"]:
        raise SystemExit(f"No existen: {', '.join(r['desconocidas'])}")


def cmd_pista_analizar(a):
    from .sonido import pista
    r = pista.analizar(a.cancion)
    if a.json:
        return print(json.dumps(r, ensure_ascii=False))
    print(f"{r['bpm']:.1f} pulsos por minuto, compás de {r['tiempos']}, {r['dur']:.1f} s" + ("" if r["pulso_claro"] else "  (sin pulso claro)"))
    for s in r["secciones"]:
        print(f"  {s['desde']:6.1f}-{s['hasta']:6.1f} s  {s['nivel']:6}  {'#' * round(s['energia'] * 20)}")


def cmd_pista_parte(a):
    from .sonido import pista
    r = pista.mejor_parte(a.cancion, a.dur, a.modo)
    print(f"Entrar en {r['desde']:.2f} s, salir en {r['hasta']:.2f} s: {r['motivo']}.")
    if r["dur_redonda"]:
        print(f"Último golpe en {r['golpe_final'] or r['hasta']:.2f} s. Con {r['dur_redonda']:.2f} s de video acabaría justo en compás.")
    if not r["seguro"]:
        print("Ojo: el primer tiempo del compás no es seguro; escuchar la entrada.")
    if a.o:
        pista.preparar(a.cancion, a.dur, parte=r, entrada=a.entrada, salida=a.o)
        print(a.o)


def registrar(sub):
    """Agrega «tomas» y «pista» a los subcomandos de hofman."""
    aparte = dict(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ts = sub.add_parser("tomas", help="biblioteca de tomas propias: leer una carpeta y buscar en español", **aparte)
    ts = ts.add_subparsers(dest="sub", required=True)

    def nuevo(nombre, f):
        s = ts.add_parser(nombre)
        s.add_argument("carpeta"); s.add_argument("--biblioteca", help="carpeta de la biblioteca (por defecto salidas/biblioteca/<carpeta>)")
        s.set_defaults(f=f)
        return s
    s = nuevo("leer", cmd_leer); s.add_argument("--solo", nargs="+", help="nombres o patrones: IMG_1997 IMG_66*")
    s.add_argument("--de-nuevo", action="store_true", help="volver a mirar todo (las descripciones se conservan)")
    s = nuevo("buscar", cmd_buscar); s.add_argument("consulta"); s.add_argument("-n", type=int, default=8)
    s.add_argument("--min", type=float, default=0, help="duración mínima en segundos")
    s.add_argument("--hoja", action="store_true", help="hoja de contacto con lo encontrado"); s.add_argument("--json", action="store_true")
    s = nuevo("lista", cmd_lista); s.add_argument("--sin-describir", action="store_true")
    s = nuevo("describir", cmd_describir); s.add_argument("id", nargs="?"); s.add_argument("texto", nargs="?"); s.add_argument("--json")
    ps = sub.add_parser("pista", help="canción propia: tempo, secciones y mejor pedazo", **aparte).add_subparsers(dest="sub", required=True)
    s = ps.add_parser("analizar"); s.add_argument("cancion"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_pista_analizar)
    s = ps.add_parser("parte"); s.add_argument("cancion"); s.add_argument("--dur", type=float, required=True)
    s.add_argument("--modo", default="fuerte", choices=["fuerte", "crece", "suave"]); s.add_argument("-o", help="guardar el pedazo en .wav")
    s.add_argument("--entrada", type=float, default=0.02, help="segundos de entrada suave"); s.set_defaults(f=cmd_pista_parte)


def main(argv=None):
    """También funciona solo: python -m hofman.cli_tomas tomas buscar ..."""
    p = argparse.ArgumentParser(prog="hofman")
    registrar(p.add_subparsers(dest="cmd", required=True))
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
