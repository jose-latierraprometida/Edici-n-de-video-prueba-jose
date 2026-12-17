"""B-roll de stock con la API de Coverr (https://api.coverr.co/docs/videos/).

La clave NUNCA va en el repositorio (es público). Va en ~/.config/hofman/claves.toml:

    [coverr]
    api_key = "..."

o en la variable de entorno COVERR_API_KEY. Con clave gratuita (Demo) Coverr pide un enlace
visible «Videos by Coverr» en algún lugar de la app (no en cada video); Pro no pide crédito.

    python -m hofman broll buscar "montañas con niebla" --vertical
    python -m hofman broll bajar <id> -o clip.mp4
"""
import json
import os
import tomllib
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://api.coverr.co"
CLAVES = Path.home() / ".config" / "hofman" / "claves.toml"


def clave() -> str:
    k = os.environ.get("COVERR_API_KEY")
    if not k and CLAVES.exists():
        k = (tomllib.loads(CLAVES.read_text(encoding="utf-8")).get("coverr") or {}).get("api_key")
    if not k:
        raise SystemExit("Falta la clave de Coverr: ponla en ~/.config/hofman/claves.toml ([coverr] api_key = \"…\") "
                         "o en COVERR_API_KEY. Se saca en coverr.co → Perfil → API.")
    return k


def _get(ruta: str, params: dict | None = None, metodo: str = "GET"):
    url = BASE + ruta + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=metodo, headers={"x-api-key": clave(), "User-Agent": "hofman"})
    with urllib.request.urlopen(req, timeout=30) as r:
        cuerpo = r.read()
    return json.loads(cuerpo) if cuerpo else None


def parametros(consulta: str, vertical: bool | None = None, sin_ia: bool = True, pagina: int = 0,
               por_pagina: int = 20) -> dict:
    filtros = []
    if vertical is not None:
        filtros.append(f"is_vertical:{str(vertical).lower()}")
    if sin_ia:
        filtros.append("-is_ai_generated:true")
    p = {"query": consulta, "page": pagina, "page_size": por_pagina, "urls": "true"}
    if filtros:
        p["filter"] = " ".join(filtros)  # TODO: confirmar con clave real cómo se combinan varios filtros
    return p


def resumir(respuesta: dict) -> list[dict]:
    return [{"id": h["id"], "titulo": h.get("title"), "duracion": h.get("duration"),
             "vertical": h.get("is_vertical"), "aspecto": h.get("aspect_ratio"),
             "miniatura": h.get("thumbnail"), "mp4": (h.get("urls") or {}).get("mp4_download")}
            for h in respuesta.get("hits", [])]


def buscar(consulta: str, **kw) -> list[dict]:
    return resumir(_get("/videos", parametros(consulta, **kw)))


def bajar(video_id: str, salida: Path) -> Path:
    v = _get(f"/videos/{urllib.parse.quote(video_id)}", {"urls": "true"})
    url = (v.get("urls") or {}).get("mp4_download")
    if not url:
        raise SystemExit(f"Coverr no dio enlace de descarga para {video_id}.")
    salida.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hofman"}), timeout=120) as r:
        salida.write_bytes(r.read())
    try:  # Coverr recomienda avisar la descarga (cuenta contra el límite de llamadas)
        _get(f"/videos/{urllib.parse.quote(video_id)}/stats/downloads", metodo="PATCH")
    except Exception:  # noqa: BLE001 - es opcional
        pass
    (salida.with_suffix(".json")).write_text(json.dumps({"fuente": "Coverr", "id": video_id,
                                                         "titulo": v.get("title")}, ensure_ascii=False))
    return salida
