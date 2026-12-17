"""Curvas de transferencia y gamuts.

Apple Log: fórmula publicada por Apple en el "Apple Log Profile White Paper".
Gamut de Apple Log: Rec.2020.
"""
import numpy as np

# Apple Log
_R0 = -0.05641088
_RT = 0.01
_C = 47.28711236
_BETA = 0.00964052
_GAMMA = 0.08550479
_DELTA = 0.69336945
_PT = _C * (_RT - _R0) ** 2  # señal en el punto de quiebre


def applelog_a_lineal(p):
    """Señal Apple Log (0-1) -> luz de escena lineal."""
    p = np.asarray(p, dtype=np.float64)
    log = np.exp2((p - _DELTA) / _GAMMA) - _BETA
    cuad = np.sqrt(np.clip(p, 0, None) / _C) + _R0
    return np.where(p >= _PT, log, np.where(p >= 0, cuad, _R0))


def lineal_a_applelog(x):
    """Luz de escena lineal -> señal Apple Log (0-1)."""
    x = np.asarray(x, dtype=np.float64)
    log = _GAMMA * np.log2(np.maximum(x, _RT) + _BETA) + _DELTA
    cuad = _C * (np.clip(x, _R0, None) - _R0) ** 2
    return np.where(x >= _RT, log, np.where(x >= _R0, cuad, 0.0))


# Rec.2020 -> Rec.709 (luz lineal)
M_2020_A_709 = np.array([
    [1.6604910, -0.5876411, -0.0728499],
    [-0.1245505, 1.1328999, -0.0083494],
    [-0.0181508, -0.1005789, 1.1187297],
])

GAMMA_PANTALLA = 2.4  # BT.1886


def rec709_a_lineal(v):
    return np.clip(np.asarray(v, dtype=np.float64), 0, 1) ** GAMMA_PANTALLA


def lineal_a_rec709(x):
    return np.clip(np.asarray(x, dtype=np.float64), 0, 1) ** (1 / GAMMA_PANTALLA)


def mapeo_tonal(x, exposicion=0.6):
    """Curva fílmica (aprox. ACES de Narkowicz): escena lineal -> pantalla lineal.

    Comprime las altas luces con suavidad en vez de quemarlas.
    """
    x = np.clip(np.asarray(x, dtype=np.float64), 0, None) * exposicion
    y = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    return np.clip(y, 0, 1)
