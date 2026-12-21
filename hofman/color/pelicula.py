"""Acabado de película (LUT propio): la imagen gana cuerpo sin cerrar los negros ni quemar los blancos.

Imita lo que hace una copia de cine: más separación en los tonos medios, color que se vuelve más denso (más oscuro) en vez
de más chillón, sombras apenas petróleo y luces apenas cálidas. `fuerza` 0-1; 0.5 ya se nota y sigue siendo sutil."""
from __future__ import annotations

import numpy as np

from .piel import _curva, a_lab, de_lab


def pelicula(v, fuerza: float = 0.5):
    q = a_lab(v)
    L = np.clip(q[..., 0], 0, 100)
    # curva: el negro y el blanco se quedan donde están; bajan los medios-oscuros y suben apenas los medios-claros
    n = _curva(L, [0, 8, 28, 55, 78, 100], [0, 8 - 1.2 * fuerza, 28 - 5.5 * fuerza, 55 - 1.0 * fuerza, 78 + 1.2 * fuerza, 100])
    c = np.hypot(q[..., 1], q[..., 2])
    # color con cuerpo: sube en lo que tiene poco o medio color; lo muy saturado (madera, pasto) no sube
    k = 1 + .17 * fuerza * np.clip((c - 6) / 10, 0, 1) * np.clip((62 - c) / 30, 0, 1)
    n = n - fuerza * .07 * np.clip(c - 14, 0, 40)                    # densidad: el color fuerte pesa
    ab = q[..., 1:] * k[..., None]
    s, a = np.clip(1 - L / 45, 0, 1) * np.clip(L / 10, 0, 1), np.clip((L - 55) / 45, 0, 1) * np.clip((100 - L) / 12, 0, 1)
    neutro = np.exp(-(c / 18) ** 2)                                  # el tinte va en grises y telas, no en la piel
    ab = ab + fuerza * (neutro * s)[..., None] * np.array([-3.0, -4.5]) + fuerza * (neutro * a)[..., None] * np.array([.8, 3.6])
    return de_lab(np.concatenate([np.clip(n, 0, 100)[..., None], ab], -1))
