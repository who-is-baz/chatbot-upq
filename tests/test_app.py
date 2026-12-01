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


def test_conversacion_corta_botones_y_memoria():
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    escribir(at, "qué tipos de becas hay")
    assert at.session_state.ultima_intencion == "becas"

    # "ok" no cambia el tema; su botón manda la pregunta relacionada como si la escribiera el usuario.
    escribir(at, "ok")
    r = ultima_respuesta(at)
    assert r["origen"] == "conversacion" and at.session_state.ultima_intencion == "becas"
    assert not at.exception
    boton = at.button(key="conversacion_3_0")
    pregunta = r["botones"][0]["pregunta"]
    assert boton.label == pregunta and at.session_state.sugerencia == pregunta
    boton.click().run()
    assert at.session_state.mensajes[-2]["texto"] == pregunta and not at.exception

    # "no entendí": el botón vuelve al tema anterior (responde la intención, como las tarjetas).
    tema = at.session_state.ultima_intencion  # la pregunta del botón anterior pudo cambiar de tema
    escribir(at, "no entendí")
    assert ultima_respuesta(at)["botones"][0]["intencion"] == tema
    at.button(key="conversacion_7_0").click().run()
    assert ultima_respuesta(at)["intencion"] == tema and not at.exception

    # "no gracias": sin botones y sin tocar la memoria.
    escribir(at, "no gracias")
    assert ultima_respuesta(at)["botones"] == [] and at.session_state.ultima_intencion == tema
