"""Pruebas del orquestador y del recuperador."""
import re

import pandas as pd
import pytest

from src import recuperador, router
from src.chatbot import ChatbotUPQ

CLAVES = {"intencion", "confianza", "respuesta", "fuente", "es_fallback", "top3", "origen", "latencia_ms"}


@pytest.fixture(scope="module")
def bot():
    """Un chatbot real, compartido por las pruebas del módulo."""
    return ChatbotUPQ()


def fijar_prediccion(monkeypatch, intencion, confianza):
    """Hace que el router siempre prediga esa intención con esa confianza."""
    top3 = [(intencion, confianza), ("becas", 0.1), ("admision", 0.05)]
    monkeypatch.setattr(router, "predecir",
                        lambda _: {"intencion": intencion, "confianza": confianza, "top3": top3})


# ---------------------------------------------------------------- contrato
@pytest.mark.parametrize("texto", ["hola", "hay beca", "capital de francia", "", None, "x" * 500])
def test_responder_cumple_contrato(bot, texto):
    r = bot.responder(texto)
    assert CLAVES <= r.keys()
    assert r["origen"] in {"guardrail", "cache", "modelo", "fallback"}
    assert isinstance(r["respuesta"], str) and r["respuesta"].strip()


# ---------------------------------------------------------------- tres niveles
def test_confianza_alta_responde(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", 0.95)
    r = bot.responder("hay becas por promedio")
    assert r["nivel"] == "respuesta" and r["origen"] == "modelo" and not r["es_fallback"]
    assert r["fuente"]


def test_confianza_media_pregunta_quisiste_decir(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", (bot.umbral_alto + bot.umbral_bajo) / 2)
    r = bot.responder("algo de becas")
    assert r["nivel"] == "aclaracion" and r["es_fallback"]
    assert r["sugerencias"] == ["becas", "becas", "admision"]  # el top-3 tal cual


def fijar_top3(monkeypatch, top3):
    """Hace que el router siempre regrese ese top-3 (el primero es la predicción)."""
    monkeypatch.setattr(router, "predecir",
                        lambda _: {"intencion": top3[0][0], "confianza": top3[0][1], "top3": top3})


def test_aclaracion_no_sugiere_saludo_despedida_ni_agradecimiento(bot, monkeypatch):
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("agradecimiento", medio), ("titulacion", 0.2), ("despedida", 0.1)])
    r = bot.responder("graduacion")
    assert r["nivel"] == "aclaracion" and r["sugerencias"] == ["titulacion"]


def test_aclaracion_solo_social_da_fallback(bot, monkeypatch):
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("saludo", medio), ("despedida", 0.2), ("agradecimiento", 0.1)])
    r = bot.responder("ehh")
    assert r["nivel"] == "fallback"


def test_confianza_baja_da_fallback_con_contacto(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", bot.umbral_bajo / 2)
    r = bot.responder("cual es la capital de francia")
    assert r["nivel"] == "fallback" and r["origen"] == "fallback"
    assert "442 101 9000" in r["respuesta"]


def test_guardrail_rechaza_vacio(bot):
    r = bot.responder("   ")
    assert r["origen"] == "guardrail" and r["motivo"] == "entrada_vacia"


def test_cada_motivo_de_guardrail_tiene_mensaje(bot):
    from src import guardrails
    motivos = {v for k, v in vars(guardrails).items() if k.isupper() and isinstance(v, str) and v.islower()}
    faltan = motivos - bot.config["motivos_guardrail"].keys()
    assert not faltan, f"Faltan mensajes en config/asistente.json para: {faltan}"


def test_umbrales_vienen_de_config(bot):
    assert 0 < bot.umbral_bajo < bot.umbral_alto <= 1


# ---------------------------------------------------------------- recuperador
def test_recuperador_solo_busca_en_la_intencion():
    fragmentos = recuperador.buscar("ingenieria mecatronica", "becas", k=5)
    assert all(f.intencion == "becas" for f in fragmentos)


def test_recuperador_encuentra_fragmento_relevante():
    fragmentos = recuperador.buscar("olvide mi contraseña del sii", "servicios_escolares")
    assert fragmentos and fragmentos[0].id == "F116"


def test_recuperador_sin_parecido_regresa_vacio():
    assert recuperador.buscar("asdf qwer", "servicios_escolares") == []
    assert recuperador.buscar("hola", "saludo") == []


def test_sin_fragmento_usa_respuesta_corta(bot):
    r = bot.responder_intencion("saludo", "hola")
    assert r["fragmento"] is None
    assert r["respuesta"] == bot.respuestas["saludo"]["respuesta"]


# ---------------------------------------------------------------- registro
def leer_registro(ruta):
    """Eventos del registro JSONL como lista de diccionarios."""
    import json
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]


def test_cada_consulta_queda_registrada(tmp_path):
    ruta = tmp_path / "consultas.jsonl"
    bot = ChatbotUPQ(ruta_registro=ruta)
    bot.responder("hay becas")
    bot.responder("")
    filas = leer_registro(ruta)
    assert len(filas) == 2
    assert filas[0]["texto"] == "hay becas" and "latencia_ms" in filas[0]
    assert filas[1]["origen"] == "guardrail"


def test_registro_no_guarda_datos_personales(tmp_path):
    ruta = tmp_path / "consultas.jsonl"
    ChatbotUPQ(ruta_registro=ruta).responder("mi curp es GOMA850101HQTRRL09")
    fila = leer_registro(ruta)[0]
    assert fila["texto"] is None and fila["motivo"] == "datos_personales"


# ---------------------------------------------------------------- variantes del fallback
def test_fallback_varia_sin_repetir_la_anterior(bot):
    mensajes = [bot._fallback()["respuesta"] for _ in range(20)]
    assert all(a != b for a, b in zip(mensajes, mensajes[1:]))
    assert len(set(mensajes)) > 1
    assert all("442 101 9000" in m for m in mensajes)


def test_todas_las_variantes_del_fallback_traen_contacto(bot):
    assert len(bot.fallbacks) >= 3
    assert all("442 101 9000" in m and "servicios.estudiantiles@upq.edu.mx" in m for m in bot.fallbacks)


# ---------------------------------------------------------------- memoria corta
def test_seguimiento_corto_usa_el_tema_anterior(monkeypatch):
    bot = ChatbotUPQ()
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("costos_pagos", medio), ("oferta_educativa", 0.2), ("becas", 0.1)])
    r = bot.responder("y cuánto dura", contexto="oferta_educativa")
    assert r["contexto_usado"] and r["intencion"] == "oferta_educativa" and r["nivel"] == "respuesta"
    assert r["confianza"] == 0.2


def test_sin_contexto_no_cambia_nada(monkeypatch):
    bot = ChatbotUPQ()
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("costos_pagos", medio), ("oferta_educativa", 0.2), ("becas", 0.1)])
    r = bot.responder("y cuánto dura")
    assert not r["contexto_usado"] and r["nivel"] == "aclaracion"


@pytest.mark.parametrize("texto, top3, contexto", [
    ("y cuánto dura", [("costos_pagos", 0.99), ("oferta_educativa", 0.005), ("becas", 0.005)], "oferta_educativa"),
    ("y cuánto dura la carrera de mecatrónica en la upq", [("costos_pagos", 0.5), ("oferta_educativa", 0.2),
                                                            ("becas", 0.1)], "oferta_educativa"),
    ("y cuánto dura", [("costos_pagos", 0.5), ("becas", 0.2), ("admision", 0.1)], "oferta_educativa"),
    ("y cuánto dura", [("costos_pagos", 0.5), ("saludo", 0.2), ("becas", 0.1)], "saludo"),
])
def test_casos_donde_no_se_usa_el_contexto(monkeypatch, texto, top3, contexto):
    # confianza alta, pregunta larga, tema anterior fuera del top-3, o tema anterior social
    bot = ChatbotUPQ()
    fijar_top3(monkeypatch, top3)
    assert not bot.responder(texto, contexto=contexto)["contexto_usado"]


def test_respuestas_con_contexto_no_se_guardan_en_cache(monkeypatch):
    bot = ChatbotUPQ()
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("costos_pagos", medio), ("oferta_educativa", 0.2), ("becas", 0.1)])
    bot.responder("y cuánto dura", contexto="oferta_educativa")
    assert len(bot.cache) == 0


# ---------------------------------------------------------------- mascotas
def test_mascotas_tienen_avatar_y_sonido(bot):
    from pathlib import Path
    for clave, m in bot.config["mascotas"].items():
        assert m["nombre"] and m["sonido"]
        assert Path(m["avatar"]).exists(), m["avatar"]


def test_el_sonido_de_la_mascota_no_llega_a_las_respuestas(bot):
    sonidos = [m["sonido"] for m in bot.config["mascotas"].values()]
    for texto in ["hola", "hay becas", "capital de francia", "cuando son las vacaciones"]:
        respuesta = bot.responder(texto)["respuesta"]
        assert not any(s in respuesta for s in sonidos)


@pytest.mark.parametrize("texto", ["asdfgh", "a" * 120])
def test_texto_sin_palabras_conocidas_no_usa_el_contexto(bot, texto):
    """Una pregunta sin ninguna palabra del corpus no se contesta con el tema anterior (memoria corta)."""
    r = bot.responder(texto, contexto="biblioteca_actividades")
    assert not r["contexto_usado"] and r["nivel"] != "respuesta"


# ---------------------------------------------------------------- fallback por tema
INTENCIONES_CON_TEMA = {"admision", "oferta_educativa", "becas", "costos_pagos", "servicios_escolares", "titulacion",
                        "ubicacion_transporte", "contacto_horarios", "reinscripcion", "calendario_escolar"}


def test_fallback_por_tema_cuando_la_pregunta_nombra_un_tema(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", bot.umbral_bajo / 2)
    r = bot.responder("cuál es el cupo para aspirantes")
    tema = bot.config["fallback_por_tema"]["admision"]
    assert r["nivel"] == "fallback" and r["origen"] == "fallback" and r["es_fallback"]
    assert r["fallback_tema"] == "admision" and r["sugerencias"] == ["admision"]
    assert r["respuesta"].startswith("Ese dato exacto no lo tengo. Sobre admisión")
    assert tema["pagina"] in r["respuesta"] and tema["contacto"] in r["respuesta"]
    assert r["fuente"] == tema["pagina"]


def test_fallback_generico_si_ningun_tema_coincide(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", bot.umbral_bajo / 2)
    r = bot.responder("cuál es la capital de francia")
    assert r["nivel"] == "fallback" and r["fallback_tema"] is None and r["sugerencias"] == []
    assert r["respuesta"] in bot.fallbacks


def test_fallback_por_tema_solo_con_palabra_completa(bot):
    assert bot.tema_de_la_pregunta("becario") is None          # "beca" no cuenta dentro de "becario"
    assert bot.tema_de_la_pregunta("hay beca") == "becas"
    assert bot.tema_de_la_pregunta("a que hora cierra") == "contacto_horarios"


def test_fallback_por_tema_es_determinista_y_las_frases_pesan_mas(bot):
    # "cambio de carrera" (3 palabras, reinscripción) le gana a "carrera" (1 palabra, carreras).
    assert bot.tema_de_la_pregunta("como hago mi cambio de carrera") == "reinscripcion"
    # Empate: gana el primer tema en el orden de la configuración (admision va antes que costos_pagos).
    assert bot.tema_de_la_pregunta("cuanto cuesta la ficha") == "admision"
    assert [bot.tema_de_la_pregunta("hay clases en la tarde") for _ in range(3)] == ["oferta_educativa"] * 3


@pytest.mark.parametrize("texto", ["cuánto cuesta la colegiatura en la UAQ", "dónde pago el predial",
                                   "cuánto cuesta un iphone", "eres un pinche bot que no sabe de becas"])
def test_los_guardrails_no_usan_fallback_por_tema(bot, monkeypatch, texto):
    fijar_prediccion(monkeypatch, "costos_pagos", bot.umbral_bajo / 2)
    r = bot.responder(texto)
    assert r["origen"] == "guardrail"
    assert r["fallback_tema"] is None and r["sugerencias"] == []
    assert not r["respuesta"].startswith("Ese dato exacto no lo tengo")


def test_aclaracion_dice_el_tema_mas_probable(bot, monkeypatch):
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    fijar_top3(monkeypatch, [("becas", medio), ("costos_pagos", 0.2), ("admision", 0.1)])
    r = bot.responder("algo de dinero")
    assert r["respuesta"].startswith("Creo que preguntas por becas. ¿Es alguno de estos?")
    assert r["sugerencias"] == ["becas", "costos_pagos", "admision"]  # los botones no cambian


def test_config_de_fallback_por_tema_es_valida(bot):
    from src.preprocesamiento import limpiar_texto
    fragmentos = pd.read_csv("data/fragmentos/fragmentos_upq.csv")
    paginas = " ".join(fragmentos.fuente)
    contactos = " ".join(fragmentos[fragmentos.id.isin(["F120", "F121"])].texto)
    temas = bot.config["fallback_por_tema"]
    assert set(temas) == INTENCIONES_CON_TEMA
    for intencion, datos in temas.items():
        assert datos["tema"] and datos["palabras"], intencion
        assert all(p == limpiar_texto(p) for p in datos["palabras"]), f"{intencion}: palabras con acentos o signos"
        assert datos["pagina"] in paginas, f"{intencion}: página que no usa ningún fragmento"
        for correo in re.findall(r"[\w.]+@[\w.]+\w", datos["contacto"]):
            assert correo in contactos, f"{intencion}: {correo} no está en F120/F121"
        for ext in re.findall(r"ext\. ([\d, y]+)", datos["contacto"]):
            assert ext.strip() in contactos or all(n in contactos for n in re.findall(r"\d+", ext)), intencion


# ---------------------------------------------------------------- fragmentos que se elegían mal (modelo real)
@pytest.mark.parametrize("texto, intencion, esperados", [
    ("la upq es del gobierno", "contacto_horarios", {"F131"}),
    ("la upq es pública o del gobierno", "contacto_horarios", {"F131"}),
    ("el pago del examen cubre la inscripción", "costos_pagos", {"F085"}),
    ("una vez adentro hay que pagar algo más", "costos_pagos", {"F085"}),
    ("cada cuánto se paga", "costos_pagos", {"F085"}),
    ("hay comedor", "biblioteca_actividades", {"F125"}),          # antes: respuesta corta de equipos deportivos
    ("hay cafetería", "biblioteca_actividades", {"F125"}),        # antes: "¿Quisiste decir…?"
    ("qué es el examen de habilidades del pensamiento", "admision", {"F141", "F001"}),  # antes: fallback
])
def test_preguntas_que_se_respondian_con_otro_fragmento(bot, texto, intencion, esperados):
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == intencion
    assert r["fragmento"] and r["fragmento"]["id"] in esperados


def test_costo_del_curso_introductorio_no_se_inventa(bot):
    # La convocatoria 2026 no dice si el curso introductorio tiene costo: no hay respuesta directa, sino el
    # fallback por tema de admisión con su página y contacto.
    r = bot.responder("el curso introductorio tiene costo")
    assert r["nivel"] == "fallback" and r["fallback_tema"] == "admision"


@pytest.mark.parametrize("texto", ["cuánto cuesta mecatrónica", "cuánto cuesta el sabatino",
                                   "cuánto cobran por la carta de presentación", "cuánto cuesta la baja"])
def test_precios_de_la_upq_llegan_al_modelo(bot, texto):
    r = bot.responder(texto)
    assert r["origen"] != "guardrail" and r.get("motivo") is None
