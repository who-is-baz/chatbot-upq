"""Recuperador de fragmentos oficiales dentro de la intención predicha.

Busca en data/fragmentos/fragmentos_upq.csv con TF-IDF + similitud coseno, pero solo
entre los fragmentos de la intención que dio el router. Si ninguno se parece lo
suficiente, regresa una lista vacía y el orquestador usa la respuesta corta.
"""
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.preprocesamiento import limpiar_texto

RAIZ = Path(__file__).resolve().parent.parent
FRAGMENTOS = RAIZ / "data" / "fragmentos" / "fragmentos_upq.csv"

# Similitud mínima para considerar que un fragmento responde la pregunta.
UMBRAL_SIMILITUD = 0.10


# Siglas y apodos de carreras. Cada alias debe aparecer entre paréntesis en el título de los
# fragmentos de su carrera (resumen, materias y estadías); así se sabe a cuáles apunta.
# No incluye "la" (artículo) ni "sistemas" (choca con MISTA y Sistemas Productivos).
ALIAS_CARRERAS = {
    "itiid", "itiids", "iti", "ti", "idia", "ia", "meca", "im", "ita", "automotriz", "ima",
    "lad", "lcia", "lci", "comercio", "mia", "mista", "mado",
}

# Nombres completos o parciales de cada carrera (ya sin acentos) -> el alias que su título trae entre paréntesis.
# Así "plan de manufactura" o "estadías de mecatrónica" se tratan igual que "plan de IMA" o "estadías de meca".
NOMBRES_CARRERAS = {
    "tecnologias de la informacion": "itiid", "inteligencia artificial": "idia", "mecatronica": "meca",
    "manufactura": "ima", "administracion": "lad", "comercio internacional": "lcia", "aduanas": "lcia",
    "alta direccion": "mado", "ingenieria administrativa": "mia", "sistemas productivos": "mista",
}
_NOMBRE_CARRERA = re.compile(r"\b(" + "|".join(NOMBRES_CARRERAS) + r")\b")

# La pregunta (o el título) habla de materias, cuatrimestres o estadías, no del resumen de la carrera.
PIDE_DETALLE = re.compile(r"materia|asignatura|cuatri|estadia")
PIDE_ESTADIA = re.compile(r"\b(?:estadias?|estancias?)\b")
# "coordinador de estadías de meca", "con quién hablo de mi estadía de comercio": pide a la persona (F148, lista
# por carrera), no las estadías del plan. Solo se revisa cuando la pregunta ya habla de estancias o estadías.
_PERSONA = r"con quien (?:veo|hablo|me comunico|reviso|pregunto)|a quien le (?:pregunto|escribo)"
PIDE_COORDINADOR = re.compile(rf"\b(?:coordina\w*|responsable|{_PERSONA})\b")
# Estas frases no se parecen al título de F148 ("coordinador"): con carrera, van directo a ese fragmento.
PIDE_PERSONA = re.compile(rf"\b(?:{_PERSONA})\b")
TITULO_COORDINADORES = "Coordinadores de Estancias y Estadías"  # inicio del título de F148
INTENCION_CARRERAS, INTENCION_ESTADIAS, INTENCION_COSTOS = "oferta_educativa", "estadias", "costos_pagos"

# Costos: "cuánto cuesta la maestría" o "precio del posgrado de MIA" (ya sin acentos).
PIDE_POSGRADO = re.compile(r"\b(?:maestrias?|posgrados?|mia|mista|mado)\b")
TITULO_COSTO_POSGRADO = "Costos del posgrado"  # inicio del título del fragmento de costos de maestría (F151)
# Costos: "cuánto cuesta meca", "precio de la ingeniería", "cuánto cuesta la mixta". La convocatoria 2026 no
# distingue el costo por carrera ni por modalidad, así que van a los costos principales (F085).
PIDE_CARRERA_O_MODALIDAD = re.compile(r"\b(?:carreras?|ingenierias?|mixta|sabatin[oa]s?|sabados?|escolarizada)\b")
TITULO_COSTOS_PRINCIPALES = "Costos principales"  # inicio del título de F085
# ...salvo que pida un trámite con precio propio: "título de ingeniería" (F133), "kárdex de meca" (F134).
PIDE_TRAMITE = re.compile(r"\b(?:titul\w*|kardex|constancias?|credencial\w*|certificados?|ceremonia)\b")

# Lugares (ya sin acentos) por donde pasa alguna ruta de transporte. "bernardo quintana" y "rosario" solos
# no cuentan porque también describen dónde está la UPQ.
LUGARES_DE_RUTA = re.compile(
    r"\b(?:de la luz|cerrito|satelite|febrero|escobedo|lira|fandila|galera|constituyentes|tejeda|olvera|candiles|"
    r"prol\w* bernardo quintana|plaza del sol|sendero|pie de la cuesta|pedregal|uteq|penuelas|arcos|"
    r"(?:boulevard|blvd) de las americas|libramiento|gomez morin)\b"
)

# "ruta 3", "ruta número 3", "ruta3": el número es muy corto para que el TF-IDF lo distinga.
_RUTA_PEDIDA = re.compile(r"\brutas? ?(?:numero |num |no )?([1-6])\b")

# Ordinales en palabras (ya sin acentos) y en cifras: "tercero", "3er", "3ro", "cuatri 3".
_ORDINALES = {
    "primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4, "quinto": 5,
    "sexto": 6, "septimo": 7, "octavo": 8, "noveno": 9, "decimo": 10,
}
_ORDINAL_CIFRA = re.compile(r"\b(\d{1,2}) ?(?:er|ro|do|to|mo|vo|no|avo)\b|\bcuatri\w* (\d{1,2})\b|\b(\d{1,2}) cuatri")
# En los títulos: "materias de 3.er cuatrimestre"; las estadías cubren el 6.º y el 10.º.
_CUATRI_TITULO = re.compile(r"(\d{1,2})\.\S* cuatrimestre")


def _cuatrimestre_pedido(texto: str) -> int | None:
    """Número de cuatrimestre (1 a 10) que menciona la pregunta, o None."""
    limpio = limpiar_texto(texto)
    for palabra in limpio.split():
        if palabra in _ORDINALES:
            return _ORDINALES[palabra]
    m = _ORDINAL_CIFRA.search(limpio)
    if m:
        n = int(next(g for g in m.groups() if g))
        return n if 1 <= n <= 10 else None
    return None


def _es_del_cuatrimestre(titulo: str, n: int) -> bool:
    if n in (6, 10):
        return "estadias" in limpiar_texto(titulo)
    m = _CUATRI_TITULO.search(titulo)
    return bool(m) and int(m.group(1)) == n


@dataclass
class Fragmento:
    """Un fragmento oficial encontrado, con la similitud que tuvo con la pregunta."""

    id: str
    intencion: str
    titulo: str
    texto: str
    fuente: str
    imagen: str | None
    vigencia: str
    similitud: float


_df = pd.read_csv(FRAGMENTOS).fillna({"imagen": "", "vigencia": ""})
# El título pesa: se repite para que cuente más que el cuerpo del fragmento.
_documentos = (_df["titulo"] + " " + _df["titulo"] + " " + _df["texto"]).map(limpiar_texto)
_vectorizador = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
_matriz = _vectorizador.fit_transform(_documentos)


def _alias_en_titulo(titulo: str) -> set[str]:
    """Alias de carrera que el título trae entre paréntesis, p. ej. '(ITIID, ITI, TI)'."""
    entre_parentesis = " ".join(re.findall(r"\(([^)]*)\)", titulo))
    return set(limpiar_texto(entre_parentesis).split()) & ALIAS_CARRERAS


_alias_de_fragmento = [_alias_en_titulo(t) for t in _df["titulo"]]

# Cada alias -> el alias principal de su carrera (el primero entre paréntesis: "ti" -> "itiid", "im" -> "meca"),
# y el alias principal -> el nombre de la carrera (el título antes del paréntesis: "Ingeniería Mecatrónica").
_PRINCIPAL, _NOMBRE = {}, {}
for _titulo in _df["titulo"]:
    _parentesis = re.search(r"^(.*?) \(([^)]*)\)", _titulo)
    _alias = [a for a in limpiar_texto(_parentesis.group(2)).split() if a in ALIAS_CARRERAS] if _parentesis else []
    if _alias:
        _NOMBRE.setdefault(_alias[0], _parentesis.group(1))
        for _a in _alias:
            _PRINCIPAL.setdefault(_a, _alias[0])


def carreras_pedidas(texto: str) -> set[str]:
    """Carreras que nombra la pregunta, por sigla ("IMA") o por nombre ("manufactura").

    Devuelve el alias principal de cada una, así "TI" y "tecnologías de la información" cuentan como una sola.
    """
    limpio = limpiar_texto(texto)
    alias = (set(limpio.split()) & ALIAS_CARRERAS) | {NOMBRES_CARRERAS[m] for m in _NOMBRE_CARRERA.findall(limpio)}
    return {_PRINCIPAL.get(a, a) for a in alias}


def nombre_carrera(alias: str) -> str:
    """Nombre de la carrera de un alias ("meca" -> "Ingeniería Mecatrónica"); si no se conoce, el alias."""
    return _NOMBRE.get(_PRINCIPAL.get(alias, alias), alias)


def _filtrar_por_alias(texto: str, indices):
    """Si la pregunta nombra una carrera, deja solo los fragmentos de esa carrera.

    Devuelve (índices, exacto); exacto es True si ya quedó un cuatrimestre concreto, las estadías o el resumen de una pregunta de materias.
    """
    palabras = carreras_pedidas(texto)
    if not palabras:
        # Regla: sin una carrera nombrada, la pregunta es general ("qué licenciaturas tiene la UPQ", "qué es el
        # TSU") y no debe responderse con el fragmento de una carrera al azar. Los ~70 fragmentos por carrera
        # repiten "Licenciatura en…", "TSU" o "qué es" y le ganaban por volumen a la lista general (F007) y a la
        # explicación del TSU (F008). Igual que con las rutas, solo compiten si la pregunta nombra su carrera.
        generales = [i for i in indices if not _alias_de_fragmento[i]]
        return (generales or indices), False
    filtrados = [i for i in indices if _alias_de_fragmento[i] & palabras]
    if not filtrados:
        return indices, False
    # "estadías de meca": las estadías de esa carrera, no su resumen ni un cuatrimestre.
    if PIDE_ESTADIA.search(limpiar_texto(texto)):
        estadias = [i for i in filtrados if "estadias" in limpiar_texto(_df.at[i, "titulo"])]
        if estadias:
            return estadias, True
    # "tercero de TI", "3er cuatri de meca": las materias de ese cuatrimestre.
    n = _cuatrimestre_pedido(texto)
    if n:
        del_cuatri = [i for i in filtrados if _es_del_cuatrimestre(_df.at[i, "titulo"], n)]
        if del_cuatri:
            return del_cuatri, True
    # Sin cuatrimestre ni estadías concretos, ya sea una pregunta general ("de qué trata IMA") o de materias
    # ("materias de meca", "qué materias lleva IDIA"), va al resumen y mapa curricular de la carrera.
    resumenes = [i for i in filtrados if not PIDE_DETALLE.search(limpiar_texto(_df.at[i, "titulo"]))]
    return (resumenes or filtrados), bool(resumenes) and bool(PIDE_DETALLE.search(limpiar_texto(texto)))


def _filtrar_costos(texto: str, indices):
    """Costos: posgrado, carrera o modalidad. Aquí no aplica el filtro de carrera (que manda al resumen de la carrera).

    - Si nombra un posgrado y no un trámite con precio propio, es el costo de la maestría (F151); con trámite
      ("título de posgrado") compiten los demás. Sin posgrado, F151 no compite: "cuánto cuesta la inscripción"
      daba la inscripción a maestría.
    - Si nombra una carrera o una modalidad y no un trámite con precio propio, son los costos principales (F085):
      "precio de ingeniería en software" daba los precios de títulos (F133) por la palabra "precio".
    Devuelve (índices, exacto); exacto es True si ya quedó un solo fragmento por regla.
    """
    limpio = limpiar_texto(texto)
    tramite = PIDE_TRAMITE.search(limpio)
    es_posgrado = [_df.at[i, "titulo"].startswith(TITULO_COSTO_POSGRADO) for i in indices]
    if PIDE_POSGRADO.search(limpio) and not tramite:
        posgrado = [i for i, es in zip(indices, es_posgrado) if es]
        if posgrado:
            return posgrado, True
    indices = [i for i, es in zip(indices, es_posgrado) if not es]
    if (carreras_pedidas(texto) or PIDE_CARRERA_O_MODALIDAD.search(limpio)) and not tramite:
        principales = [i for i in indices if _df.at[i, "titulo"].startswith(TITULO_COSTOS_PRINCIPALES)]
        if principales:
            return principales, True
    return indices, False


def _filtrar_por_ruta(texto: str, indices):
    """Los fragmentos de una ruta solo compiten si la pregunta nombra un lugar por donde pasa.

    Sin ese lugar la pregunta es general ("cuánto cuesta el camión") y no debe responderse con una ruta.
    Devuelve (índices, exacto); exacto es True si ya quedaron solo rutas.
    """
    rutas = [i for i in indices if _df.at[i, "titulo"].startswith("Ruta ")]
    if not rutas:
        return indices, False
    limpio = limpiar_texto(texto)
    numero = _RUTA_PEDIDA.search(limpio)
    if numero:
        pedida = [i for i in rutas if _df.at[i, "titulo"].startswith(f"Ruta {numero.group(1)} ")]
        if pedida:
            return pedida, True
    if LUGARES_DE_RUTA.search(limpio):
        return rutas, True
    return [i for i in indices if i not in rutas], False


def buscar(texto: str, intencion: str, k: int = 1, umbral: float = UMBRAL_SIMILITUD,
           carrera: str | None = None) -> list[Fragmento]:
    """Devuelve hasta k fragmentos de la intención con similitud >= umbral, del más parecido al menos.

    carrera: alias de la carrera de la conversación. Si la pregunta no nombra ninguna, los filtros (carrera,
    cuatrimestre y estadías) la tratan como si la trajera: "y sus estadías" con "meca" = "estadías de meca".
    La similitud se mide con la pregunta tal cual: el alias suelto movía el parecido hacia otros fragmentos.
    El orquestador decide cuándo pasarla.
    """
    pregunta = texto
    if carrera and not carreras_pedidas(texto):
        texto = f"{texto} {carrera}"
    # Las estadías viven en dos intenciones: las de cada carrera en oferta_educativa y la explicación
    # general en estadias. Sin esto, "qué son las estadías" con oferta_educativa daba las de una carrera
    # al azar, y "estadías de IDIA" con estadias daba la explicación general.
    # Excepción: si pide al coordinador o responsable, se queda en estadias aunque nombre la carrera.
    limpio = limpiar_texto(texto)
    if intencion in (INTENCION_CARRERAS, INTENCION_ESTADIAS) and PIDE_ESTADIA.search(limpio):
        pide_carrera = carreras_pedidas(texto) and not PIDE_COORDINADOR.search(limpio)
        intencion = INTENCION_CARRERAS if pide_carrera else INTENCION_ESTADIAS
    indices = _df.index[_df["intencion"] == intencion]
    if len(indices) == 0:
        return []
    if intencion == INTENCION_COSTOS:
        # Los costos no dependen de la carrera (F085): "cuánto cuesta meca" no debe ir al resumen de Mecatrónica.
        indices, exacto = _filtrar_costos(texto, indices)
    elif (intencion == INTENCION_ESTADIAS and PIDE_ESTADIA.search(limpio) and PIDE_PERSONA.search(limpio)
          and carreras_pedidas(texto)):
        # "con quién hablo de mi estadía de comercio": el coordinador de esa carrera (F148).
        coordinadores = [i for i in indices if _df.at[i, "titulo"].startswith(TITULO_COORDINADORES)]
        indices, exacto = (coordinadores, True) if coordinadores else (indices, False)
    else:
        indices, exacto = _filtrar_por_alias(texto, indices)
    indices, ruta_clara = _filtrar_por_ruta(texto, indices)
    if exacto or ruta_clara:
        umbral = 0.0  # ya está claro qué se pide: no hace falta que el texto se parezca
    consulta = _vectorizador.transform([limpiar_texto(pregunta)])
    similitudes = cosine_similarity(consulta, _matriz[indices])[0]
    orden = similitudes.argsort()[::-1][:k]

    resultado = []
    for pos in orden:
        if similitudes[pos] < umbral:
            break
        fila = _df.loc[indices[pos]]
        resultado.append(Fragmento(
            id=fila["id"], intencion=fila["intencion"], titulo=fila["titulo"], texto=fila["texto"],
            fuente=fila["fuente"], imagen=fila["imagen"] or None, vigencia=fila["vigencia"],
            similitud=float(similitudes[pos]),
        ))
    return resultado
