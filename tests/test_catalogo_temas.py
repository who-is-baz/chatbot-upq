"""Pruebas del catálogo de preguntas por tema (menú "Temas"): cada pregunta se responde directo y en su tema."""
import json
from pathlib import Path

import pytest

from src.chatbot import NIVEL_RESPUESTA, ChatbotUPQ

CATALOGO = json.loads(Path("config/asistente.json").read_text(encoding="utf-8"))["catalogo_temas"]
CASOS = [(t["tema"], t["intenciones"], pregunta)
         for t in CATALOGO for preguntas in t["subtemas"].values() for pregunta in preguntas]


@pytest.fixture(scope="module")
def bot():
    """Un chatbot real, compartido por las pruebas del módulo."""
    return ChatbotUPQ()


@pytest.mark.parametrize("tema, intenciones, pregunta", CASOS)
def test_cada_pregunta_del_catalogo_se_responde_directo_en_su_tema(bot, tema, intenciones, pregunta):
    r = bot.responder(pregunta)
    assert r["nivel"] == NIVEL_RESPUESTA and r["intencion"] in intenciones, (tema, r["intencion"], r["confianza"])


def test_catalogo_sin_preguntas_repetidas_ni_subtemas_vacios():
    preguntas = [p for _, _, p in CASOS]
    assert len(preguntas) == len(set(preguntas))
    assert all(t["subtemas"] and all(t["subtemas"].values()) for t in CATALOGO)


def test_las_intenciones_del_catalogo_existen(bot):
    assert {i for t in CATALOGO for i in t["intenciones"]} <= bot.respuestas.keys()
