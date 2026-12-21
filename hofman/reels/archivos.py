"""Huella de los videos y escritura segura de los JSON del reel.

Va aparte de medios.py para que un render largo que ya estaba corriendo (con el medios.py de antes en
memoria) no se caiga al cargar la transcripción."""
import hashlib
import json
import os
from pathlib import Path


def firma(ruta: Path) -> str:
    """Huella del contenido (tamaño + principio + final). No cambia al copiar, mover o renombrar el archivo."""
    trozo = 1 << 18
    with open(ruta, "rb") as f:
        tam = os.fstat(f.fileno()).st_size
        h = hashlib.sha1(str(tam).encode() + f.read(trozo))
        f.seek(max(tam - trozo, 0))
        h.update(f.read(trozo))
    return h.hexdigest()[:16]


def guardar_json(ruta: Path, datos, indent: int | None = 1) -> Path:
    """Escribe en un temporal y lo pone en su lugar al final: si algo se interrumpe, no queda un JSON a medias."""
    tmp = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=indent), encoding="utf-8")
    tmp.replace(ruta)
    return ruta
