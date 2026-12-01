"""Pruebas de scripts/evaluar_prueba.py: columna opcional fragmento_esperado."""
import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("evaluar_prueba", RAIZ / "scripts" / "evaluar_prueba.py")
evaluar_prueba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluar_prueba)


def resultado(intencion, nivel="respuesta", fragmento=None, herramienta=None):
    """Un dict con las claves que usa evaluar_prueba, como lo devuelve ChatbotUPQ.responder()."""
    return {"intencion": intencion, "nivel": nivel, "origen": "modelo", "confianza": 0.9,
            "top3": [(intencion, 0.9)], "herramienta": herramienta,
            "fragmento": {"id": fragmento} if fragmento else None}


# ---------------------------------------------------------------- qué fragmento dio y si era el esperado
@pytest.mark.parametrize("r, esperado", [
    (resultado("becas", fragmento="F090"), "F090"),
    (resultado("contacto_horarios", herramienta="contacto"), "herramienta"),
    (resultado("becas"), "corta"),
])
def test_fragmento_obtenido(r, esperado):
    assert evaluar_prueba.fragmento_obtenido(r) == esperado


@pytest.mark.parametrize("esperado, obtenido, correcto", [
    ("F001", "F001", True),
    ("F001", "F005", False),
    ("F001|F002", "F002", True),
    (" F001 | F002 ", "F002", True),
    ("herramienta|F093", "herramienta", True),
    ("corta|F120", "corta", True),
    ("F120", "corta", False),
    ("", "F001", None),          # vacío: esa fila no se mide
    (float("nan"), "F001", None),  # así llega una celda vacía con pandas
])
def test_fragmento_correcto(esperado, obtenido, correcto):
    assert evaluar_prueba.fragmento_correcto(esperado, obtenido) is correcto


# ---------------------------------------------------------------- main con y sin la columna
class BotFalso:
    """Contesta según un dict texto -> resultado, sin cargar el modelo."""

    respuestas = {}

    def __init__(self, ruta_registro=None):
        pass

    def responder(self, texto):
        return self.respuestas[texto]


@pytest.fixture
def bot_falso(monkeypatch):
    BotFalso.respuestas = {
        "a": resultado("becas", fragmento="F090"),             # fragmento correcto
        "b": resultado("admision", fragmento="F005"),          # otro fragmento
        "c": resultado("costos_pagos", fragmento="F085"),      # sin fragmento esperado: no se mide
        "d": resultado("becas", nivel="aclaracion"),           # no directa: no se mide
        "e": resultado("calendario_escolar", herramienta="calendario"),
        "f": resultado("becas"),                               # "corta" pero en la intención equivocada
    }
    monkeypatch.setattr(evaluar_prueba, "ChatbotUPQ", BotFalso)


def test_main_mide_fragmentos_en_directas(tmp_path, bot_falso, capsys):
    ruta = tmp_path / "prueba.csv"
    ruta.write_text(
        "texto,intencion_esperada,fragmento_esperado\n"
        "a,becas,F090\n"
        "b,admision,F001\n"
        "c,costos_pagos,\n"
        "d,becas,F090\n"
        "e,calendario_escolar,herramienta|F093\n"
        "f,reinscripcion,corta\n",
        encoding="utf-8")
    evaluar_prueba.main(ruta)
    salida = capsys.readouterr().out
    assert "Fragmento correcto en directas: 2 de 4" in salida
    assert "Directas con otro fragmento:" in salida


def test_main_sin_columna_funciona_como_antes(tmp_path, bot_falso, capsys):
    ruta = tmp_path / "prueba.csv"
    ruta.write_text("texto,intencion_esperada\na,becas\nb,admision\n", encoding="utf-8")
    evaluar_prueba.main(ruta)
    salida = capsys.readouterr().out
    assert "Válidas con respuesta directa: 2 (100%), correctas: 100%" in salida
    assert "Fragmento" not in salida
