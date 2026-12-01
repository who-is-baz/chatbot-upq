"""Pruebas de scripts/calibrar_fragmento.py: la regla con la que se elige umbral_fragmento (S)."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("calibrar_fragmento", RAIZ / "scripts" / "calibrar_fragmento.py")
calibrar_fragmento = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibrar_fragmento)

# 20 válidas de confianza media con similitud 0.305, 0.315, …, 0.495; las dos más bajas tienen la intención mal.
SIM = 0.305 + 0.01 * np.arange(20)
ACIERTO = np.arange(20) >= 2


@pytest.mark.parametrize("sim_ajenas, esperado", [
    (np.array([0.10]), 0.32),          # manda el acierto: con 0.31 queda 18 de 19 (94.7 %), con 0.32 18 de 18
    (np.array([0.10, 0.345]), 0.35),   # manda la ajena: S tiene que quedar arriba de 0.345
    (np.array([]), 0.32),              # sin ajenas en confianza media
    (np.array([0.99]), None),          # la única S sin ajenas deja menos de 5 respondidas
])
def test_elige_el_s_mas_bajo_sin_ajenas_y_con_95_de_acierto(sim_ajenas, esperado):
    assert calibrar_fragmento.elegir_umbral(SIM, ACIERTO, sim_ajenas) == esperado


def test_sin_fragmento_nunca_se_responde():
    # SIN_FRAGMENTO (-1) no alcanza ni S = 0: esas preguntas siguen en "¿Quisiste decir…?".
    sim = np.concatenate([SIM, np.full(30, calibrar_fragmento.SIN_FRAGMENTO)])
    acierto = np.concatenate([ACIERTO, np.zeros(30, dtype=bool)])
    assert calibrar_fragmento.elegir_umbral(sim, acierto, np.array([0.10])) == 0.32


def test_ningun_s_cumple_si_todas_estan_mal():
    assert calibrar_fragmento.elegir_umbral(SIM, np.zeros(20, dtype=bool), np.array([])) is None


def test_curva_cuenta_respondidas_acierto_y_ajenas():
    tabla = calibrar_fragmento.curva(SIM, ACIERTO, np.array([0.345]), [0.30, 0.35])
    assert tabla.validas_respondidas.tolist() == [20, 15]
    assert tabla.acierto_intencion.tolist() == [0.9, 1.0]
    assert tabla.ajenas_respondidas.tolist() == [1, 0]
