"""Pruebas del recuperador: siglas y nombres de carrera, cuatrimestres, estadías y fragmentos que no deben
quitarse entre sí."""
import pytest

from src.recuperador import buscar


# ---------------------------------------------------------------- siglas y apodos de carreras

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


# ---------------------------------------------------------------- cuatrimestres con ordinales y "cuatri"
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


# ---------------------------------------------------------------- qué es el SII (F130)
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


# ---------------------------------------------------------------- siglas de calificación (F101)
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


# ---------------------------------------------------------------- convenios de movilidad (F113)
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


# ---------------------------------------------------------------- qué es la UPQ (F131)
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


# ---------------------------------------------------------------- nombres de carrera y estadías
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


# ---------------------------------------------------------------- materias sin cuatrimestre y credencial

@pytest.mark.parametrize("pregunta, esperado", [
    ("materias de meca", "F011"),                    # sigla
    ("qué materias lleva IDIA", "F010"),             # sigla
    ("cuántas materias lleva ITIID", "F009"),        # sigla
    ("qué asignaturas tiene manufactura", "F013"),   # nombre
    ("materias de mecatrónica", "F011"),             # nombre
])
def test_materias_sin_cuatrimestre_dan_el_resumen_de_la_carrera(pregunta, esperado):
    assert buscar(pregunta, "oferta_educativa")[0].id == esperado


def test_materias_con_cuatrimestre_dan_ese_cuatrimestre():
    assert buscar("materias de 3er cuatri de meca", "oferta_educativa")[0].id == "F036"


def test_estadias_de_una_carrera_dan_sus_estadias():
    assert buscar("estadías de meca", "oferta_educativa")[0].id == "F042"


def test_precio_de_la_credencial_da_f132():
    assert buscar("cuánto cuesta la credencial", "costos_pagos")[0].id == "F132"


# ---------------------------------------------------------------- preguntas generales sin carrera nombrada
@pytest.mark.parametrize("pregunta", ["qué licenciaturas tiene la upq", "qué ingenierías tiene la upq"])
def test_lista_general_de_carreras_da_f007(pregunta):
    # Antes "licenciaturas" daba F069 (estadías de Administración): su título repite "Licenciatura".
    assert buscar(pregunta, "oferta_educativa")[0].id == "F007"


@pytest.mark.parametrize("pregunta", ["qué maestrías tiene la upq", "tienen doctorado", "qué posgrados ofrece"])
def test_posgrados_dan_f142(pregunta):
    # F142 lista las 3 maestrías y aclara que no hay doctorado (antes "tienen doctorado" daba la respuesta corta).
    assert buscar(pregunta, "oferta_educativa")[0].id == "F142"


@pytest.mark.parametrize("pregunta", ["qué es el TSU", "qué significa TSU", "el tsu qué es"])
def test_que_es_el_tsu_da_la_explicacion_general(pregunta):
    # Antes daba el resumen de Mecatrónica (F011) o de IDIA (F010); ahora F143 explica el TSU y qué sigue.
    assert buscar(pregunta, "oferta_educativa")[0].id == "F143"


@pytest.mark.parametrize("pregunta", ["cuál es el promedio para entrar", "cuántos lugares hay por carrera"])
def test_promedio_y_cupo_dan_f141(pregunta):
    assert buscar(pregunta, "admision")[0].id == "F141"


@pytest.mark.parametrize("pregunta", ["quién es la rectora", "cómo se llama el rector"])
def test_nombre_de_la_rectora_da_f144(pregunta):
    assert buscar(pregunta, "contacto_horarios")[0].id == "F144"


def test_fragmentos_generales_de_carreras_no_tienen_alias():
    # Un alias entre paréntesis en el título (p. ej. "(comercio)") vuelve "de carrera" a un fragmento general
    # y lo esconde de las preguntas generales.
    from src import recuperador
    generales = {"F007", "F008", "F082", "F083", "F084"}
    for i, alias in enumerate(recuperador._alias_de_fragmento):
        if recuperador._df.at[i, "id"] in generales:
            assert not alias, recuperador._df.at[i, "titulo"]


# ---------------------------------------------------------------- títulos con las palabras que usa la gente
@pytest.mark.parametrize("pregunta, intencion, esperado", [
    ("correo de la universidad", "contacto_horarios", "F121"),   # antes F131
    ("correo de admisiones", "contacto_horarios", "F121"),
    ("correo electrónico de la upq", "contacto_horarios", "F121"),
    ("cuánto tengo que pagar por cuatrimestre", "costos_pagos", "F085"),  # antes F086
    ("qué es la UMA", "costos_pagos", "F085"),
    ("¿Cuál es el proceso de admisión?", "admision", "F001"),    # antes F005
    ("ya me admitieron, qué sigue", "admision", "F004"),
    ("hay curso propedéutico para aspirantes", "admision", "F002"),
    ("hay clases sabatinas", "oferta_educativa", "F083"),
    ("cuánto descuenta la beca", "becas", "F090"),
    ("si repruebo una materia qué pasa", "reinscripcion", "F099"),
    ("hay examen extraordinario", "reinscripcion", "F099"),
    ("cuántas NC puedo tener", "reinscripcion", "F097"),
    ("qué eran la estancia 1 y la estancia 2", "estadias", "F104"),
    ("es obligatorio el inglés", "ingles_idiomas", "F110"),
    ("cómo entro al sistema integral", "servicios_escolares", "F130"),
    ("cuándo fundaron la upq", "contacto_horarios", "F126"),
    ("la upq es pública", "contacto_horarios", "F131"),
])
def test_titulos_enriquecidos(pregunta, intencion, esperado):
    assert buscar(pregunta, intencion)[0].id == esperado


# ---------------------------------------------------------------- fragmentos que se elegían mal
@pytest.mark.parametrize("pregunta, intencion, esperados", [
    # F144 (rectora) decía "Gobierno del Estado" en el texto y le ganaba a F131.
    ("la upq es del gobierno", "contacto_horarios", {"F131"}),
    ("la upq es pública o del gobierno", "contacto_horarios", {"F131"}),
    ("el pago del examen cubre la inscripción", "costos_pagos", {"F085"}),  # antes F089 (pagos diferidos)
    ("una vez adentro hay que pagar algo más", "costos_pagos", {"F085"}),
    ("cada cuánto se paga", "costos_pagos", {"F085"}),
    ("hay comedor", "biblioteca_actividades", {"F125"}),
    ("hay cafetería", "biblioteca_actividades", {"F125"}),
    ("qué es el examen de habilidades del pensamiento", "admision", {"F141", "F001"}),
])
def test_fragmentos_que_se_elegian_mal(pregunta, intencion, esperados):
    assert buscar(pregunta, intencion)[0].id in esperados


# ---------------------------------------------------------------- coordinadores de estancias y estadías (F148)
@pytest.mark.parametrize("pregunta, intencion", [
    ("quién es el coordinador de estadías de mecatrónica", "estadias"),
    ("correo de la coordinadora de estancias de IDIA", "estadias"),
    ("responsable de estadías de manufactura", "oferta_educativa"),  # aunque el router diga carreras
    ("quién coordina las estancias de negocios internacionales", "estadias"),
])
def test_coordinador_de_estadias_con_carrera_da_f148(pregunta, intencion):
    # Antes, "estadías + carrera" siempre iba a las estadías del plan de esa carrera (F042, F033…).
    assert buscar(pregunta, intencion)[0].id == "F148"


def test_coordinadores_es_un_fragmento_general():
    # Los alias entre paréntesis lo esconderían de "quién es el coordinador de estadías" (sin carrera).
    from src import recuperador
    i = recuperador._df.index[recuperador._df["id"] == "F148"][0]
    assert not recuperador._alias_de_fragmento[i]
    assert buscar("quién es el coordinador de estadías", "estadias")[0].id == "F148"


def test_f148_trae_los_siete_programas():
    texto = buscar("coordinadores de estadías por carrera", "estadias")[0].texto
    for correo in ["estancias.negocios@upq.edu.mx", "gerardo.gonzalez@upq.edu.mx", "pamela.ibarra@upq.edu.mx",
                   "lilia.jimenez@upq.edu.mx", "arturo.hernandez@upq.mx", "maylu.romero@upq.edu.mx",
                   "araceli.gonzalez@upq.edu.mx"]:
        assert correo in texto


def test_f144_deja_la_procedencia_en_la_fuente():
    f144 = buscar("quién es la rectora", "contacto_horarios")[0]
    assert f144.id == "F144"
    assert "Diana Yadira Pérez Mejía" in f144.texto
    assert "Gobierno" not in f144.texto and "comunicado" not in f144.texto
    assert "cuentapublica2025.queretaro.gob.mx" in f144.fuente and "Cuenta Pública 2025" in f144.fuente


# ---------------------------------------------------------------- costos por carrera, modalidad y posgrado (F085, F151)
@pytest.mark.parametrize("pregunta", [
    "cuánto cuesta meca", "precio de ingeniería en software", "colegiatura de IDIA", "cuánto cuesta la mixta",
    "costo de la modalidad sabatina", "cuánto se paga en comercio internacional por cuatrimestre",
])
def test_costo_de_una_carrera_o_modalidad_da_los_costos_principales(pregunta):
    # Con costos_pagos no aplica el filtro de carrera: no va al resumen de la carrera ni a los precios de títulos.
    assert buscar(pregunta, "costos_pagos")[0].id == "F085"


@pytest.mark.parametrize("pregunta, esperado", [
    ("qué precio tiene el título de meca", "F133"),      # trámite con precio propio, aunque nombre la carrera
    ("cuánto cuesta la credencial de TI", "F132"),
    ("cuánto cuesta el kárdex de meca", "F134"),
    ("cuánto cuesta el título de posgrado", "F133"),
    ("cuánto cuesta la inscripción", "F085"),            # sin posgrado, la inscripción a maestría no compite
    ("cuánto cuesta la maestría", "F151"),
    ("precio del posgrado de MADO", "F151"),
])
def test_costos_de_tramites_y_posgrado(pregunta, esperado):
    assert buscar(pregunta, "costos_pagos")[0].id == esperado


def test_costos_de_posgrado_no_inventan_montos():
    # F151 solo repite los montos en UMA de la convocatoria de posgrado que ya transcribe F006.
    import re
    from src import recuperador
    textos = recuperador._df.set_index("id")["texto"]
    montos = set(re.findall(r"(\d+\.\d+) UMA", textos["F151"]))
    assert montos and montos <= set(re.findall(r"(\d+\.\d+)", textos["F006"]))
    assert "posgrado@upq.edu.mx" in textos["F151"]


def test_f085_dice_que_el_costo_no_cambia_por_carrera():
    from src import recuperador
    f085 = recuperador._df.set_index("id").loc["F085"]
    assert "no distingue por carrera ni por modalidad" in f085["texto"]
    assert "Convocatoria UPQ, 20 ene 2026" in f085["fuente"]


# ---------------------------------------------------------------- historia (F126) contra matrícula (F150)
@pytest.mark.parametrize("pregunta, esperado", [
    ("cuántos años tiene la upq", "F126"),     # antes F150 por "cuántos … tiene la UPQ"
    ("qué antigüedad tiene la upq", "F126"),
    ("desde cuándo existe la politécnica", "F126"),
    ("cuántos alumnos tiene la upq", "F150"),
    ("cuántos estudiantes hay", "F150"),
    ("cuántos egresan cada año", "F150"),
])
def test_antiguedad_contra_matricula(pregunta, esperado):
    assert buscar(pregunta, "contacto_horarios")[0].id == esperado


def test_f150_dice_que_los_egresados_son_de_un_ano():
    # Para no chocar con "unos 7,000 egresados" de la historia (F126).
    from src import recuperador
    texto = recuperador._df.set_index("id").at["F150", "texto"]
    assert "en 2022" in texto and "egresaron 742" in texto
