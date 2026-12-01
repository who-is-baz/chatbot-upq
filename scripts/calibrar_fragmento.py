"""Calibra umbral_fragmento (S): en confianza media, responder directo si el fragmento se parece mucho.

Entre umbral_bajo y umbral_alto el chatbot busca el mejor fragmento de la intención top-1; si su similitud con la
pregunta es >= S, responde con él, y si no, pregunta "¿Quisiste decir…?". S se elige SOLO con el corpus (validación
cruzada, los mismos 5 folds de calibrar_umbrales.py) y data/fuera_de_alcance.csv; los sets de prueba
(data/prueba_*.csv) nunca se usan para elegirlo.

- Corpus: cada frase recibe la predicción de un modelo que no la vio. Las de confianza media pasan al recuperador con
  su intención top-1, igual que en el chatbot.
- Ajenas: las que pasan los guardrails, con el modelo entrenado con todo el corpus (como en calibrar_umbrales.py).
- S es el valor más bajo, de 0.01 en 0.01, con 0 ajenas respondidas y al menos 95 % de acierto de intención en las
  frases que se responderían (con al menos 5 frases, el mismo mínimo de calibrar_umbrales.py).
Imprime la curva y guarda S en models/config.json sin tocar umbral_alto ni umbral_bajo.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src import recuperador  # noqa: E402
from src.entrenamiento import crear_modelo  # noqa: E402
from src.guardrails import validar_entrada  # noqa: E402
from src.preprocesamiento import limpiar_texto  # noqa: E402

PRECISION_MINIMA = 0.95  # acierto mínimo de intención en las frases que se responderían
MINIMO_CASOS = 5         # frases respondidas mínimas para confiar en ese acierto
SIN_FRAGMENTO = -1.0     # "similitud" de una pregunta sin fragmento: nunca alcanza S
REJILLA = np.round(np.arange(0, 1.001, 0.01), 2)


def similitud_top1(textos, intenciones) -> np.ndarray:
    """Similitud del mejor fragmento de la intención con cada pregunta, buscado igual que en el chatbot."""
    similitudes = []
    for texto, intencion in zip(textos, intenciones):
        fragmentos = recuperador.buscar(texto, intencion, k=1)
        similitudes.append(fragmentos[0].similitud if fragmentos else SIN_FRAGMENTO)
    return np.array(similitudes)


def curva(sim_validas, acierto, sim_ajenas, valores) -> pd.DataFrame:
    """Por cada S: válidas de confianza media que se responderían, su acierto y ajenas que se responderían."""
    filas = []
    for s in valores:
        responde = sim_validas >= s
        filas.append({"S": s, "validas_respondidas": int(responde.sum()),
                      "pct_de_conf_media": responde.mean() if len(responde) else np.nan,
                      "acierto_intencion": acierto[responde].mean() if responde.any() else np.nan,
                      "ajenas_respondidas": int((sim_ajenas >= s).sum())})
    return pd.DataFrame(filas)


def elegir_umbral(sim_validas, acierto, sim_ajenas, rejilla=REJILLA) -> float | None:
    """El S más bajo con 0 ajenas respondidas y >= PRECISION_MINIMA de acierto en >= MINIMO_CASOS respondidas.

    sim_validas y acierto son de las frases del corpus con confianza media; sim_ajenas, de las ajenas con confianza
    media. Devuelve None si ningún S cumple (el nivel queda apagado).
    """
    for s in rejilla:
        responde = sim_validas >= s
        if (responde.sum() >= MINIMO_CASOS and acierto[responde].mean() >= PRECISION_MINIMA
                and not (sim_ajenas >= s).any()):
            return float(s)
    return None


def main():
    """Calcula S, imprime la curva y guarda umbral_fragmento en models/config.json."""
    ruta_config = RAIZ / "models" / "config.json"
    config = json.loads(ruta_config.read_text(encoding="utf-8"))
    bajo, alto = config["umbral_bajo"], config["umbral_alto"]

    corpus = pd.read_csv(RAIZ / "data" / "corpus_upq.csv")
    fuera = pd.read_csv(RAIZ / "data" / "fuera_de_alcance.csv")
    # Las que ya rechazan los guardrails nunca llegan al modelo.
    fuera = fuera[[validar_entrada(t)[0] for t in fuera.texto]]

    X, y = corpus.texto.map(limpiar_texto), corpus.intencion.to_numpy()
    vectorizador, modelo = crear_modelo()
    pipe = Pipeline([("tfidf", vectorizador), ("clf", modelo)])
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    proba = cross_val_predict(pipe, X, y, cv=folds, method="predict_proba")
    clases = np.unique(y)
    conf, prediccion = proba.max(axis=1), clases[proba.argmax(axis=1)]
    proba_fuera = pipe.fit(X, y).predict_proba(fuera.texto.map(limpiar_texto))
    conf_fuera, prediccion_fuera = proba_fuera.max(axis=1), pipe.classes_[proba_fuera.argmax(axis=1)]

    medio = (conf >= bajo) & (conf < alto)
    medio_fuera = (conf_fuera >= bajo) & (conf_fuera < alto)
    sim_validas = similitud_top1(corpus.texto[medio], prediccion[medio])
    acierto = prediccion[medio] == y[medio]
    sim_ajenas = similitud_top1(fuera.texto[medio_fuera], prediccion_fuera[medio_fuera])
    s = elegir_umbral(sim_validas, acierto, sim_ajenas)

    print(f"Umbrales de models/config.json: umbral_bajo = {bajo} | umbral_alto = {alto}")
    print(f"Confianza media: {medio.sum()} de {len(y)} frases del corpus (validación cruzada), "
          f"{acierto.mean():.0%} con la intención top-1 correcta | ajenas: {medio_fuera.sum()} de {len(fuera)}")
    if len(sim_ajenas):
        print(f"Similitud máxima de una ajena en confianza media: {sim_ajenas.max():.3f}")
    print("\nCurva (en confianza media):")
    valores = sorted(set(np.round(np.arange(0, 1.001, 0.05), 2)) | ({s} if s is not None else set()))
    tabla = curva(sim_validas, acierto, sim_ajenas, valores)
    print(tabla.to_string(index=False, formatters={
        "S": "{:.2f}".format, "pct_de_conf_media": "{:.0%}".format, "acierto_intencion": "{:.1%}".format}))

    if s is None:
        print(f"\nNingún S cumple 0 ajenas y >= {PRECISION_MINIMA:.0%} de acierto: umbral_fragmento = null "
              "(la confianza media siempre aclara).")
    else:
        fila = tabla[tabla.S == s].iloc[0]
        respondidas = int(fila.validas_respondidas)
        print(f"\numbral_fragmento = {s}: responde {respondidas} de {medio.sum()} frases de confianza media "
              f"({respondidas / len(y):.0%} de todo el corpus) con {fila.acierto_intencion:.1%} de acierto de "
              f"intención; {int(fila.ajenas_respondidas)} ajenas respondidas")
    config["umbral_fragmento"] = s
    ruta_config.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Guardado: umbral_fragmento en models/config.json")


if __name__ == "__main__":
    main()
