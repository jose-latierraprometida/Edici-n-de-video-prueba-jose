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


def ttf(familia: str, peso: int = 700) -> Path:
    """Archivo .ttf de una fuente de Google Fonts (para dibujar con Pillow, que no lee .woff2)."""
    carpeta = CACHE / familia.replace(" ", "_")
    destino = carpeta / f"{familia.replace(' ', '_')}-{peso}.ttf"
    if destino.exists():
        return destino
    carpeta.mkdir(parents=True, exist_ok=True)
    url = "https://fonts.googleapis.com/css2?family=" + urllib.parse.quote(familia) + f":wght@{peso}"
    # con un agente sencillo Google Fonts entrega .ttf en vez de .woff2
    css = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                                 timeout=30).read().decode()
    m = re.search(r"url\((https://[^)]+\.ttf)\)", css)
    if not m:
        raise SystemExit(f"No encontré «{familia}» {peso} en .ttf en Google Fonts.")
    with urllib.request.urlopen(m.group(1), timeout=60) as r, destino.open("wb") as f:
        shutil.copyfileobj(r, f)
    return destino


def ancha(familia: str, ancho: int = 125) -> dict:
    """La versión ancha (expanded) de una fuente variable que la tenga, con todos sus pesos en un archivo."""
    carpeta = CACHE / f"{familia.replace(' ', '_')}_Ancha"
    destino = carpeta / f"{familia.replace(' ', '_')}_Ancha.woff2"
    if not destino.exists():
        carpeta.mkdir(parents=True, exist_ok=True)
        url = ("https://fonts.googleapis.com/css2?family=" + urllib.parse.quote(familia) + f":wdth,wght@{ancho},100..900&display=block")
        css = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read().decode()
        src = [re.search(r"url\((https://[^)]+\.woff2)\)", c).group(1)
               for n, c in re.findall(r"/\*\s*([\w-]+)\s*\*/\s*@font-face\s*{([^}]*)}", css) if n == "latin"]
        with urllib.request.urlopen(src[0], timeout=60) as r, destino.open("wb") as f:
            shutil.copyfileobj(r, f)
    return {"familia": f"{familia} Ancha", "peso": "100 900", "ruta": destino}
