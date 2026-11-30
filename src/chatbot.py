"""Orquestador: une guardrails, caché, router, herramientas y recuperador en una sola llamada.

Flujo y 3 niveles según la confianza del router (umbrales en models/config.json):
  confianza >= umbral_alto           -> respuesta (herramienta, fragmento oficial o respuesta corta)
  umbral_bajo <= confianza < alto    -> "¿Quisiste decir…?" con el top-3
  confianza < umbral_bajo            -> fallback con datos de contacto
"""
import json
import random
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
NIVEL_RESPUESTA, NIVEL_ACLARACION, NIVEL_FALLBACK = "respuesta", "aclaracion", "fallback"
INTENCIONES_SOCIALES = {"saludo", "despedida", "agradecimiento"}
MAX_PALABRAS_SEGUIMIENTO = 5  # memoria corta: solo preguntas de seguimiento cortas


class ChatbotUPQ:
    def __init__(self, raiz: Path = RAIZ, ruta_registro: Path | None = None):
        # Archivo donde se registran las consultas y los votos (sin datos personales).
        self.ruta_registro = ruta_registro or registro.RUTA_REGISTRO
        umbrales = json.loads((raiz / "models" / "config.json").read_text(encoding="utf-8"))
        self.umbral_alto = float(umbrales["umbral_alto"])
        self.umbral_bajo = float(umbrales["umbral_bajo"])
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

    # ------------------------------------------------------------------ API pública
    def responder(self, texto, contexto: str | None = None) -> dict:
        """Recibe la pregunta del usuario y devuelve el dict del contrato (ver README).

        contexto: la intención de la respuesta anterior en esta conversación (memoria corta). Sirve para
        preguntas de seguimiento como "y cuánto dura" después de "qué carreras hay".
        """
        inicio = time.perf_counter()

        ok, texto, motivo = guardrails.validar_entrada(texto)
        if not ok:
            return self._cerrar(self._guardrail(motivo), inicio, texto)

        clave = limpiar_texto(texto)
        guardado = self.cache.get(clave)
        if guardado is not None:
            guardado["origen"] = ORIGEN_CACHE
            return self._cerrar(guardado, inicio, texto)

        prediccion = router.predecir(clave)
        intencion, confianza, top3 = prediccion["intencion"], prediccion["confianza"], prediccion["top3"]

        usa_contexto = self._sigue_el_tema(clave, contexto, confianza, top3)
        if usa_contexto:
            # Se responde con la intención anterior; la confianza es la que el modelo le da a esa intención.
            intencion, confianza = contexto, dict(top3)[contexto]
            resultado = self._contestar(texto, intencion)
        elif confianza >= self.umbral_alto:
            resultado = self._contestar(texto, intencion)
        elif confianza >= self.umbral_bajo:
            resultado = self._aclarar(top3)
        else:
            resultado = self._fallback()
        resultado.update(intencion=intencion, confianza=confianza, top3=top3, contexto_usado=usa_contexto)

        if not guardrails.validar_salida(resultado["respuesta"]):
            resultado.update(self._guardrail("salida_invalida"))
        # Solo se guardan respuestas del modelo que no cambian con el día (las del calendario sí cambian).
        # Tampoco las que dependen del contexto: "y cuánto dura" significa otra cosa en otro tema.
        elif (resultado["origen"] == ORIGEN_MODELO and resultado["herramienta"] != "calendario"
              and not usa_contexto):
            self.cache.set(clave, resultado)
        return self._cerrar(resultado, inicio, texto)

    def sugerencia_relacionada(self, textos_usuario: list[str], top3: list) -> str | None:
        """Pregunta sugerida relacionada con la última respuesta que el usuario todavía no ha hecho.

        textos_usuario: lo que el usuario ha escrito en la conversación. top3: el de la última respuesta.
        """
        todas = self.config["preguntas_sugeridas"]
        if self._sugeridas_por_intencion is None:
            self._sugeridas_por_intencion = sugeridas.agrupar_por_intencion(
                todas, lambda p: router.predecir(limpiar_texto(p))["intencion"])
        hechas = sugeridas.preguntas_ya_hechas(todas, textos_usuario, limpiar_texto)
        return sugeridas.sugerencia_relacionada(self._sugeridas_por_intencion, top3, hechas, todas)

    def responder_intencion(self, intencion: str, texto: str = "") -> dict:
        """Contesta una intención elegida por el usuario en el "¿Quisiste decir…?"."""
        inicio = time.perf_counter()
        resultado = self._contestar(texto, intencion)
        resultado.update(intencion=intencion, confianza=1.0, top3=[(intencion, 1.0)])
        return self._cerrar(resultado, inicio, texto)

    def registrar_voto(self, texto: str, resultado: dict, util: bool) -> bool:
        """Registra el 👍 (util=True) o 👎 (util=False) de una respuesta. Alimenta el reentrenamiento."""
        return registro.registrar({
            "texto": texto, "intencion": resultado.get("intencion"), "confianza": resultado.get("confianza"),
            "origen": resultado.get("origen"), "util": util,
        }, self.ruta_registro)

    def etiqueta(self, intencion: str) -> str:
        """Nombre legible de una intención para la interfaz ("becas" -> "Becas")."""
        return self.config["etiquetas"].get(intencion, intencion.replace("_", " ").capitalize())

    # ------------------------------------------------------------------ niveles
    def _contestar(self, texto: str, intencion: str) -> dict:
        corta = self.respuestas.get(intencion)
        if corta is None:
            return self._fallback()
        eleccion = herramientas.elegir(intencion, texto) if texto else None
        if eleccion:
            nombre, args = eleccion
            return self._base(herramientas.ejecutar(nombre, **args), herramientas.FUENTES[nombre],
                              ORIGEN_MODELO, NIVEL_RESPUESTA, herramienta=nombre)
        fragmentos = recuperador.buscar(texto, intencion, k=1) if texto else []
        if fragmentos:
            f = fragmentos[0]
            return self._base(f.texto, f.fuente, ORIGEN_MODELO, NIVEL_RESPUESTA, fragmento={
                "id": f.id, "titulo": f.titulo, "imagen": f.imagen,
                "vigencia": f.vigencia, "similitud": f.similitud,
            })
        return self._base(corta["respuesta"], corta["fuente"], ORIGEN_MODELO, NIVEL_RESPUESTA)

    def _aclarar(self, top3: list) -> dict:
        # Saludo, despedida y agradecimiento no son temas que valga la pena sugerir en "¿Quisiste decir…?".
        sugerencias = [i for i, _ in top3 if i not in INTENCIONES_SOCIALES]
        if not sugerencias:
            return self._fallback()
        return self._base(self.config["aclaracion"], "", ORIGEN_FALLBACK, NIVEL_ACLARACION,
                          es_fallback=True, sugerencias=sugerencias)

    def _fallback(self) -> dict:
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
            "contexto_usado": False,
        }
        resultado.update(extra)
        return resultado

    def _cerrar(self, resultado: dict, inicio: float, texto: str = "") -> dict:
        """Mide la latencia y registra la consulta (registro.py quita los datos personales)."""
        resultado["latencia_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
        registro.registrar({"texto": texto, **resultado}, self.ruta_registro)
        return resultado
