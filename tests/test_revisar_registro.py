"""Pruebas del script que exporta las consultas a revisar (👎, fallback y "¿Quisiste decir…?")."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from revisar_registro import main, motivo_revision, revisar  # noqa: E402

EVENTOS = [
    {"texto": "qué becas hay", "intencion": "becas", "confianza": 0.9, "origen": "modelo", "nivel": "respuesta"},
    {"texto": "qué becas hay", "intencion": "becas", "confianza": 0.9, "origen": "modelo", "util": False},
    {"texto": "graduacion", "intencion": "titulacion", "confianza": 0.4, "origen": "fallback", "nivel": "aclaracion"},
    {"texto": "pagar la luz", "intencion": "pagos", "confianza": 0.1, "origen": "fallback", "nivel": "fallback"},
    {"texto": "pagar la luz", "intencion": "pagos", "confianza": 0.1, "origen": "fallback", "nivel": "fallback"},
    {"texto": "eres tonto", "intencion": None, "confianza": 0.0, "origen": "guardrail", "nivel": "fallback"},
    {"texto": None, "intencion": None, "confianza": 0.0, "origen": "fallback", "nivel": "fallback"},
    {"texto": "hola", "intencion": "saludo", "confianza": 0.95, "origen": "modelo", "util": True},
]


def test_motivo_de_cada_caso():
    assert motivo_revision(EVENTOS[0], 0.26) is None            # respuesta normal
    assert motivo_revision(EVENTOS[1], 0.26) == "voto_negativo"
    assert motivo_revision(EVENTOS[2], 0.26) == "aclaracion"
    assert motivo_revision(EVENTOS[3], 0.26) == "fallback"
    assert motivo_revision(EVENTOS[5], 0.26) is None            # guardrail: rechazo correcto
    assert motivo_revision(EVENTOS[7], 0.26) is None            # 👍


def test_registro_viejo_sin_nivel_se_deduce_con_el_umbral():
    viejo = {"texto": "carreras", "intencion": "oferta_educativa", "confianza": 0.4, "origen": "fallback"}
    assert motivo_revision(viejo, 0.26) == "aclaracion"
    assert motivo_revision({**viejo, "confianza": 0.1}, 0.26) == "fallback"


def test_junta_repetidas_y_omite_textos_borrados():
    df = revisar(EVENTOS, 0.26)
    assert list(df.motivo_revision) == ["voto_negativo", "fallback", "aclaracion"]
    assert df.loc[df.texto == "pagar la luz", "veces"].item() == 2
    assert df.texto.notna().all()


def test_main_escribe_csv_y_tolera_lineas_danadas(tmp_path):
    registro = tmp_path / "consultas.jsonl"
    lineas = [json.dumps(e, ensure_ascii=False) for e in EVENTOS] + ["{esto no es json", ""]
    registro.write_text("\n".join(lineas), encoding="utf-8")
    salida = tmp_path / "revision.csv"
    assert main(["--registro", str(registro), "--salida", str(salida)]) == 0
    df = pd.read_csv(salida)
    assert set(df.columns) >= {"motivo_revision", "texto", "intencion", "confianza", "veces"}
    assert len(df) == 3


def test_main_sin_registro_avisa_y_no_truena(tmp_path):
    assert main(["--registro", str(tmp_path / "no_existe.jsonl"), "--salida", str(tmp_path / "x.csv")]) == 1
