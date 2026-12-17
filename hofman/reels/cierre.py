"""Tarjeta final (llamado a la acción) al terminar el reel.

Se define en `cierre.txt` dentro de la carpeta del reel, una línea por renglón:

    acento: Sana a tu niño interior
    titulo: Retiro de sanación del niño interior
    texto: 26 y 27 de diciembre
    accion: Reserva tu cupo · link en la bio

Tipos: acento (tipografía de acento), titulo, texto y accion (botón/instrucción).
Si no existe, se usa `lineas` de [cierre] en marca.toml. El fondo es el último
fotograma del reel, desenfocado y oscurecido, para que el cierre sea continuo.
"""
import json
import subprocess
from pathlib import Path

from . import subtitulos as st

TIPOS = ("acento", "titulo", "texto", "accion")


def leer_cierre(ruta: Path) -> list[dict]:
    lineas = []
    if not ruta.exists():
        return lineas
    for crudo in ruta.read_text(encoding="utf-8").splitlines():
        crudo = crudo.strip()
        if not crudo or crudo.startswith("#"):
            continue
        tipo, _, texto = crudo.partition(":")
        tipo = tipo.strip().lower()
        if tipo not in TIPOS or not texto.strip():
            raise SystemExit(f"Línea de cierre no válida: «{crudo}». Usa  tipo: texto  (tipos: {', '.join(TIPOS)})")
        lineas.append({"tipo": tipo, "texto": texto.strip()})
    return lineas


def lineas_de(carpeta_reel: Path, marca: dict) -> list[dict]:
    lineas = leer_cierre(carpeta_reel / "cierre.txt")
    if lineas:
        return lineas
    texto = "\n".join((marca.get("cierre") or {}).get("lineas", []))
    tmp = carpeta_reel / ".cierre_marca.txt"
    if texto:
        tmp.write_text(texto, encoding="utf-8")
        try:
            return leer_cierre(tmp)
        finally:
            tmp.unlink()
    return []


def renderizar_tarjeta(lineas: list[dict], estilo: dict, ancho: int, alto: int, fps: float,
                       duracion: float, salida: Path) -> Path:
    st._preparar_remotion()
    carpeta = estilo.get("_carpeta_fuentes", "")
    fuentes = st._fuentes_publicas(estilo["fuente"], carpeta)
    acento = estilo.get("acento_fuente") or estilo["fuente"]
    if any(l["tipo"] == "acento" for l in lineas) and acento != estilo["fuente"]:
        fuentes += st._fuentes_publicas(acento, carpeta)
    props = {
        "fuentes": fuentes, "ancho": ancho, "alto": alto, "fps": fps, "duracion_s": duracion,
        "estilo": {"fuente": estilo["fuente"], "peso": estilo["peso"], "acento_fuente": acento,
                   "acento_peso": estilo.get("acento_peso", 400), "color": estilo["color"],
                   "color_acento": estilo.get("acento_color") or estilo["color_activo"],
                   "color_linea": estilo.get("color_linea") or estilo["color_activo"],
                   "mayusculas_titulo": bool(estilo.get("mayusculas"))},
        "lineas": lineas,
    }
    ruta_props = salida.with_suffix(".json")
    ruta_props.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = ["npx", "remotion", "render", "src/index.ts", "Cierre", str(salida.resolve()),
           f"--props={ruta_props.resolve()}", "--codec=prores", "--prores-profile=4444",
           "--pixel-format=yuva444p10le", "--image-format=png", "--log=error"]
    nav = st._navegador()
    if nav:
        cmd.append(f"--browser-executable={nav}")
    subprocess.run(cmd, cwd=st.REMOTION, check=True)
    return salida


def anexar(video: Path, tarjeta: Path, duracion_video: float, duracion: float, salida: Path,
           codificacion: list[str], ancho: int, alto: int) -> Path:
    """Congela el último fotograma, lo desenfoca y oscurece, y pone la tarjeta encima."""
    d = f"{duracion_video:.3f}"
    filtro = (f"[0:v]tpad=stop_mode=clone:stop_duration={duracion:.3f},split[a][b];"
              f"[b]gblur=sigma={max(ancho, alto) * 0.015:.1f},eq=brightness=-0.24:contrast=0.85:saturation=0.75[bl];"
              f"[a][bl]overlay=enable='gte(t,{d})'[v1];"
              f"[1:v]scale={ancho}:{alto},setpts=PTS+{d}/TB[t];"
              f"[v1][t]overlay=0:0:format=auto:eof_action=pass[v]")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(tarjeta),
           "-filter_complex", filtro + f";[0:a]apad=pad_dur={duracion:.3f}[a]",
           "-map", "[v]", "-map", "[a]", *codificacion, "-c:a", "pcm_s16le", str(salida)]
    subprocess.run(cmd, check=True)
    return salida
