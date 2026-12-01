"""Orquestador: une guardrails, caché, router, herramientas y recuperador en una sola llamada.

Flujo: guardrails -> conversación corta ("ok", "no gracias") -> caché -> router, y 3 niveles según la confianza
del router (umbrales en models/config.json):
  confianza >= umbral_alto           -> respuesta (herramienta, fragmento oficial o respuesta corta)
  umbral_bajo <= confianza < alto    -> respuesta con el mejor fragmento de la intención top-1 si su similitud con
                                        la pregunta es >= umbral_fragmento (origen "modelo+fragmento"); si no,
                                        "¿Quisiste decir…?" con el top-3
  confianza < umbral_bajo            -> fallback: por tema si la pregunta trae palabras de un tema
                                        (config/asistente.json, "fallback_por_tema"); si no, el genérico
"""
import json
import random
import re
import time
from pathlib import Path

import pandas as pd

from src import guardrails, herramientas, recuperador, registro, router
from src.cache import Cache
from src.preprocesamiento import limpiar_texto
from src import sugeridas

RAIZ = Path(__file__).resolve().parent.parent

# Valores de origen y nivel que devuelve responder()
ORIGEN_GUARDRAIL, ORIGEN_CACHE, ORIGEN_MODELO, ORIGEN_FALLBACK = "guardrail", "cache", "modelo", "fallback"
ORIGEN_MODELO_FRAGMENTO = "modelo+fragmento"  # confianza media, pero con un fragmento muy parecido a la pregunta
ORIGEN_CONVERSACION = "conversacion"  # "ok", "no entendí", "cuéntame más", "no gracias": ver config "conversacion"
NIVEL_RESPUESTA, NIVEL_ACLARACION, NIVEL_FALLBACK = "respuesta", "aclaracion", "fallback"
INTENCIONES_SOCIALES = {"saludo", "despedida", "agradecimiento"}
MAX_BOTONES_TEMA, MAX_BOTONES_GENERALES = 3, 5  # preguntas sugeridas en los botones de "cuéntame más"
MAX_PALABRAS_SEGUIMIENTO = 5  # memoria corta: solo preguntas de seguimiento cortas
# La carrera de la conversación solo se usa en estas intenciones ("y sus estadías", "y en tercero");
# en costos, becas, etc. se ignora (los costos no dependen de la carrera).
INTENCIONES_CON_CARRERA = {recuperador.INTENCION_CARRERAS, recuperador.INTENCION_ESTADIAS}

# F148: coordinadores de estancias y estadías, una línea por carrera. Con carrera se muestra solo su línea.
FRAGMENTO_COORDINADORES = "F148"
DUDAS_GENERALES_ESTADIAS = "Dudas generales: vinculacion.academica@upq.edu.mx"
# Alias principal de la carrera -> texto que identifica su línea en F148.
LINEA_COORDINADOR = {
    "itiid": "Tecnologías de la Información", "idia": "Datos e Inteligencia Artificial", "meca": "Mecatrónica",
    "ima": "Manufactura", "ita": "Automotriz", "lad": "Administración", "lcia": "Comercio Internacional",
}
# Palabras que en F148 también señalan una carrera, aunque no sean alias del recuperador ("sistemas" choca con
# MISTA y Sistemas Productivos allá). "datos" no cuenta tras artículo o posesivo: "los datos del coordinador".
PALABRAS_COORDINADOR = [
    (re.compile(r"\b(?:software|sistemas)\b"), "itiid"),
    (re.compile(r"(?<!\blos )(?<!\bsus )(?<!\bmis )(?<!\btus )\bdatos\b"), "idia"),
    (re.compile(r"\bnegocios\b"), "lcia"),
]


class ChatbotUPQ:
    """Carga el modelo, los umbrales y los mensajes una sola vez y contesta cada pregunta con responder()."""

    def __init__(self, raiz: Path = RAIZ, ruta_registro: Path | None = None):
        self.ruta_registro = ruta_registro or registro.RUTA_REGISTRO
        umbrales = json.loads((raiz / "models" / "config.json").read_text(encoding="utf-8"))
        self.umbral_alto = float(umbrales["umbral_alto"])
        self.umbral_bajo = float(umbrales["umbral_bajo"])
        # Similitud mínima del fragmento para responder con confianza media (scripts/calibrar_fragmento.py).
        # Si falta o es null, la confianza media siempre pregunta "¿Quisiste decir…?", como antes.
        fragmento = umbrales.get("umbral_fragmento")
        self.umbral_fragmento = None if fragmento is None else float(fragmento)
        self.config = json.loads((raiz / "config" / "asistente.json").read_text(encoding="utf-8"))

        corpus = pd.read_csv(raiz / "data" / "corpus_upq.csv")
        # Una sola respuesta por intención: se toma la primera que aparezca.
        cortas = corpus.drop_duplicates("intencion").set_index("intencion")
        self.respuestas = cortas[["respuesta", "fuente"]].to_dict("index")
        # Palabras que aparecen en el corpus: la memoria corta solo se usa si la pregunta tiene al menos una
        # (así "asdfgh" o "aaaa…" no se contestan con el tema anterior).
        self.vocabulario = {p for texto in corpus["texto"] for p in limpiar_texto(texto).split()}
        self.cache = Cache(capacidad=128)
        # El fallback puede ser un texto o una lista de variantes (se elige una sin repetir la anterior).
        fallback = self.config["fallback"]
        self.fallbacks = [fallback] if isinstance(fallback, str) else list(fallback)
        self._ultimo_fallback = None
        self._sugeridas_por_intencion = None  # se calcula la primera vez que se pide
        # Conversación corta: frase completa ya limpia -> tipo ("confirmacion", "no_entendi", "mas", "negacion").
        self._frases_conversacion = {
            limpiar_texto(frase): tipo
            for tipo, datos in self.config.get("conversacion", {}).items() for frase in datos["frases"]
        }
        # Fallback por tema: por cada intención, un patrón por palabra o frase (ya limpias, palabra completa).
        self.temas_fallback = self.config.get("fallback_por_tema", {})
        self._patrones_tema = {
            intencion: [(re.compile(rf"\b{re.escape(limpiar_texto(p))}\b"), len(limpiar_texto(p).split()))
                        for p in datos["palabras"] if limpiar_texto(p)]
            for intencion, datos in self.temas_fallback.items()
        }

    # ------------------------------------------------------------------ API pública
    def responder(self, texto, contexto: str | None = None, carrera: str | None = None,
                  textos_usuario: list[str] | None = None) -> dict:
        """Recibe la pregunta del usuario y devuelve el dict del contrato (ver README).

        contexto: la intención de la respuesta anterior en esta conversación (memoria corta). Sirve para
        preguntas de seguimiento como "y cuánto dura" después de "qué carreras hay".
        carrera: alias de la última carrera que nombró el usuario (recuperador.carreras_pedidas). Si la pregunta
        no nombra carrera y la intención final es oferta_educativa o estadias, se busca con esa carrera
        ("y sus estadías" después de "de qué trata meca"); el resultado lo dice en "carrera_usada".
        textos_usuario: lo que el usuario ha escrito en la conversación; solo sirve para no sugerirle en los botones de
        la conversación corta una pregunta que ya hizo.

        Si el mensaje completo es una frase de la conversación corta ("ok", "no entendí", "cuéntame más", "no"),
        contesta en el momento, sin router, con origen "conversacion", nivel "respuesta", sin fuente y con los
        botones en "botones": [{"etiqueta", "pregunta"}] (se envía como pregunta) o [{"etiqueta", "intencion"}].
        """
        inicio = time.perf_counter()

        ok, texto, motivo = guardrails.validar_entrada(texto)
        if not ok:
            return self._cerrar(self._guardrail(motivo), inicio, texto)

        clave = limpiar_texto(texto)
        tipo_conversacion = self._frases_conversacion.get(clave)
        if tipo_conversacion:
            return self._cerrar(self._conversar(tipo_conversacion, contexto, textos_usuario or []), inicio, texto)
        # La carrera de la conversación solo cuenta si la pregunta no nombra otra.
        carrera = carrera if carrera and not recuperador.carreras_pedidas(texto) else None
        # Con carrera en contexto, la misma pregunta puede tener otra respuesta: no se lee de la caché.
        guardado = None if carrera else self.cache.get(clave)
        if guardado is not None:
            guardado["origen"] = ORIGEN_CACHE
            return self._cerrar(guardado, inicio, texto)

        prediccion = router.predecir(clave)
        intencion, confianza, top3 = prediccion["intencion"], prediccion["confianza"], prediccion["top3"]

        usa_contexto = self._sigue_el_tema(clave, contexto, confianza, top3)
        if usa_contexto:
            # Se responde con la intención anterior; la confianza es la que el modelo le da a esa intención.
            intencion, confianza = contexto, dict(top3)[contexto]
        if intencion not in INTENCIONES_CON_CARRERA:
            carrera = None
        if usa_contexto or confianza >= self.umbral_alto:
            resultado = self._contestar(texto, intencion, carrera)
        elif confianza >= self.umbral_bajo:
            resultado = self._fragmento_fuerte(texto, intencion, carrera) or self._aclarar(top3)
        else:
            resultado = self._fallback(clave)
        resultado.update(intencion=intencion, confianza=confianza, top3=top3, contexto_usado=usa_contexto)
        self._ajustar_a_la_carrera(resultado, texto, carrera)

        if not guardrails.validar_salida(resultado["respuesta"]):
            resultado.update(self._guardrail("salida_invalida"))
        # Solo se guardan respuestas del modelo que no cambian con el día (las del calendario sí cambian).
        # Tampoco las que dependen del contexto: "y cuánto dura" significa otra cosa en otro tema, y "y sus
        # estadías" otra cosa con otra carrera.
        elif (resultado["origen"] in (ORIGEN_MODELO, ORIGEN_MODELO_FRAGMENTO)
              and resultado["herramienta"] != "calendario" and not usa_contexto and not resultado["carrera_usada"]):
            self.cache.set(clave, resultado)
        return self._cerrar(resultado, inicio, texto)

    def sugerencia_relacionada(self, textos_usuario: list[str], top3: list) -> str | None:
        """Pregunta sugerida relacionada con la última respuesta que el usuario todavía no ha hecho.

        textos_usuario: lo que el usuario ha escrito en la conversación. top3: el de la última respuesta.
        """
        todas = self.config["preguntas_sugeridas"]
        hechas = sugeridas.preguntas_ya_hechas(todas, textos_usuario, limpiar_texto)
        return sugeridas.sugerencia_relacionada(self._agrupar_sugeridas(), top3, hechas, todas)

    def responder_intencion(self, intencion: str, texto: str = "") -> dict:
        """Contesta una intención elegida por el usuario en el "¿Quisiste decir…?"."""
        inicio = time.perf_counter()
        resultado = self._contestar(texto, intencion)
        resultado.update(intencion=intencion, confianza=1.0, top3=[(intencion, 1.0)])
        return self._cerrar(resultado, inicio, texto)

    def etiqueta(self, intencion: str) -> str:
        """Nombre legible de una intención para la interfaz ("becas" -> "Becas")."""
        return self.config["etiquetas"].get(intencion, intencion.replace("_", " ").capitalize())

    def tema(self, intencion: str) -> str:
        """Nombre del tema para el fallback por tema ("admision" -> "admisión"); si no hay, la etiqueta."""
        datos = self.temas_fallback.get(intencion)
        return datos["tema"] if datos else self.etiqueta(intencion).lower()

    def tema_de_la_pregunta(self, clave: str) -> str | None:
        """Intención cuyo tema nombra la pregunta (texto ya limpio), o None.

        Determinista: gana el tema con más palabras encontradas (una frase cuenta sus palabras, así
        "cambio de carrera" pesa más que "carrera"); si empatan, el primero en el orden de la configuración.
        """
        mejor, puntos_mejor = None, 0
        for intencion, patrones in self._patrones_tema.items():
            puntos = sum(n for patron, n in patrones if patron.search(clave))
            if puntos > puntos_mejor:
                mejor, puntos_mejor = intencion, puntos
        return mejor

    # ------------------------------------------------------------------ conversación corta
    def _agrupar_sugeridas(self) -> dict[str, list[str]]:
        """Las preguntas sugeridas agrupadas por la intención que les da el router (se calcula una vez)."""
        if self._sugeridas_por_intencion is None:
            self._sugeridas_por_intencion = sugeridas.agrupar_por_intencion(
                self.config["preguntas_sugeridas"], lambda p: router.predecir(limpiar_texto(p))["intencion"])
        return self._sugeridas_por_intencion

    def _conversar(self, tipo: str, contexto: str | None, textos_usuario: list[str]) -> dict:
        """Respuesta fija a un mensaje corto de conversación; los botones dependen del tema anterior (contexto).

        No es una respuesta con información oficial: sin fuente, sin intención y sin alimentar la memoria corta.
        """
        datos = self.config["conversacion"][tipo]
        tema = contexto if contexto and contexto not in INTENCIONES_SOCIALES else None
        mensaje, botones = datos["respuesta"], []
        if tipo == "confirmacion" and tema:
            pregunta = self.sugerencia_relacionada(textos_usuario, [(tema, 1.0)])
            botones = [self._boton_pregunta(pregunta)] if pregunta else []
        elif tipo == "no_entendi" and tema:
            botones = [{"etiqueta": f"Volver a {self.tema(tema)}", "intencion": tema}]
        elif tipo == "mas":
            hechas = sugeridas.preguntas_ya_hechas(self.config["preguntas_sugeridas"], textos_usuario, limpiar_texto)
            preguntas = [p for p in self._agrupar_sugeridas().get(tema, []) if p not in hechas][:MAX_BOTONES_TEMA]
            if preguntas:
                mensaje = datos["respuesta_tema"].format(tema=self.tema(tema))
            else:  # sin tema, o sin preguntas nuevas de ese tema: las sugeridas de la pantalla de inicio
                pendientes = [p for p in self.config["preguntas_sugeridas"] if p not in hechas]
                preguntas = sugeridas.siguiente_tanda(pendientes or self.config["preguntas_sugeridas"], [],
                                                      MAX_BOTONES_GENERALES)[0]
            botones = [self._boton_pregunta(p) for p in preguntas]
        return self._base(mensaje, "", ORIGEN_CONVERSACION, NIVEL_RESPUESTA, confianza=1.0,
                          botones=botones, conversacion=tipo)

    @staticmethod
    def _boton_pregunta(pregunta: str) -> dict:
        return {"etiqueta": pregunta, "pregunta": pregunta}

    # ------------------------------------------------------------------ niveles
    def _contestar(self, texto: str, intencion: str, carrera: str | None = None) -> dict:
        corta = self.respuestas.get(intencion)
        if corta is None:
            return self._fallback()
        eleccion = herramientas.elegir(intencion, texto) if texto else None
        if eleccion and self._pide_coordinador_de_carrera(texto, intencion, carrera):
            eleccion = None  # "con quién hablo de mi estadía de comercio": su coordinador (F148), no Vinculación
        if eleccion:
            nombre, args = eleccion
            return self._base(herramientas.ejecutar(nombre, **args), herramientas.FUENTES[nombre],
                              ORIGEN_MODELO, NIVEL_RESPUESTA, herramienta=nombre)
        fragmentos = recuperador.buscar(texto, intencion, k=1, carrera=carrera) if texto else []
        if fragmentos:
            return self._con_fragmento(fragmentos[0], ORIGEN_MODELO)
        return self._base(corta["respuesta"], corta["fuente"], ORIGEN_MODELO, NIVEL_RESPUESTA)

    def _fragmento_fuerte(self, texto: str, intencion: str, carrera: str | None = None) -> dict | None:
        """Confianza media: responde con el mejor fragmento de la intención top-1 si su similitud con la pregunta
        llega a umbral_fragmento. Si no llega (o no hay fragmento), None y el orquestador aclara como siempre.

        Solo fragmentos: las herramientas y la respuesta corta se quedan para la confianza alta.
        """
        if self.umbral_fragmento is None:
            return None
        fragmentos = recuperador.buscar(texto, intencion, k=1, carrera=carrera)
        if not fragmentos or fragmentos[0].similitud < self.umbral_fragmento:
            return None
        return self._con_fragmento(fragmentos[0], ORIGEN_MODELO_FRAGMENTO)

    def _con_fragmento(self, f: recuperador.Fragmento, origen: str) -> dict:
        # "intencion" es la del fragmento: puede ser otra que la del router ("estadías de meca" con estadias da
        # F042, de oferta_educativa). La interfaz la usa como tema de la conversación.
        return self._base(f.texto, f.fuente, origen, NIVEL_RESPUESTA, fragmento={
            "id": f.id, "intencion": f.intencion, "titulo": f.titulo, "imagen": f.imagen,
            "vigencia": f.vigencia, "similitud": f.similitud,
        })

    @staticmethod
    def _pide_coordinador_de_carrera(texto: str, intencion: str, carrera: str | None) -> bool:
        """Estancias o estadías, pide a la persona ("coordinador", "con quién hablo") y hay carrera."""
        limpio = limpiar_texto(texto)
        return (intencion == recuperador.INTENCION_ESTADIAS and bool(recuperador.PIDE_ESTADIA.search(limpio))
                and bool(recuperador.PIDE_COORDINADOR.search(limpio))
                and bool(carrera or recuperador.carreras_pedidas(texto)))

    def _ajustar_a_la_carrera(self, resultado: dict, texto: str, carrera: str | None) -> None:
        """Ajusta una respuesta con fragmento a la carrera de la pregunta o de la conversación.

        - F148 (coordinadores) con carrera: solo la línea de esa carrera más el contacto general de Vinculación.
        - Si se buscó con la carrera de la conversación, se antepone "Sobre <carrera>:" y queda en carrera_usada.
        """
        f = resultado["fragmento"]
        if not f:
            return
        if f["id"] == FRAGMENTO_COORDINADORES:
            resultado["respuesta"] = self._lineas_de_coordinador(resultado["respuesta"], texto, carrera)
        if carrera:
            resultado["carrera_usada"] = carrera
            resultado["respuesta"] = f"Sobre {recuperador.nombre_carrera(carrera)}:\n\n{resultado['respuesta']}"

    @staticmethod
    def _lineas_de_coordinador(texto_f148: str, pregunta: str, carrera: str | None) -> str:
        """Las líneas de F148 de las carreras pedidas (o la de la conversación); sin carrera, el texto completo."""
        pedidas = recuperador.carreras_pedidas(pregunta)
        if not pedidas:
            limpio = limpiar_texto(pregunta)
            pedidas = {alias for patron, alias in PALABRAS_COORDINADOR if patron.search(limpio)}
        pedidas = pedidas or ({carrera} if carrera else set())
        marcas = [LINEA_COORDINADOR[a] for a in pedidas if a in LINEA_COORDINADOR]
        # Una línea por carrera: "Mecatrónica: Arturo Hernández Hernández, arturo.hernandez@upq.mx."
        lineas = [linea for linea in re.split(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚÑ])", texto_f148)
                  if any(marca in linea.split(":")[0] for marca in marcas)]
        if not lineas:
            return texto_f148
        return "\n\n".join(lineas + [DUDAS_GENERALES_ESTADIAS])

    def _aclarar(self, top3: list) -> dict:
        # Saludo, despedida y agradecimiento no son temas que valga la pena sugerir en "¿Quisiste decir…?".
        sugerencias = [i for i, _ in top3 if i not in INTENCIONES_SOCIALES]
        if not sugerencias:
            return self._fallback()
        mensaje = self.config["aclaracion"].format(tema=self.etiqueta(sugerencias[0]).lower())
        return self._base(mensaje, "", ORIGEN_FALLBACK, NIVEL_ACLARACION,
                          es_fallback=True, sugerencias=sugerencias)

    def _fallback(self, clave: str = "") -> dict:
        """Fallback por tema si la pregunta nombra un tema conocido; si no, el genérico con contacto.

        Solo se llama desde el nivel de confianza baja (y desde _aclarar/_contestar sin opciones); los
        guardrails usan _guardrail, que nunca da fallback por tema.
        """
        intencion = self.tema_de_la_pregunta(clave) if clave else None
        if intencion:
            datos = self.temas_fallback[intencion]
            mensaje = self.config["fallback_tema"].format(tema=datos["tema"], pagina=datos["pagina"],
                                                          contacto=datos["contacto"])
            return self._base(mensaje, datos["pagina"], ORIGEN_FALLBACK, NIVEL_FALLBACK, es_fallback=True,
                              sugerencias=[intencion], fallback_tema=intencion)
        return self._base(self._mensaje_fallback(), self.config["fuente_fallback"],
                          ORIGEN_FALLBACK, NIVEL_FALLBACK, es_fallback=True)

    def _guardrail(self, motivo: str) -> dict:
        mensaje = self.config["motivos_guardrail"].get(motivo) or self._mensaje_fallback()
        return self._base(mensaje, "", ORIGEN_GUARDRAIL, NIVEL_FALLBACK, es_fallback=True, motivo=motivo)

    # ------------------------------------------------------------------ utilidades
    def _sigue_el_tema(self, clave: str, contexto: str | None, confianza: float, top3: list) -> bool:
        """Memoria corta: pregunta de seguimiento corta, dudosa y compatible con el tema anterior."""
        return (contexto is not None and contexto not in INTENCIONES_SOCIALES
                and confianza < self.umbral_alto
                and len(clave.split()) <= MAX_PALABRAS_SEGUIMIENTO
                and any(p in self.vocabulario for p in clave.split())
                and contexto in dict(top3))

    def _mensaje_fallback(self) -> str:
        """Una variante del fallback al azar, distinta de la anterior si hay más de una."""
        opciones = [m for m in self.fallbacks if m != self._ultimo_fallback] or self.fallbacks
        self._ultimo_fallback = random.choice(opciones)
        return self._ultimo_fallback

    @staticmethod
    def _base(respuesta, fuente, origen, nivel, es_fallback=False, **extra) -> dict:
        resultado = {
            "intencion": None, "confianza": 0.0, "top3": [],
            "respuesta": respuesta, "fuente": fuente, "es_fallback": es_fallback,
            "origen": origen, "nivel": nivel, "fragmento": None, "herramienta": None, "sugerencias": [],
            "contexto_usado": False, "fallback_tema": None, "carrera_usada": None, "botones": [], "conversacion": None,
        }
        resultado.update(extra)
        return resultado

    def _cerrar(self, resultado: dict, inicio: float, texto: str = "") -> dict:
        """Mide la latencia y registra la consulta (registro.py quita los datos personales)."""
        resultado["latencia_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
        registro.registrar({"texto": texto, **resultado}, self.ruta_registro)
        return resultado
