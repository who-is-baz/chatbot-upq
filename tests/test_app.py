"""Prueba de la interfaz (app.py) con AppTest de Streamlit: la carrera de la conversación."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def escribir(at, texto):
    at.chat_input[0].set_value(texto).run()


def ultima_respuesta(at):
    return at.session_state.mensajes[-1]["resultado"]


def test_carrera_seguimiento_y_nueva_conversacion():
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception

    escribir(at, "de qué trata mecatrónica")
    assert at.session_state.ultima_carrera == "meca"
    assert ultima_respuesta(at)["fragmento"]["id"] == "F011"

    escribir(at, "y sus estadías")
    r = ultima_respuesta(at)
    assert r["fragmento"]["id"] == "F042" and r["carrera_usada"] == "meca"
    assert any(m.value.startswith("Sobre Ingeniería Mecatrónica:") for m in at.markdown)
    assert at.session_state.ultima_carrera == "meca"

    at.button(key="nueva_conversacion").click().run()
    assert at.session_state.ultima_carrera is None and at.session_state.mensajes == []
    assert at.session_state.ultima_intencion is None
    assert not at.exception
