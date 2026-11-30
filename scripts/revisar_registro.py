"""Exporta a CSV las consultas registradas que conviene revisar a mano.

Toma logs/consultas.jsonl (lo escribe la app; nunca se sube al repo) y separa tres casos:
  voto_negativo  el usuario marcó 👎 la respuesta
  aclaracion     el bot no estuvo seguro y preguntó "¿Quisiste decir…?"
  fallback       el bot no entendió y dio los datos de contacto
Cada fila lleva la intención que predijo el modelo y su confianza, para decidir qué variantes faltan en el corpus.
Los rechazos de guardrails no se exportan: esos son correctos a propósito.

Uso:
  python scripts/revisar_registro.py
  python scripts/revisar_registro.py --registro logs/consultas.jsonl --salida logs/revision_registro.csv

La salida queda por defecto en logs/ (está en .gitignore) porque contiene preguntas de usuarios.
Recuerda: estas consultas sirven para MEDIR y para inspirar variantes nuevas; no se copian tal cual al corpus.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "logs" / "consultas.jsonl"
SALIDA = RAIZ / "logs" / "revision_registro.csv"
UMBRALES = RAIZ / "models" / "config.json"
COLUMNAS = ["motivo_revision", "texto", "intencion", "confianza", "origen", "veces", "ultima_fecha"]


def leer_registro(ruta: Path) -> list[dict]:
    """Lee el JSONL línea por línea; ignora líneas vacías o dañadas en lugar de tronar."""
    eventos = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            try:
                eventos.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
    return eventos


def motivo_revision(evento: dict, umbral_bajo: float) -> str | None:
    """Decide si una línea del registro hay que revisarla y por qué. None = no se revisa."""
    if evento.get("util") is False:
        return "voto_negativo"
    if "util" in evento or evento.get("origen") != "fallback":
        return None  # 👍, respuestas normales, caché y guardrails
    nivel = evento.get("nivel")
    if nivel in ("aclaracion", "fallback"):
        return nivel
    # Registros viejos sin "nivel": se deduce con el umbral bajo (entre bajo y alto = "¿Quisiste decir…?").
    return "aclaracion" if (evento.get("confianza") or 0) >= umbral_bajo else "fallback"


def revisar(eventos: list[dict], umbral_bajo: float) -> pd.DataFrame:
    """Filtra los eventos a revisar y junta las consultas repetidas en una sola fila (columna veces)."""
    filas = []
    for e in eventos:
        motivo = motivo_revision(e, umbral_bajo)
        if motivo and e.get("texto"):  # texto None = tenía datos personales y no se guardó
            filas.append({"motivo_revision": motivo, "texto": e["texto"], "intencion": e.get("intencion"),
                          "confianza": round(e.get("confianza") or 0, 2), "origen": e.get("origen"),
                          "fecha": e.get("fecha", "")})
    if not filas:
        return pd.DataFrame(columns=COLUMNAS)
    df = pd.DataFrame(filas)
    df = (df.groupby(["motivo_revision", "texto"], as_index=False, dropna=False)
            .agg(intencion=("intencion", "last"), confianza=("confianza", "last"), origen=("origen", "last"),
                 veces=("texto", "size"), ultima_fecha=("fecha", "max")))
    orden = {"voto_negativo": 0, "fallback": 1, "aclaracion": 2}
    df = df.sort_values(["motivo_revision", "confianza"], key=lambda c: c.map(orden) if c.name == "motivo_revision" else c)
    return df[COLUMNAS].reset_index(drop=True)


def main(argv=None) -> int:
    """Lee el registro, exporta a CSV las consultas por revisar y regresa 0 si todo salió bien."""
    parser = argparse.ArgumentParser(description="Exporta las consultas con 👎, fallback y '¿Quisiste decir…?'.")
    parser.add_argument("--registro", type=Path, default=REGISTRO, help="ruta del consultas.jsonl")
    parser.add_argument("--salida", type=Path, default=SALIDA, help="ruta del CSV de salida")
    args = parser.parse_args(argv)

    if not args.registro.exists():
        print(f"No existe {args.registro}. Usa la app (streamlit run app.py) para generar consultas o pide el archivo.")
        return 1
    umbral_bajo = float(json.loads(UMBRALES.read_text(encoding="utf-8"))["umbral_bajo"])
    eventos = leer_registro(args.registro)
    df = revisar(eventos, umbral_bajo)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.salida, index=False, encoding="utf-8")

    print(f"Leídas {len(eventos)} líneas de {args.registro}")
    conteo = df.groupby("motivo_revision")["veces"].agg(["size", "sum"]) if len(df) else None
    for motivo in ("voto_negativo", "fallback", "aclaracion"):
        n, total = (conteo.loc[motivo] if conteo is not None and motivo in conteo.index else (0, 0))
        print(f"  {motivo:14} {n} consultas distintas ({total} en total)")
    print(f"CSV guardado en {args.salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
