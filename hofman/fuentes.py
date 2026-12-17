"""Fuentes de Google Fonts guardadas en el equipo, para renderizar sin depender de internet."""
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path.home() / ".cache" / "hofman" / "fuentes"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def descargar(familia: str, pesos=(400, 500, 600, 700, 800, 900)) -> list[dict]:
    """Devuelve [{"familia", "peso", "ruta"}] con archivos .woff2 (latín) en la caché local."""
    carpeta = CACHE / familia.replace(" ", "_")
    hechos = sorted(carpeta.glob("*.woff2")) if carpeta.exists() else []
    if hechos:
        return [{"familia": familia, "peso": int(p.stem.split("-")[-1]), "ruta": p} for p in hechos]
    carpeta.mkdir(parents=True, exist_ok=True)
    url = ("https://fonts.googleapis.com/css2?family=" + urllib.parse.quote(familia)
           + ":wght@" + ";".join(map(str, pesos)) + "&display=block")
    css = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read().decode()
    out = []
    # cada bloque @font-face trae un comentario con el subconjunto: nos quedamos con «latin»
    for bloque in re.findall(r"/\*\s*([\w-]+)\s*\*/\s*@font-face\s*{([^}]*)}", css):
        subconjunto, cuerpo = bloque
        if subconjunto != "latin":
            continue
        peso = int(re.search(r"font-weight:\s*(\d+)", cuerpo).group(1))
        src = re.search(r"url\((https://[^)]+\.woff2)\)", cuerpo).group(1)
        destino = carpeta / f"{familia.replace(' ', '_')}-{peso}.woff2"
        if not destino.exists():
            with urllib.request.urlopen(src, timeout=60) as r, destino.open("wb") as f:
                shutil.copyfileobj(r, f)
        out.append({"familia": familia, "peso": peso, "ruta": destino})
    if not out:
        raise SystemExit(f"No encontré la fuente «{familia}» en Google Fonts.")
    return out
