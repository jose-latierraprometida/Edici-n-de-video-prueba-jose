"""La canción del reel: Hofman escoge por dónde entra y, si es corta, la repite sin que se note."""
import numpy as np

from hofman.podcast.voz import leer_audio
from hofman.sonido.sintesis import SR
from hofman.sonido.sonorizar import _pista_a_medida
from tests.test_pista import cancion


def test_larga_y_corta_llenan_el_reel(tmp_path):
    cancion(tmp_path / "c.wav")
    for dur in (12.0, 130.0):
        x = leer_audio(str(_pista_a_medida(tmp_path / "c.wav", dur, tmp_path / "m.wav")), SR)
        assert abs(len(x) / SR - dur) < 0.05
        v = np.sqrt((x[: int((dur - 3) * SR)].mean(1)[: int((dur - 3)) * SR].reshape(-1, SR) ** 2).mean(1))
        assert v.min() > v.max() * 0.02                 # nunca se queda en silencio
        assert np.abs(x[-200:]).max() < 0.01            # cierra suave
