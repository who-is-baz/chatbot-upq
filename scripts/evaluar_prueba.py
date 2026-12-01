"""Evalúa el chatbot completo con un conjunto de preguntas etiquetadas (nunca se usan para entrenar).

Uso: python scripts/evaluar_prueba.py data/prueba_adversarial.csv
El CSV necesita las columnas texto e intencion_esperada ("fuera_de_alcance" o "guardrail" para las que
no debe contestar). Columna opcional fragmento_esperado: ids separados por | ("F001|F002"); también
"herramienta" (respondió una herramienta) o "corta" (respuesta corta, sin fragmento). Vacía = no se mide.
El registro de consultas se manda a una carpeta temporal para no ensuciar logs/.
"""
import sys
import tempfile
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.chatbot import ChatbotUPQ  # noqa: E402

NO_CONTESTAR = {"fuera_de_alcance", "guardrail"}
HERRAMIENTA, CORTA = "herramienta", "corta"


def fragmento_obtenido(resultado: dict) -> str:
    """Qué dio la respuesta: el id del fragmento, "herramienta" o "corta"."""
    if resultado.get("herramienta"):
        return HERRAMIENTA
    if resultado.get("fragmento"):
        return resultado["fragmento"]["id"]
    return CORTA


def fragmento_correcto(esperado, obtenido: str) -> bool | None:
    """True si lo obtenido es una de las opciones esperadas ("F001|F002"); None si no hay nada esperado."""
    if not isinstance(esperado, str):
        return None
    opciones = {o.strip() for o in esperado.split("|") if o.strip()}
    return obtenido in opciones if opciones else None


def _acierto_fragmento(fila) -> bool | None:
    """Fragmento correcto y en la intención correcta ("corta" en otra intención no es un acierto)."""
    correcto = fragmento_correcto(fila.fragmento_esperado, fila.fragmento)
    return None if correcto is None else bool(correcto and fila.prediccion == fila.intencion_esperada)


def main(ruta):
    """Pasa cada pregunta del CSV por el chatbot e imprime el resumen por nivel y los casos de error."""
    prueba = pd.read_csv(ruta)
    with tempfile.TemporaryDirectory() as temporal:
        bot = ChatbotUPQ(ruta_registro=Path(temporal) / "consultas.jsonl")
        resultados = [bot.responder(texto) for texto in prueba.texto]

    prueba["origen"] = [r["origen"] for r in resultados]
    prueba["nivel"] = [r["nivel"] for r in resultados]
    prueba["prediccion"] = [r["intencion"] for r in resultados]
    prueba["fallback_tema"] = [r.get("fallback_tema") for r in resultados]
    prueba["confianza"] = [round(r["confianza"] or 0, 2) for r in resultados]
    prueba["en_top3"] = [e in [i for i, _ in (r["top3"] or [])] for e, r in zip(prueba.intencion_esperada, resultados)]
    con_fragmento = "fragmento_esperado" in prueba.columns
    if con_fragmento:
        prueba["fragmento"] = [fragmento_obtenido(r) for r in resultados]
        prueba["fragmento_ok"] = [_acierto_fragmento(fila) for fila in prueba.itertuples()]

    validas = prueba[~prueba.intencion_esperada.isin(NO_CONTESTAR)]
    ajenas = prueba[prueba.intencion_esperada == "fuera_de_alcance"]
    reglas = prueba[prueba.intencion_esperada == "guardrail"]
    directas = validas[validas.nivel == "respuesta"]
    aclaradas = validas[validas.nivel == "aclaracion"]

    print(f"Preguntas: {len(prueba)} (válidas {len(validas)}, ajenas {len(ajenas)}, guardrails {len(reglas)})")
    print(f"Guardrails que rechazaron: {(reglas.origen == 'guardrail').sum()} de {len(reglas)}")
    print(f"Válidas con respuesta directa: {len(directas)} ({len(directas) / len(validas):.0%}), "
          f"correctas: {(directas.prediccion == directas.intencion_esperada).mean():.0%}")
    print(f"Válidas con '¿Quisiste decir...?': {len(aclaradas)} ({len(aclaradas) / len(validas):.0%}), "
          f"con la correcta en el top-3: {aclaradas.en_top3.mean():.0%}")
    print(f"Válidas en fallback: {(validas.nivel == 'fallback').sum()} ({(validas.nivel == 'fallback').mean():.0%}), "
          f"de ellas con fallback por tema: {validas.fallback_tema.notna().sum()}")
    print(f"Ajenas: rechazadas {(ajenas.nivel == 'fallback').sum()}, con aclaración {(ajenas.nivel == 'aclaracion').sum()}, "
          f"respondidas directo {(ajenas.nivel == 'respuesta').sum()} (de {len(ajenas)}); "
          f"con fallback por tema: {ajenas.fallback_tema.notna().sum()}")
    if "tipo" in prueba.columns and (prueba.tipo == "hueco").any():
        huecos = prueba[prueba.tipo == "hueco"]
        oficial, por_tema = (huecos.nivel == "respuesta").sum(), huecos.fallback_tema.notna().sum()
        print(f"Huecos: respuesta oficial {oficial}, fallback por tema {por_tema}, "
              f"aclaración {(huecos.nivel == 'aclaracion').sum()}, "
              f"fallback genérico {((huecos.nivel == 'fallback') & huecos.fallback_tema.isna()).sum()} "
              f"-> útiles {oficial + por_tema} de {len(huecos)} ({(oficial + por_tema) / len(huecos):.0%})")
    if con_fragmento:
        medibles = directas[directas.fragmento_ok.notna()]
        print(f"Fragmento correcto en directas: {int(medibles.fragmento_ok.sum())} de {len(medibles)}")

    errores = prueba[(~prueba.intencion_esperada.isin(NO_CONTESTAR) & (prueba.prediccion != prueba.intencion_esperada))
                     | ((prueba.intencion_esperada == "fuera_de_alcance") & (prueba.nivel == "respuesta"))]
    print("\nCasos para el análisis de errores:")
    print(errores[["texto", "intencion_esperada", "prediccion", "confianza", "nivel"]].to_string(index=False))
    if con_fragmento:
        mal = directas[directas.fragmento_ok == False]  # noqa: E712 (la columna también tiene None)
        print("\nDirectas con otro fragmento:")
        print(mal[["texto", "fragmento_esperado", "fragmento"]].to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else RAIZ / "data" / "prueba_adversarial.csv")
