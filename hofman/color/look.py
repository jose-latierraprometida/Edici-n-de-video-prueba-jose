"""Look creativo: parámetros legibles que se convierten en un LUT 3D."""
from dataclasses import dataclass, field, fields
from pathlib import Path
import tomllib

import numpy as np

from . import transfer as tf

LUMA = np.array([0.2126, 0.7152, 0.0722])


def hex_a_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


@dataclass
class Look:
    nombre: str = "neutro"
    # Corrección técnica (luz lineal). Sirve también para igualar cámaras.
    exposicion: float = 0.0      # en pasos (stops)
    temperatura: float = 0.0     # -1 frío ... +1 cálido
    tinte: float = 0.0           # -1 verde ... +1 magenta
    # Look (en valores de pantalla)
    contraste: float = 0.0       # 0 = igual; 0.3 = marcado
    pivote: float = 0.42
    saturacion: float = 1.0
    negros: float = 0.0          # levanta los negros (efecto "fade")
    blancos: float = 1.0         # techo de las altas luces
    sombras_color: str = "#808080"
    sombras_fuerza: float = 0.0
    altas_color: str = "#808080"
    altas_fuerza: float = 0.0
    # Acabado de cine (no va en el LUT; se aplica con ffmpeg): mist, glow, grano. Ver acabado.py
    acabado: dict = field(default_factory=dict)
    # Look de cámara de cine (fondo desenfocado, viñeta, halation…). Ver cine.py
    cine: dict = field(default_factory=dict)
    # Revelado de película medido en la cara de cada plano. Ver podcast/revelado.py
    final: dict = field(default_factory=dict)

    @classmethod
    def desde_toml(cls, ruta: Path) -> "Look":
        datos = tomllib.loads(Path(ruta).read_text(encoding="utf-8"))
        validos = {f.name for f in fields(cls)}
        desconocidos = set(datos) - validos
        if desconocidos:
            raise ValueError(f"{ruta}: parámetros desconocidos {sorted(desconocidos)}")
        datos.setdefault("nombre", Path(ruta).stem)
        return cls(**datos)

    def con(self, **cambios) -> "Look":
        d = {f.name: getattr(self, f.name) for f in fields(self)}
        d.update({k: v for k, v in cambios.items() if v is not None})
        return Look(**d)


def _balance(lin, look: Look):
    g = 2.0 ** look.exposicion
    t, m = look.temperatura, look.tinte
    ganancia = np.array([1 + 0.10 * t + 0.03 * m, 1 - 0.06 * m, 1 - 0.10 * t + 0.03 * m])
    ganancia /= ganancia @ LUMA  # no cambia el brillo
    return lin * g * ganancia


def _contraste(v, c, pivote):
    if abs(c) < 1e-9:
        return v
    g = 1.0 + c
    v = np.clip(v, 0, 1)
    bajo = pivote * (v / pivote) ** g
    alto = 1 - (1 - pivote) * ((1 - v) / (1 - pivote)) ** g
    return np.where(v < pivote, bajo, alto)


def aplicar_look(v, look: Look):
    """v: RGB de pantalla Rec.709 (0-1), forma (..., 3)."""
    v = _contraste(v, look.contraste, look.pivote)
    y = (v @ LUMA)[..., None]
    v = y + look.saturacion * (v - y)
    for color, fuerza, peso in (
        (look.sombras_color, look.sombras_fuerza, (1 - y) ** 2),
        (look.altas_color, look.altas_fuerza, y ** 2),
    ):
        if fuerza:
            c = hex_a_rgb(color)
            v = v + peso * fuerza * (c - c @ LUMA)
    v = look.negros + v * (look.blancos - look.negros)
    return np.clip(v, 0, 1)


ENTRADAS = ("applelog", "hlg", "rec709")


def transformar(rgb, entrada: str, look: Look):
    """Señal de cámara (0-1) -> imagen final Rec.709 (0-1)."""
    if entrada == "applelog":
        lin = tf.applelog_a_lineal(rgb) @ tf.M_2020_A_709.T
        lin = _balance(np.clip(lin, 0, None), look)
        pantalla = tf.lineal_a_rec709(tf.mapeo_tonal(lin))
    elif entrada == "hlg":
        lin = tf.hlg_a_lineal(rgb) @ tf.M_2020_A_709.T
        lin = _balance(np.clip(lin, 0, None), look)
        # el iPhone expone HLG con mucho margen arriba: menos exposición para conservar cielos y nubes
        pantalla = tf.lineal_a_rec709(tf.mapeo_tonal(lin, exposicion=tf.HLG_EXPOSICION))
    elif entrada == "rec709":
        lin = _balance(tf.rec709_a_lineal(rgb), look)
        pantalla = tf.lineal_a_rec709(lin)
    else:
        raise ValueError(f"entrada desconocida: {entrada} (usa {ENTRADAS})")
    return aplicar_look(pantalla, look)
