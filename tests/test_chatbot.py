"""Pruebas del orquestador y del recuperador."""
import re

import pandas as pd
import pytest

from src import recuperador, router
from src.chatbot import ChatbotUPQ
from src.preprocesamiento import limpiar_texto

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
    assert r["origen"] in {"guardrail", "cache", "modelo", "modelo+fragmento", "fallback"}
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
    assert bot.umbral_fragmento is not None and 0 < bot.umbral_fragmento <= 1


# ---------------------------------------------------------------- confianza media con fragmento fuerte
FUERTE = "cómo saco mi pase de estacionamiento"  # F117 (estacionamiento), similitud ~0.54
DEBIL = "requisitos de la beca"                  # F090 (becas), similitud ~0.29: hay fragmento, pero no basta


def similitud(texto, intencion):
    """Similitud del mejor fragmento de la intención, como la ve el chatbot (None si no hay fragmento)."""
    fragmentos = recuperador.buscar(texto, intencion, k=1)
    return fragmentos[0].similitud if fragmentos else None


def test_confianza_media_con_fragmento_fuerte_responde(monkeypatch):
    bot = ChatbotUPQ()
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    assert similitud(FUERTE, "servicios_escolares") >= bot.umbral_fragmento
    fijar_prediccion(monkeypatch, "servicios_escolares", medio)
    r = bot.responder(FUERTE)
    assert r["nivel"] == "respuesta" and r["origen"] == "modelo+fragmento" and not r["es_fallback"]
    assert r["intencion"] == "servicios_escolares" and r["confianza"] == medio
    assert r["fragmento"]["id"] == "F117" and r["fragmento"]["similitud"] >= bot.umbral_fragmento
    assert r["fuente"] and r["sugerencias"] == [] and r["herramienta"] is None
    assert bot.responder(FUERTE)["origen"] == "cache"  # no cambia con el día: se guarda como las del modelo


@pytest.mark.parametrize("texto, intencion", [
    (DEBIL, "becas"),                                           # hay fragmento, pero con similitud baja
    ("cual es la capital de francia", "contacto_horarios"),     # ningún fragmento se parece
])
def test_confianza_media_con_fragmento_debil_aclara(monkeypatch, texto, intencion):
    bot = ChatbotUPQ()
    medio = (bot.umbral_alto + bot.umbral_bajo) / 2
    sim = similitud(texto, intencion)
    assert sim is None or sim < bot.umbral_fragmento
    fijar_prediccion(monkeypatch, intencion, medio)
    r = bot.responder(texto)
    assert r["nivel"] == "aclaracion" and r["origen"] == "fallback" and r["es_fallback"]
    assert r["fragmento"] is None and r["sugerencias"] == [intencion, "becas", "admision"]


def test_umbral_fragmento_incluye_el_valor_exacto_y_se_puede_apagar(monkeypatch):
    sim = similitud(FUERTE, "servicios_escolares")
    for umbral, nivel in [(sim, "respuesta"), (sim + 1e-6, "aclaracion"), (None, "aclaracion")]:
        bot = ChatbotUPQ()  # uno nuevo cada vez, para que la caché no conteste
        bot.umbral_fragmento = umbral
        fijar_prediccion(monkeypatch, "servicios_escolares", (bot.umbral_alto + bot.umbral_bajo) / 2)
        assert bot.responder(FUERTE)["nivel"] == nivel, umbral


def test_config_sin_umbral_fragmento_aclara_como_antes(tmp_path, monkeypatch):
    import json
    import shutil
    from src.chatbot import RAIZ
    umbrales = json.loads((RAIZ / "models" / "config.json").read_text(encoding="utf-8"))
    umbrales.pop("umbral_fragmento", None)
    for carpeta in ("models", "config", "data"):
        (tmp_path / carpeta).mkdir()
    (tmp_path / "models" / "config.json").write_text(json.dumps(umbrales), encoding="utf-8")
    shutil.copy(RAIZ / "config" / "asistente.json", tmp_path / "config")
    shutil.copy(RAIZ / "data" / "corpus_upq.csv", tmp_path / "data")
    bot = ChatbotUPQ(raiz=tmp_path)
    assert bot.umbral_fragmento is None
    fijar_prediccion(monkeypatch, "servicios_escolares", (bot.umbral_alto + bot.umbral_bajo) / 2)
    assert bot.responder(FUERTE)["nivel"] == "aclaracion"


def test_ajena_parecida_a_un_tema_sigue_en_aclaracion(monkeypatch):
    # La ajena de calibración con el fragmento más parecido (F118, ubicación) no llega al umbral.
    bot = ChatbotUPQ()
    texto = "cómo llego al aeropuerto de Querétaro"
    assert similitud(texto, "ubicacion_transporte") < bot.umbral_fragmento
    fijar_prediccion(monkeypatch, "ubicacion_transporte", (bot.umbral_alto + bot.umbral_bajo) / 2)
    assert bot.responder(texto)["nivel"] == "aclaracion"


def test_ajenas_no_cambian_con_el_nivel_nuevo():
    # data/fuera_de_alcance.csv solo se usa para medir: con y sin umbral_fragmento, cada ajena termina igual
    # y ninguna recibe respuesta directa.
    ajenas = pd.read_csv("data/fuera_de_alcance.csv").texto
    con, sin = ChatbotUPQ(), ChatbotUPQ()
    sin.umbral_fragmento = None

    def resumen(r):
        return r["nivel"], r["origen"], r["intencion"], r["fallback_tema"], r["sugerencias"]

    respuestas = [con.responder(t) for t in ajenas]
    assert [resumen(r) for r in respuestas] == [resumen(sin.responder(t)) for t in ajenas]
    assert [t for t, r in zip(ajenas, respuestas) if r["nivel"] == "respuesta"] == []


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
                        "ubicacion_transporte", "contacto_horarios", "reinscripcion", "calendario_escolar",
                        "estadias", "servicio_social", "ingles_idiomas", "movilidad_intercambio",
                        "biblioteca_actividades", "orientacion_vocacional"}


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
    correos = " ".join(fragmentos.texto)  # cualquier correo que cite un fragmento
    directorio = " ".join(fragmentos[fragmentos.id.isin(["F120", "F121"])].texto)  # las extensiones, del directorio
    temas = bot.config["fallback_por_tema"]
    assert set(temas) == INTENCIONES_CON_TEMA
    for intencion, datos in temas.items():
        assert datos["tema"] and datos["palabras"], intencion
        assert all(p == limpiar_texto(p) for p in datos["palabras"]), f"{intencion}: palabras con acentos o signos"
        assert datos["pagina"] in paginas, f"{intencion}: página que no usa ningún fragmento"
        for correo in re.findall(r"[\w.]+@[\w.]+\w", datos["contacto"]):
            assert correo in correos, f"{intencion}: {correo} no está en ningún fragmento"
        for ext in re.findall(r"ext\. ([\d, y]+)", datos["contacto"]):
            assert ext.strip() in directorio or all(n in directorio for n in re.findall(r"\d+", ext)), intencion


# Cada palabra nueva del fallback por tema, en una frase corta, lleva a su tema (texto ya limpio).
@pytest.mark.parametrize("texto, esperado", [
    ("hay turnos", "oferta_educativa"), ("hay turno matutino", "oferta_educativa"),
    ("clases en el vespertino", "oferta_educativa"), ("horario de clases", "oferta_educativa"),
    ("esta acreditada la carrera", "oferta_educativa"), ("tiene acreditacion", "oferta_educativa"),
    ("tiene validez oficial", "oferta_educativa"), ("esta en la sep", "oferta_educativa"),
    ("puedo visitar la upq", "oferta_educativa"), ("hacen recorridos", "oferta_educativa"),
    ("donde pido informes", "oferta_educativa"),
    ("cual es el horario", "contacto_horarios"), ("la pagina oficial", "contacto_horarios"),
    ("hay seguridad en la upq", "contacto_horarios"), ("cuantos alumnos hay", "contacto_horarios"),
    ("matricula de la upq", "contacto_horarios"),
    ("cuantos campus tiene", "ubicacion_transporte"), ("horario del camion", "ubicacion_transporte"),
    ("tengo seguro", "servicios_escolares"), ("seguro medico", "servicios_escolares"),
    ("boleta", "servicios_escolares"), ("mis calificaciones", "servicios_escolares"),
    ("certificado de estudios", "servicios_escolares"), ("certificado de bachillerato", "admision"),
    ("cedula", "titulacion"),
    ("hay psicologo", "biblioteca_actividades"), ("hay enfermeria", "biblioteca_actividades"),
    ("hay medico", "biblioteca_actividades"), ("tienen gimnasio", "biblioteca_actividades"),
    ("hay comedor", "biblioteca_actividades"), ("venden comida en la cafeteria", "biblioteca_actividades"),
    ("horario de la biblioteca", "biblioteca_actividades"),
    ("necesito empresa", "estadias"), ("me piden una carta", "estadias"), ("quien es mi coordinador", "estadias"),
    ("carta de presentacion", "estadias"), ("formato f01", "estadias"), ("regimen fiscal", "estadias"),
    ("carta de presentacion del servicio social", "servicio_social"), ("carta de termino", "servicio_social"),
    ("clases de ingles", "ingles_idiomas"), ("hay frances", "ingles_idiomas"),
    ("certificado de ingles", "ingles_idiomas"),
    ("intercambio a canada", "movilidad_intercambio"), ("beca de movilidad", "movilidad_intercambio"),
    ("no se que estudiar", "orientacion_vocacional"), ("que carrera me recomiendas", "orientacion_vocacional"),
    # "que estudiar" suelto chocaba con "por que estudiar aqui" (ventajas de la UPQ, no orientación vocacional).
    ("y por que estudiar aqui", None),
])
def test_palabras_nuevas_del_fallback_por_tema(bot, texto, esperado):
    assert bot.tema_de_la_pregunta(texto) == esperado


def test_tema_nuevo_da_su_pagina_y_contacto(bot, monkeypatch):
    fijar_prediccion(monkeypatch, "becas", bot.umbral_bajo / 2)
    r = bot.responder("hay enfermería")
    tema = bot.config["fallback_por_tema"]["biblioteca_actividades"]
    assert r["fallback_tema"] == "biblioteca_actividades" and r["sugerencias"] == ["biblioteca_actividades"]
    assert tema["pagina"] in r["respuesta"] and tema["contacto"] in r["respuesta"]


def test_ninguna_ajena_activa_el_fallback_por_tema(bot):
    # data/fuera_de_alcance.csv solo se usa para medir: aquí se comprueba que ninguna ajena recibe
    # "Ese dato exacto no lo tengo. Sobre {tema}…" (lo correcto es el rechazo o el fallback genérico).
    ajenas = pd.read_csv("data/fuera_de_alcance.csv").texto
    con_tema = [t for t in ajenas if bot.responder(t)["fallback_tema"]]
    assert con_tema == []


# ---------------------------------------------------------------- estancias y estadías (F145-F149) y matrícula (F150)
@pytest.mark.parametrize("texto, intencion, esperado", [
    ("cómo me registro para la estancia I", "estadias", "F145"),
    ("pasos para registrar mi estadía", "estadias", "F145"),
    ("dónde consigo empresa para la estadía", "estadias", "F145"),
    ("cómo registro una empresa que encontré yo", "estadias", "F146"),
    ("qué régimen debe tener la empresa de la estadía", "estadias", "F146"),
    ("qué papeles necesita la empresa de mi estadía", "estadias", "F146"),
    ("cómo pido la carta de presentación de estadía", "estadias", "F147"),
    ("la empresa me pide carta de presentación", "estadias", "F147"),
    ("dónde solicito la carta de presentación para mi estancia", "estadias", "F147"),
    ("quién es el coordinador de estadías de mecatrónica", "estadias", "F148"),
    ("quién es el coordinador de estadías de comercio internacional", "estadias", "F148"),
    ("correo del coordinador de estancias de IDIA", "estadias", "F148"),
    ("qué es el F01 de estadías", "estadias", "F149"),
    ("dónde entrego el F02 de la estancia", "estadias", "F149"),
    ("quién sube la carta de liberación de estadía", "estadias", "F149"),
    ("cuántos estudiantes tiene la universidad", "contacto_horarios", "F150"),
    ("cuántos egresados tiene la upq", "contacto_horarios", "F150"),
])
def test_preguntas_de_estadias_y_matricula_van_a_su_fragmento(bot, texto, intencion, esperado):
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == intencion
    assert r["fragmento"] and r["fragmento"]["id"] == esperado


@pytest.mark.parametrize("texto, correo", [
    ("quién es el coordinador de estadías de mecatrónica", "arturo.hernandez@upq.mx"),
    ("correo del coordinador de estancias de IDIA", "pamela.ibarra@upq.edu.mx"),
])
def test_coordinador_por_carrera_trae_su_correo(bot, texto, correo):
    # Antes, "estadías + carrera" daba las estadías del plan (F042, F033) o el contacto general de Vinculación.
    r = bot.responder(texto)
    assert r["herramienta"] is None and correo in r["respuesta"]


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


# ---------------------------------------------------------------- costo + carrera, historia contra matrícula y reintentos
# Ninguna de estas frases está en el corpus (lo comprueba test_frases_de_patrones_no_estan_en_el_corpus).
COSTO_CARRERA = ["cuánto cuesta mecatrónica", "cuanto cuesta la carrera de ia", "precio de ingeniería en software",
                 "colegiatura de administración", "cuánto pago en comercio internacional", "cuánto cuesta la mixta",
                 "costo de la modalidad sabatina", "cuánto cuesta estudiar automotriz en la upq", "cuánto cuesta TI"]
COSTO_MAESTRIA = ["cuanto cuesta la maestria", "cuánto cuesta el posgrado", "precio de la maestría MISTA"]
ANTIGUEDAD = ["cuántos años tiene la politécnica de querétaro", "antigüedad de la upq",
              "en qué año se fundó la universidad", "hace cuántos años que existe la upq"]
MATRICULA = ["cuántos alumnos tiene la upq", "cuántos estudiantes hay en la upq", "cuántos alumnos hay en la upq",
             "cuántos egresados tiene la upq"]
REINTENTO = ["si no quedo puedo volver a intentarlo", "hay otro examen más adelante", "abren otra convocatoria",
             "segundo periodo de admisión"]


def test_frases_de_patrones_no_estan_en_el_corpus():
    from src.preprocesamiento import limpiar_texto
    corpus = set(pd.read_csv("data/corpus_upq.csv").texto.map(limpiar_texto))
    todas = COSTO_CARRERA + COSTO_MAESTRIA + ANTIGUEDAD + MATRICULA + REINTENTO
    assert [t for t in todas if limpiar_texto(t) in corpus] == []


@pytest.mark.parametrize("texto", COSTO_CARRERA)
def test_costo_de_carrera_o_modalidad_responde_f085(bot, texto):
    # Antes: aclaración, o el resumen de la carrera (F007) con oferta_educativa.
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == "costos_pagos"
    assert r["fragmento"]["id"] == "F085"


@pytest.mark.parametrize("texto", COSTO_MAESTRIA)
def test_costo_de_maestria_responde_f151_con_contacto_de_posgrado(bot, texto):
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == "costos_pagos"
    assert r["fragmento"]["id"] == "F151" and "posgrado@upq.edu.mx" in r["respuesta"]


@pytest.mark.parametrize("texto, esperado", [(t, "F126") for t in ANTIGUEDAD] + [(t, "F150") for t in MATRICULA])
def test_antiguedad_va_a_historia_y_alumnos_a_matricula(bot, texto, esperado):
    # Antes, "cuántos años tiene la upq" daba F150 y "cuántos alumnos tiene la upq" caía en fallback.
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == "contacto_horarios"
    assert r["fragmento"]["id"] == esperado


@pytest.mark.parametrize("texto", REINTENTO)
def test_reintento_de_admision_da_el_segundo_proceso(bot, texto):
    # Antes: fallback o aclaración.
    r = bot.responder(texto)
    assert r["nivel"] == "respuesta" and r["intencion"] == "admision"
    assert r["fragmento"]["id"] in {"F005", "F001"}


# ---------------------------------------------------------------- carrera de la conversación (modelo real)
def conversar(bot, textos):
    """Pasa los textos por el bot con la memoria de app.py: intención del tema y última carrera nombrada."""
    contexto = carrera = None
    resultados = []
    for texto in textos:
        r = bot.responder(texto, contexto=contexto, carrera=carrera)
        carreras = recuperador.carreras_pedidas(texto)
        if carreras:
            carrera = next(iter(carreras)) if len(carreras) == 1 else None
        if r["nivel"] == "respuesta":
            contexto = (r["fragmento"] or {}).get("intencion") or r["intencion"]
        resultados.append(r)
    return resultados


def ids(resultados):
    return [r["fragmento"] and r["fragmento"]["id"] for r in resultados]


def test_seguimiento_recuerda_la_carrera_y_cambia_con_otra():
    r = conversar(ChatbotUPQ(), ["de qué trata mecatrónica", "y cuántas materias tiene", "y en tercer cuatrimestre",
                                 "y sus estadías", "y la de administración", "y sus estadías"])
    assert ids(r) == ["F011", "F011", "F036", "F042", "F014", "F069"]
    assert [x["carrera_usada"] for x in r] == [None, "meca", "meca", "meca", None, "lad"]


def test_la_carrera_usada_se_anuncia_antes_de_la_respuesta():
    r = ChatbotUPQ().responder("y sus estadías", carrera="meca")
    assert r["respuesta"].startswith("Sobre Ingeniería Mecatrónica:\n\n")
    sin = ChatbotUPQ().responder("de qué trata mecatrónica", carrera="lad")  # nombra la suya: no se usa la otra
    assert sin["carrera_usada"] is None and not sin["respuesta"].startswith("Sobre")


@pytest.mark.parametrize("texto, esperado", [("cuánto cuesta", "F085"), ("cuánto cuesta la inscripción", "F085")])
def test_costos_ignoran_la_carrera_de_la_conversacion(texto, esperado):
    r = ChatbotUPQ().responder(texto, carrera="meca")
    assert r["fragmento"]["id"] == esperado and r["carrera_usada"] is None
    assert not r["respuesta"].startswith("Sobre")


def test_sin_carrera_en_contexto_todo_igual():
    bot = ChatbotUPQ()
    r = conversar(bot, ["y cuántas materias tiene", "y en tercer cuatrimestre", "y sus estadías"])
    assert all(x["carrera_usada"] is None and not x["respuesta"].startswith("Sobre") for x in r)
    assert r[2]["fragmento"]["id"] == "F103"  # la explicación general de estadías, como antes


def test_respuesta_con_carrera_no_entra_ni_sale_de_la_cache():
    bot = ChatbotUPQ()
    assert bot.responder("y sus estadías")["fragmento"]["id"] == "F103"   # se guarda sin carrera
    con = bot.responder("y sus estadías", carrera="meca")
    assert con["origen"] == "modelo" and con["fragmento"]["id"] == "F042"  # no usa la guardada
    assert bot.cache.get(limpiar_texto("y sus estadías"))["fragmento"]["id"] == "F103"  # ni la reemplaza


def test_carreras_pedidas_es_publica_y_junta_alias_de_la_misma_carrera():
    assert recuperador.carreras_pedidas("TI o tecnologías de la información") == {"itiid"}
    assert recuperador.carreras_pedidas("meca o IA") == {"meca", "idia"}
    assert recuperador.carreras_pedidas("qué becas hay") == set()
    assert recuperador.nombre_carrera("im") == "Ingeniería Mecatrónica"


# ---------------------------------------------------------------- coordinador de estadías por carrera (F148)
CORREOS_COORDINADOR = {
    "itiid": "lilia.jimenez@upq.edu.mx", "idia": "pamela.ibarra@upq.edu.mx", "meca": "arturo.hernandez@upq.mx",
    "ima": "maylu.romero@upq.edu.mx", "ita": "araceli.gonzalez@upq.edu.mx", "lad": "gerardo.gonzalez@upq.edu.mx",
    "lcia": "estancias.negocios@upq.edu.mx",
}


def correos_en(respuesta):
    return {c for c in CORREOS_COORDINADOR.values() if c in respuesta}


@pytest.mark.parametrize("texto, carrera", [
    ("quién es el coordinador de estadías de TI", "itiid"),
    ("coordinador de estancias de software", "itiid"),
    ("quién coordina las estadías de sistemas", "itiid"),
    ("quién es el coordinador de estadías de IDIA", "idia"),
    ("coordinador de estancias de datos", "idia"),
    ("quién coordina las estadías de meca", "meca"),
    ("quién es el coordinador de estadías de manufactura", "ima"),
    ("coordinador de estancias de IMA", "ima"),
    ("quién coordina las estadías de automotriz", "ita"),
    ("coordinador de estancias de ITA", "ita"),
    ("quién es el coordinador de estadías de administración", "lad"),
    ("coordinador de estancias de LAD", "lad"),
    ("quién coordina las estadías de comercio internacional", "lcia"),
    ("coordinador de estancias de negocios", "lcia"),
    ("con quién hablo de mi estadía de comercio", "lcia"),
    ("a quién le escribo sobre la estancia de meca", "meca"),
    ("con quién me comunico para la estadía de TI", "itiid"),
])
def test_coordinador_de_una_carrera_da_solo_su_linea(bot, texto, carrera):
    r = bot.responder(texto)
    assert r["fragmento"]["id"] == "F148"
    assert correos_en(r["respuesta"]) == {CORREOS_COORDINADOR[carrera]}
    assert r["respuesta"].endswith("Dudas generales: vinculacion.academica@upq.edu.mx")


@pytest.mark.parametrize("texto", ["quién coordina las estadías", "dame los datos del coordinador de estadías"])
def test_coordinador_sin_carrera_da_la_lista_completa(bot, texto):
    r = bot.responder(texto)
    assert r["fragmento"]["id"] == "F148" and correos_en(r["respuesta"]) == set(CORREOS_COORDINADOR.values())


def test_coordinador_con_la_carrera_de_la_conversacion():
    r = ChatbotUPQ().responder("quién coordina las estadías", carrera="lad")
    assert r["fragmento"]["id"] == "F148" and r["carrera_usada"] == "lad"
    assert correos_en(r["respuesta"]) == {CORREOS_COORDINADOR["lad"]}
    assert r["respuesta"].startswith("Sobre Licenciatura en Administración:")


def test_con_quien_hablo_sin_carrera_sigue_dando_vinculacion(bot):
    r = bot.responder("con quién hablo de mi estadía")
    assert r["herramienta"] == "contacto" and "vinculacion.academica@upq.edu.mx" in r["respuesta"]


# ---------------------------------------------------------------- conversación corta (determinista, sin router)
GRUPOS_CONVERSACION = {
    "confirmacion": ["ok", "okay", "va", "sale", "sí", "si", "ajá", "entendido", "perfecto", "órale", "listo", "vale",
                     "ya", "bien", "¡Ok!", "  OKAY  ", "Sí."],
    "no_entendi": ["no entendí", "no le entiendo", "no me quedó claro", "explícame", "más fácil", "cómo?", "¿Cómo?"],
    "mas": ["cuéntame más", "más info", "y qué más", "algo más", "Cuéntame más!"],
    "negacion": ["no", "nada", "no gracias", "No, gracias."],
}
TEXTOS_CONVERSACION = [(t, tipo) for tipo, textos in GRUPOS_CONVERSACION.items() for t in textos]


@pytest.fixture
def sin_router(bot, monkeypatch):
    """Si la conversación corta llegara al router, la prueba falla: se contesta antes del clasificador."""
    bot._agrupar_sugeridas()  # el agrupado de las sugeridas sí usa el router, una vez; no es clasificar el mensaje
    def no_debe_llamarse(_):
        raise AssertionError("la conversación corta no debe pasar por el router")
    monkeypatch.setattr(router, "predecir", no_debe_llamarse)


@pytest.mark.parametrize("texto, tipo", TEXTOS_CONVERSACION)
def test_conversacion_corta_responde_sin_router(bot, sin_router, texto, tipo):
    r = bot.responder(texto, contexto="becas")
    assert (r["origen"], r["nivel"], r["conversacion"]) == ("conversacion", "respuesta", tipo)
    assert r["fuente"] == "" and not r["es_fallback"] and r["fragmento"] is None and r["herramienta"] is None
    assert r["respuesta"] == bot.config["conversacion"][tipo].get("respuesta") or tipo == "mas"


def test_confirmacion_ofrece_la_sugerencia_relacionada_o_nada(bot):
    r = bot.responder("ok", contexto="becas")
    assert r["respuesta"] == "¡Va! ¿Qué más quieres saber de la UPQ?"
    assert r["botones"] == [{"etiqueta": "¿Qué tipos de becas hay?", "pregunta": "¿Qué tipos de becas hay?"}]
    # Si ya la hizo, ofrece otra; sin tema anterior (o con uno social), sin botón.
    r = bot.responder("ok", contexto="becas", textos_usuario=["qué tipos de becas hay"])
    assert r["botones"] and r["botones"][0]["pregunta"] != "¿Qué tipos de becas hay?"
    assert bot.responder("ok")["botones"] == [] and bot.responder("ok", contexto="saludo")["botones"] == []


def test_no_entendi_ofrece_volver_al_tema(bot):
    r = bot.responder("no entendí", contexto="becas")
    assert r["respuesta"] == ("Perdón, te lo digo de otra forma: ¿qué parte no quedó clara? "
                              "También puedes elegir un tema.")
    assert r["botones"] == [{"etiqueta": "Volver a becas", "intencion": "becas"}]
    assert bot.responder("no entendí")["botones"] == []


def test_mas_con_tema_da_preguntas_de_esa_intencion(bot):
    r = bot.responder("cuéntame más", contexto="oferta_educativa")
    preguntas = [b["pregunta"] for b in r["botones"]]
    assert 1 <= len(preguntas) <= 3 and "{" not in r["respuesta"]
    assert all(router.predecir(limpiar_texto(p))["intencion"] == "oferta_educativa" for p in preguntas)
    # Las que el usuario ya hizo no se repiten; si no queda ninguna, caen las 5 sugeridas.
    hechas = bot.responder("cuéntame más", contexto="oferta_educativa", textos_usuario=preguntas)
    assert not set(preguntas) & {b["pregunta"] for b in hechas["botones"]}
    assert len(bot.responder("cuéntame más", contexto="admision", textos_usuario=[
        bot.config["preguntas_sugeridas"][0]])["botones"]) == 5


def test_mas_sin_tema_da_cinco_sugeridas(bot):
    for contexto in (None, "saludo"):
        r = bot.responder("más info", contexto=contexto)
        preguntas = [b["pregunta"] for b in r["botones"]]
        assert len(preguntas) == len(set(preguntas)) == 5 and set(preguntas) <= set(bot.config["preguntas_sugeridas"])


def test_negacion_no_trae_botones(bot):
    r = bot.responder("no gracias", contexto="becas")
    assert r["respuesta"] == "Está bien. Si te surge otra duda, aquí estoy." and r["botones"] == []


@pytest.mark.parametrize("texto", [
    "no me quedó claro cómo pagar", "ok y cuánto cuesta", "no sé", "ya pagué", "si no me inscribo qué pasa",
    "más información de becas", "va a haber becas", "no gracias, y las becas", "vale la pena la UPQ", "explícame las becas",
])
def test_la_conversacion_solo_cuenta_si_el_mensaje_completo_es_la_frase(bot, texto):
    assert bot.responder(texto)["origen"] != "conversacion"


def test_conversacion_va_despues_de_los_guardrails_y_no_se_guarda_en_cache(bot):
    assert bot.responder("ok pendejo")["origen"] == "guardrail"
    bot.responder("ok")
    assert bot.cache.get("ok") is None and bot.responder("ok")["origen"] == "conversacion"


def test_frases_de_conversacion_sin_repetirse_entre_grupos(bot):
    grupos = [{limpiar_texto(f) for f in datos["frases"]} for datos in bot.config["conversacion"].values()]
    assert sum(len(g) for g in grupos) == len(set().union(*grupos))


def test_ninguna_frase_del_corpus_ni_de_los_sets_cae_en_conversacion(bot):
    textos = list(pd.read_csv("data/corpus_upq.csv").texto)
    for archivo in ("prueba_adversarial", "prueba_estres", "prueba_usuarios", "prueba_informes", "fuera_de_alcance"):
        textos += list(pd.read_csv(f"data/{archivo}.csv").texto)
    assert [t for t in textos if limpiar_texto(t) in bot._frases_conversacion] == []
