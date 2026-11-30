"""Pruebas de las herramientas deterministas."""
from datetime import date

import pytest

from src import herramientas as h

HOY = date(2026, 11, 25)


# ---------------------------------------------------------------- calendario
def test_calendario_da_las_proximas_vacaciones():
    texto = h.calendario(tema="vacaciones", hoy=HOY)
    assert "21 de diciembre de 2026" in texto and "5 de enero de 2027" in texto


def test_calendario_no_muestra_fechas_pasadas():
    texto = h.calendario(hoy=HOY)
    assert "septiembre" not in texto  # todo septiembre 2026 ya pasó
    assert "4 de diciembre de 2026" in texto


def test_calendario_marca_eventos_en_curso():
    assert "(en curso)" in h.calendario(tema="vacaciones", hoy=date(2026, 12, 28))


def test_calendario_sin_fechas_futuras():
    assert "No encontré fechas" in h.calendario(tema="inicio", hoy=date(2028, 1, 1))


def test_calendario_csv_bien_formado():
    cal = h._calendario
    assert (cal["inicio"] <= cal["fin"]).all()
    temas_validos = {t for t, _ in h.TEMAS_CALENDARIO}
    assert set(cal["tema"]) <= temas_validos


# ---------------------------------------------------------------- contacto y enlace
def test_contacto_da_extension_y_correo():
    texto = h.contacto("Titulación")
    assert "ext. 356" in texto and "tramite.titulacion@upq.edu.mx" in texto


def test_contacto_de_area_desconocida_da_conmutador():
    assert "442 101 9000" in h.contacto("Área inventada")


def test_enlace_es_oficial():
    assert "upq.mx" in h.enlace("becas")


def test_todas_las_intenciones_tienen_enlace():
    from src.chatbot import ChatbotUPQ
    sin_enlace = set(ChatbotUPQ().config["etiquetas"]) - set(h.ENLACES) - {"saludo", "despedida", "agradecimiento"}
    assert not sin_enlace


# ---------------------------------------------------------------- elegir
@pytest.mark.parametrize("texto, intencion, esperado", [
    ("cuando son las proximas vacaciones", "calendario_escolar", ("calendario", {"tema": "vacaciones"})),
    ("que fechas siguen", "calendario_escolar", ("calendario", {"tema": None})),
    ("cuando es la alta y baja de materias", "calendario_escolar", ("calendario", {"tema": "alta_baja"})),
    ("telefono de titulacion", "titulacion", ("contacto", {"area": "Titulación"})),
    ("correo de servicios estudiantiles", "contacto_horarios", ("contacto", {"area": "Servicios Estudiantiles"})),
    ("link de la pagina de becas", "becas", ("enlace", {"intencion": "becas"})),
    ("telefono del area de idiomas", "contacto_horarios", ("contacto", {"area": "Lengua Extranjera"})),
])
def test_elegir_herramienta(texto, intencion, esperado):
    assert h.elegir(intencion, texto) == esperado


@pytest.mark.parametrize("texto, intencion", [
    ("cual es el calendario", "calendario_escolar"),          # general: lo contesta el fragmento
    ("como saco mi kardex", "servicios_escolares"),
    ("recuperar contraseña del correo institucional", "servicios_escolares"),
    ("hay becas por promedio", "becas"),
])
def test_elegir_sin_herramienta(texto, intencion):
    assert h.elegir(intencion, texto) is None


def test_ejecutar_herramienta_desconocida():
    with pytest.raises(ValueError):
        h.ejecutar("no_existe")


# ---------------------------------------------------------------- recuperador: siglas y apodos de carreras
from src.recuperador import buscar  # noqa: E402

# carrera -> (alias, id del resumen, id del 1.er cuatrimestre; los 8 siguientes siguen en orden y el último es estadías)
_CARRERAS = {
    "ITIID": (["ITIID", "ITIIDS", "ITI", "TI"], "F009", 16),
    "IDIA": (["IDIA", "IA"], "F010", 25),
    "Mecatrónica": (["meca", "IM"], "F011", 34),
    "Automotriz": (["ITA", "automotriz"], "F012", 43),
    "Manufactura": (["IMA"], "F013", 52),
    "Administración": (["LAD"], "F014", 61),
    "Comercio": (["LCIA", "LCI", "comercio"], "F015", 70),
}
_MAESTRIAS = {"F079": ["MIA"], "F080": ["MISTA", "MISTA 4.0"], "F081": ["MADO"]}
_CUATRIS = ["primer", "segundo", "tercer", "cuarto", "quinto", "séptimo", "octavo", "noveno"]


def _consultas_por_carrera():
    for _, (alias, resumen, primero) in _CARRERAS.items():
        familia = {resumen} | {f"F{n:03d}" for n in range(primero, primero + 9)}
        for a in alias:
            for plantilla in ("de qué trata {}", "qué es {}", "háblame de {}", "plan de estudios de {}", "mapa curricular de {}"):
                yield plantilla.format(a), familia
            for cuatri in _CUATRIS:
                yield f"materias de {a} en {cuatri} cuatrimestre", familia
            yield f"estadías de {a}", familia
    for fid, alias in _MAESTRIAS.items():
        for a in alias:
            for plantilla in ("de qué trata {}", "qué es {}", "plan de estudios de {}"):
                yield plantilla.format(a), {fid}


def test_siglas_de_carrera_dan_la_carrera_correcta():
    consultas = list(_consultas_por_carrera())
    fallos = []
    for texto, familia in consultas:
        r = buscar(texto, "oferta_educativa")
        if not r or r[0].id not in familia:
            fallos.append((texto, r[0].id if r else None))
    assert 1 - len(fallos) / len(consultas) >= 0.96, fallos


@pytest.mark.parametrize("texto, esperado", [
    ("de qué trata comercio internacional", "F015"),
    ("de qué trata IMA", "F013"),
    ("de qué trata ITIID", "F009"),
    ("qué es la LAD", "F014"),
    ("de qué trata MISTA", "F080"),
    ("materias de IMA en primer cuatrimestre", "F052"),
    ("estadías de LCIA", "F078"),
])
def test_siglas_dan_el_fragmento_exacto(texto, esperado):
    assert buscar(texto, "oferta_educativa")[0].id == esperado


# ---------------------------------------------------------------- recuperador: cuatrimestres con ordinales y "cuatri"
def _id_cuatri(primero: int, n: int) -> str:
    """Id del fragmento del cuatrimestre n: 1-5 van seguidos, 7-9 siguen, y el 6.º y 10.º son estadías (el último)."""
    if n in (6, 10):
        return f"F{primero + 8:03d}"
    return f"F{primero + (n - 1 if n <= 5 else n - 2):03d}"


@pytest.mark.parametrize("texto, primero, n", [
    ("qué veo en tercero de TI", 16, 3),
    ("tercer cuatri de meca", 34, 3),
    ("3er cuatri de ITA", 43, 3),
    ("qué se ve en 5to de LAD", 61, 5),
    ("materias de IA en 7mo", 25, 7),
    ("8vo de meca", 34, 8),
    ("2do de ITIID", 16, 2),
    ("1er cuatri de IMA", 52, 1),
    ("cuatri 9 de LCIA", 70, 9),
    ("primero de comercio", 70, 1),
    ("qué se estudia en segundo de IDIA", 25, 2),
    ("qué llevo en décimo de IMA", 52, 10),
    ("sexto cuatrimestre de ITI", 16, 6),
    ("4to cuatri de automotriz", 43, 4),
    ("noveno de LCI", 70, 9),
])
def test_ordinales_y_cuatri_dan_las_materias_exactas(texto, primero, n):
    assert buscar(texto, "oferta_educativa")[0].id == _id_cuatri(primero, n)


@pytest.mark.parametrize("texto, esperado", [
    ("de qué trata IMA", "F013"),
    ("qué es la LAD", "F014"),
    ("háblame de meca", "F011"),
    ("plan de estudios de ITIID", "F009"),
    ("de qué trata comercio internacional", "F015"),
    ("de qué trata MISTA 4.0", "F080"),
])
def test_preguntas_generales_siguen_yendo_al_resumen(texto, esperado):
    assert buscar(texto, "oferta_educativa")[0].id == esperado


# ---------------------------------------------------------------- recuperador: qué es el SII (F130)
@pytest.mark.parametrize("texto", [
    "qué es el SII",
    "qué es el Sistema Integral",
    "qué se hace en el SII",
    "para qué sirve el sistema integral de información",
])
def test_que_es_el_sii_devuelve_f130(texto):
    assert buscar(texto, "servicios_escolares")[0].id == "F130"


@pytest.mark.parametrize("texto, esperado", [
    ("olvidé mi contraseña del SII", "F116"),
    ("cómo recupero la contraseña del sii", "F116"),
    ("contraseña del correo institucional", "F116"),
    ("cómo saco una constancia de estudios", "F114"),
    ("dónde descargo mi kárdex", "F114"),
    ("cuánto cuesta la constancia", "F114"),
    ("reposición de credencial", "F115"),
])
def test_f130_no_quita_contrasenas_ni_constancias(texto, esperado):
    assert buscar(texto, "servicios_escolares")[0].id == esperado


# ---------------------------------------------------------------- recuperador: siglas de calificación (F101)
@pytest.mark.parametrize("texto", [
    "qué es NC",
    "qué significa NC",
    "qué quiere decir NC en mi calificación",
    "qué es BU",
    "qué es no competente",
    "siglas de calificación",
    "cuál es la calificación mínima para acreditar",
])
def test_siglas_de_calificacion_devuelven_f101(texto):
    assert buscar(texto, "reinscripcion")[0].id == "F101"


@pytest.mark.parametrize("texto", [
    "cómo me reinscribo",
    "requisitos de reinscripción",
    "no tener 3 NC reinscripción",
    "qué necesito para reinscribirme",
])
def test_requisitos_de_reinscripcion_siguen_en_f097(texto):
    assert buscar(texto, "reinscripcion")[0].id == "F097"


# ---------------------------------------------------------------- recuperador: convenios de movilidad (F113)
@pytest.mark.parametrize("texto", [
    "a qué países puedo ir de intercambio",
    "a qué países se puede ir de movilidad",
    "a qué universidades puedo ir de movilidad",
    "a qué universidades se puede ir de intercambio",
    "qué países hay para movilidad",
    "qué universidades hay para movilidad",
    "con qué universidades tiene convenio la UPQ",
])
def test_paises_y_universidades_de_movilidad_devuelven_f113(texto):
    assert buscar(texto, "movilidad_intercambio")[0].id == "F113"


@pytest.mark.parametrize("texto", [
    "qué tipos de movilidad hay",
    "tipos de movilidad",
    "qué es la movilidad estudiantil",
    "qué es movilidad nacional emisora",
    "movilidad internacional receptora",
    "hay becas para movilidad",
    "beca de movilidad internacional",
    "cómo solicito movilidad",
])
def test_tipos_y_becas_de_movilidad_siguen_en_f112(texto):
    assert buscar(texto, "movilidad_intercambio")[0].id == "F112"


# ---------------------------------------------------------------- recuperador: qué es la UPQ (F131)
@pytest.mark.parametrize("texto", [
    "cuéntame de la UPQ",
    "qué es la UPQ",
    "háblame de la universidad",
    "qué es la Universidad Politécnica de Querétaro",
])
def test_que_es_la_upq_devuelve_f131(texto):
    assert buscar(texto, "contacto_horarios")[0].id == "F131"


@pytest.mark.parametrize("texto, esperado", [
    ("historia de la UPQ", "F126"),
    ("cuándo se creó la UPQ", "F126"),
    ("misión y visión", "F127"),
    ("cuál es la misión de la UPQ", "F127"),
    ("visión de la UPQ", "F127"),
    ("mascotas de la UPQ", "F128"),
    ("quiénes son Polo y Poli", "F128"),
    ("directorio de áreas", "F120"),
    ("extensión de rectoría", "F120"),
    ("teléfono de biblioteca", "F120"),
    ("correos útiles", "F121"),
    ("redes sociales de la UPQ", "F122"),
])
def test_f131_no_quita_historia_mision_mascotas_ni_directorio(texto, esperado):
    assert buscar(texto, "contacto_horarios")[0].id == esperado


@pytest.mark.parametrize("texto", [
    "cuanto cuesta el kardex",
    "precio de la constancia de estudios",
    "cuanto vale el historial academico",
])
def test_costo_de_documentos_de_estudio_devuelve_f134(texto):
    assert buscar(texto, "costos_pagos")[0].id == "F134"


@pytest.mark.parametrize("texto", [
    "cuanto cuesta la inscripcion",
    "cuanto cuesta estudiar ahi",
    "cuanto cuesta el examen de admision",
])
def test_costos_generales_devuelven_f085(texto):
    assert buscar(texto, "costos_pagos")[0].id == "F085"


@pytest.mark.parametrize("texto, esperado", [
    ("que paradas tiene la ruta de pedro escobedo", "F136"),
    ("el transporte pasa por candiles", "F137"),
    ("paradas de pie de la cuesta", "F139"),
])
def test_rutas_se_encuentran_por_zona(texto, esperado):
    assert buscar(texto, "ubicacion_transporte")[0].id == esperado


@pytest.mark.parametrize("texto", [
    "hay transporte escolar",
    "cuales son las rutas",
    "cuanto cuesta el transporte",
])
def test_preguntas_generales_de_transporte_devuelven_f119(texto):
    assert buscar(texto, "ubicacion_transporte")[0].id == "F119"


@pytest.mark.parametrize("texto, esperado", [
    ("ruta 1", "F135"),
    ("paradas de la ruta 4", "F138"),
    ("a que hora pasa la ruta numero 6", "F140"),
])
def test_rutas_se_encuentran_por_numero(texto, esperado):
    assert buscar(texto, "ubicacion_transporte")[0].id == esperado


# ---------------------------------------------------------------- recuperador: nombres de carrera y estadías
@pytest.mark.parametrize("texto, intencion, esperado", [
    # El nombre de la carrera cuenta igual que su sigla
    ("plan de manufactura", "oferta_educativa", "F013"),
    ("plan de licenciatura en administración", "oferta_educativa", "F014"),
    ("qué es mecatrónica", "oferta_educativa", "F011"),
    ("materias de manufactura de 3 cuatrimestre", "oferta_educativa", "F054"),
    # Estadías sin carrera: la explicación general, aunque el router diga oferta_educativa
    ("qué son las estadías", "oferta_educativa", "F103"),
    ("cuándo son las estadías", "oferta_educativa", "F103"),
    # Estadías con carrera: las de esa carrera, aunque el router diga estadias
    ("estadías de IDIA", "estadias", "F033"),
    ("estadías de mecatrónica", "estadias", "F042"),
    ("estadías de administración", "oferta_educativa", "F069"),
])
def test_nombres_de_carrera_y_estadias(texto, intencion, esperado):
    assert buscar(texto, intencion)[0].id == esperado
