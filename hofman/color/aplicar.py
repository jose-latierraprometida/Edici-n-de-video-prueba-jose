"""Preparar los LUT que se aplican a un video (técnico de cámara + look)."""
from pathlib import Path
import hashlib
import os
import sys

from ..medios import detectar_entrada
from ..proyecto import RAIZ
from .look import Look
from .lut import construir_lut

OFICIALES = RAIZ / "luts" / "oficiales"
GENERADOS = RAIZ / "luts" / "generados"


def _huella(look: Look) -> str:
    """Igual en todas las corridas (hash() de Python cambia en cada una) y distinta si cambian las fórmulas."""
    h = hashlib.sha1(repr(look).encode())
    for n in ("look.py", "transfer.py", "lut.py"):
        h.update((Path(__file__).parent / n).read_bytes())
    return h.hexdigest()[:12]


def luts_para(info: dict, entrada: str, look: Look, lut_tecnico: str | None = None, avisar=True) -> list[Path]:
    if entrada == "auto":
        entrada, nota = detectar_entrada(info)
        if avisar:
            print(f"[color] {Path(info['archivo']).name}: {nota}", file=sys.stderr)
    if entrada == "hdr":
        raise SystemExit(f"{info['archivo']}: video HDR PQ, no soportado. Graba en HLG, LOG o Rec.709.")
    luts = []
    if entrada == "dlogm" or lut_tecnico:
        tecnico = Path(lut_tecnico) if lut_tecnico else next(iter(sorted(OFICIALES.glob("*[Dd]-*[Ll]og*[Mm]*.cube"))), None)
        if not tecnico or not tecnico.exists():
            raise SystemExit("Para D-Log M pon el LUT oficial de DJI (D-Log M a Rec.709) en luts/oficiales/ "
                             "o usa --lut-tecnico RUTA.cube")
        luts.append(tecnico)
        entrada = "rec709"
    cache = GENERADOS / f"{entrada}__{look.nombre}__{_huella(look)}.cube"
    if not cache.exists():
        tmp = cache.with_name(f"{cache.stem}.{os.getpid()}.tmp.cube")  # nunca dejar un LUT a medias
        construir_lut(entrada, look, tmp)
        tmp.replace(cache)
    luts.append(cache)
    return luts
