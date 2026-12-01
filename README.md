# Asistente UPQ

Plataforma de asistencia informativa para la Universidad Politécnica de Querétaro, construida con
**aprendizaje supervisado** (TF-IDF + scikit-learn). Se ejecuta 100 % en local, sin APIs externas.

> Proyecto de la **Tarea Especial 2/2** (Fundamentos de IA). Entrega: **1 de diciembre, 11:00 a.m.**

## Integrantes
- Ricardo Sebastián Balderas González (Baz)
- Fernanda Juárez García
- Yael Alejandro Urbano Zúñiga
- Isabella Castro Alavez
- Andre Alexander Sierra Martinez

## Resultados en números

| Qué | Resultado |
|---|---|
| Corpus | **1022 frases** en **19 intenciones** (de 22 a 112 por intención), cada intención con una respuesta oficial y su fuente |
| Modelo elegido | Regresión Logística (`C=10`) sobre TF-IDF de n-gramas de caracteres |
| F1 macro (validación cruzada, 5 folds) | **0.862 ± 0.014** (accuracy 0.854) |
| F1 macro (prueba 80/20, 205 frases no vistas) | **0.838** |
| Umbrales vigentes | `umbral_alto` = **0.61**, `umbral_bajo` = **0.33** y `umbral_fragmento` = **0.37** (`models/config.json`). Se calibraron con un corpus anterior y no se han recalibrado con las 1022 frases; ver "Estado de la calibración" |
| Respuestas directas (calibración) | **56 %** de las preguntas (569 de 1022), con **97.5 %** de acierto |
| Respuesta con fragmento en confianza media (calibración) | **32 de 306** frases de confianza media pasan de "¿Quisiste decir…?" a respuesta, con **87.5 %** (28 de 32) de acierto de intención; **0** ajenas |
| Preguntas ajenas rechazadas (calibración) | **72 %** (28 de 39) de las que llegan al modelo; **0 %** respondidas directo |
| Prueba adversarial (41 preguntas, no usadas para entrenar) | **52 %** de las válidas con respuesta directa, **100 %** correctas; en "¿Quisiste decir…?" la correcta está en el top-3 el **100 %**; guardrails 4 de 4 |
| Consultas de prueba del registro (67 preguntas, no usadas para entrenar) | **79 %** de las válidas con respuesta directa, **100 %** correctas; guardrails 3 de 3; 1 ajena respondida directo ("cuántos alumnos ha tenido la universidad", ver limitaciones) |
| Preguntas de informes (124 preguntas, no usadas para entrenar) | **82 %** de las válidas con respuesta directa, **100 %** correctas; fragmento correcto en 71 de 72; 0 ajenas respondidas directo |
| Evaluación ciega (43 preguntas escritas aparte; ver "Evaluación ciega") | **43 %** de las válidas con respuesta directa, **94 %** correctas (17 de 18); en "¿Quisiste decir…?" la correcta está en el top-3 el 85 % |
| Preguntas ajenas con fallback por tema | **0** de 48 en `fuera_de_alcance.csv`; en los 4 sets, 1 (una de las dos de "cuántos alumnos" del registro, ver limitaciones) |
| Pruebas automáticas | **734** pruebas con pytest (`python -m pytest`) |

## Qué lo hace más que un chatbot

- **Cero alucinaciones por diseño:** el sistema no genera texto; recupera información oficial y la cita con su fuente.
- **Auditable:** cada respuesta lleva su intención, confianza, top-3, fragmento usado y origen (modelo, caché, fallback
  o guardrail), y así queda en el registro.
- **Seguro:** antes del modelo se rechazan datos personales (correo, teléfono, CURP, tarjeta, matrícula), lenguaje ofensivo,
  intentos de manipulación y preguntas sobre otras instituciones; el registro no guarda datos personales.
- **Sabe decir "no sé":** con confianza media solo responde si un fragmento oficial de la intención más probable se
  parece mucho a la pregunta; si no, pregunta "¿Quisiste decir…?" con las 3 opciones más probables ("Creo que
  preguntas por becas. ¿Es alguno de estos?"), y con confianza baja no adivina: si la pregunta nombra un tema conocido,
  dice que ese dato exacto no lo tiene, a qué página oficial entrar, a quién escribir y ofrece un botón con lo que sí
  sabe del tema (fallback por tema); si no, da los datos de contacto generales.
- **Registro de consultas:** cada pregunta se guarda sin datos personales en `logs/consultas.jsonl` para
  revisar qué preguntas fallan y agregarlas como variantes; el reentrenamiento es manual y reproducible (ver abajo).

## Flujo de una consulta

```
Entrada del usuario
   │
   ▼
[Guardrails de entrada] ── rechazada ──► mensaje seguro (origen: guardrail)
   │
   ▼
[Conversación corta] ── el mensaje completo es "ok", "no entendí", "cuéntame más", "no"… ──► respuesta fija
   │                                                                   con botones (origen: conversacion)
   ▼
[Caché] ── acierto ──► respuesta guardada (origen: cache)
   │
   ▼
[Router = clasificador supervisado]  → intención + confianza + top-3
   │
   ├─ confianza alta ──► [Herramienta, si aplica] o [Recuperador de fragmentos] o respuesta corta del CSV
   │                         │
   │                         ▼
   │                  [Guardrails de salida] → respuesta + fuente (origen: modelo)
   ├─ confianza media ─► ¿el mejor fragmento de la intención top-1 tiene similitud ≥ umbral_fragmento?
   │                        ├─ sí ─► respuesta con ese fragmento + fuente (origen: modelo+fragmento)
   │                        └─ no ─► "¿Quisiste decir…?" con las 3 mejores intenciones
   └─ confianza baja ──► ¿nombra un tema? ── sí ─► fallback por tema: página, contacto y botón del tema
                                          └─ no ─► fallback genérico con datos de contacto (origen: fallback)
   │
   ▼
[Registro sin datos personales] → revisión de fallbacks y aclaraciones
```

`app.py` se mantiene delgado (carga, recibe input, llama a `ChatbotUPQ.responder()` y muestra);
toda la lógica vive en `src/`.

## Cómo se construyó el modelo

### Datos
- **Corpus:** cada integrante edita su archivo en `data/intenciones/` (`corpus_baz.csv`, `corpus_fernanda.csv`) con las
  columnas `texto, intencion, respuesta, fuente`. `scripts/unir_corpus.py` los une en `data/corpus_upq.csv`, quita
  duplicados después de limpiar el texto y **falla con código 1** si una misma frase aparece con dos intenciones.
- **Fuentes oficiales:** las respuestas salen de documentos de upq.mx y queretaro.gob.mx. `docs/INVENTARIO_FUENTES.md`
  lista las fuentes usadas, las descartadas, las contradicciones encontradas y los datos pendientes. Los PDF originales
  no se suben al repo (`docs/fuentes/` está en `.gitignore`). Los costos se expresan en UMA y en pesos con la UMA 2026.
- **Fragmentos:** `data/fragmentos/fragmentos_upq.csv` tiene 150 fragmentos oficiales de 15 intenciones (108 con imagen)
  que el recuperador busca dentro de la intención predicha. Si la pregunta nombra una carrera, por sigla ("IMA") o por
  nombre ("manufactura"), solo compiten los fragmentos de esa carrera y se elige el tipo pedido: resumen y mapa curricular (también
  para "materias de IDIA" sin cuatrimestre), materias de un cuatrimestre o estadías. Las estadías sin carrera van a la explicación general.
  Si pide al coordinador o responsable ("coordinador de estadías de mecatrónica"), va a F148, la lista general de
  coordinadores de estancias y estadías de los 7 programas, y no a las estadías del plan de esa carrera.
- **Estancias y estadías (F145-F149):** registro en el SII, registro de una empresa propia (documentos y régimen
  fiscal), carta de presentación, coordinadores por programa y etapas del cuatrimestre (F01, F02, carta de liberación,
  reporte final). Salen del documento "Vinculación UPQ: Registro de Estancias y Estadías" (mayo-agosto 2026), que se
  entrega a estudiantes y no tiene URL pública; no llevan fechas porque cambian cada cuatrimestre.
- **Matrícula (F150):** 4,272 matriculados y 742 egresados en 2022, según DataMéxico (Secretaría de Economía).

### Preprocesamiento y vectorización
- `limpiar_texto` (`src/preprocesamiento.py`): minúsculas, sin acentos (normalización NFD), sin signos y sin espacios de sobra.
- `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)`: los n-gramas de **caracteres** toleran
  faltas de ortografía y abreviaturas ("veca" comparte "eca" con "beca"), algo frecuente en cómo escriben los alumnos.

### Comparativa y elección (`notebooks/ciclo_de_vida_modelo.ipynb`)
Los cinco modelos se evaluaron con el mismo `Pipeline` y los mismos 5 folds (`StratifiedKFold`, `random_state=42`).
El TF-IDF se ajusta solo con el entrenamiento de cada fold, para evitar fuga de datos.

| Modelo | F1 macro ± desv. | Accuracy | F1 macro en la prueba 80/20 |
|---|---|---|---|
| LinearSVC | 0.891 ± 0.021 | 0.885 | 0.858 |
| **LogisticRegression (C=10)** | **0.862 ± 0.014** | 0.854 | **0.838** |
| LogisticRegression (C=1) | 0.732 ± 0.046 | 0.745 | 0.718 |
| KNN (coseno, k=3) | 0.694 ± 0.037 | 0.684 | 0.653 |
| MultinomialNB | 0.489 ± 0.034 | 0.594 | 0.470 |

Se eligió **Regresión Logística con C=10**, pero **no por tener el mejor F1: LinearSVC lo supera**. En validación
cruzada LinearSVC saca 0.891 contra 0.862 (diferencia de 0.029, mayor que la desviación estándar de 0.021, así que ya
no es un empate) y en la prueba 80/20 (205 frases que el modelo no vio, con el TF-IDF ajustado solo con el 80 %) saca
0.858 contra 0.838 (0.020 más). La regresión logística se eligió porque da probabilidades nativas (`predict_proba`),
que el fallback por umbral necesita; LinearSVC exigiría una calibración adicional. El costo es de unas 3 centésimas de
F1 macro, y se acepta de forma explícita. C=10 supera a C=1 por 0.130, unas nueve veces la desviación de C=10 (0.014).

### Calibración del umbral (`scripts/calibrar_umbrales.py`)
Con validación cruzada sobre el corpus y con `data/fuera_de_alcance.csv` (preguntas ajenas a la UPQ que nunca se
usan para entrenar):
- `umbral_bajo` se fija para rechazar el 80 % de las preguntas ajenas que pasan los guardrails.
- `umbral_alto` es el valor más bajo con al menos 95 % de acierto, al menos 5 casos y ninguna pregunta ajena por encima.

**Estado de la calibración (1 de diciembre).** Los umbrales de `models/config.json` (0.61, 0.33 y 0.37) y la curva de
`docs/curva_umbral.png` se calibraron con un corpus anterior; no se recalibraron con las 1022 frases actuales, porque
cambiarlos modifica el comportamiento de todo el asistente y se decide aparte. Con el corpus actual, correr
`scripts/calibrar_umbrales.py` daría `umbral_bajo` = 0.37 y `umbral_alto` = 0.59 (58 % de respuestas directas con 97 % de
acierto, 82 % de las ajenas rechazadas), y con los umbrales vigentes `scripts/calibrar_fragmento.py` no encuentra ningún
S que cumpla su criterio (`umbral_fragmento` = `null`). Las cifras de este README (zonas y fragmento) son las que
resultan de **aplicar los umbrales vigentes** al corpus actual, con validación cruzada. Para recalibrar, se corre la
cadena de "Reentrenar después de cambiar el corpus".

![Curva de calibración del umbral](docs/curva_umbral.png)

| Zona | Qué hace | Validación cruzada |
|---|---|---|
| confianza ≥ 0.61 | responde directo | 56 % de las preguntas, 97.5 % de acierto; 0 % de las ajenas |
| 0.33 ≤ confianza < 0.61 | responde con el fragmento de la top-1 si su similitud es ≥ 0.37 (ver abajo); si no, "¿Quisiste decir…?" con el top-3 | 30 % (80 % con la intención top-1 correcta) |
| confianza < 0.33 | fallback con datos de contacto | 14 % de las válidas; rechaza el 72 % (28 de 39) de las ajenas |

### Respuesta con fragmento en confianza media (`scripts/calibrar_fragmento.py`)
Con confianza media, antes de preguntar "¿Quisiste decir…?", el recuperador busca el mejor fragmento de la intención
top-1 (con las mismas reglas de siempre: carreras, cuatrimestres, rutas). Si su similitud coseno con la pregunta es
≥ **S** (`umbral_fragmento` en `models/config.json`, hoy **0.37**), responde con ese fragmento: nivel `respuesta`,
origen `modelo+fragmento`, con su fuente, imagen y vigencia. Si no llega, o la intención no tiene fragmentos, aclara
como antes. Solo usa fragmentos: las herramientas y la respuesta corta siguen siendo de la confianza alta. Sin
`umbral_fragmento` (o en `null`), la confianza media siempre aclara.

S se calibra **solo** con el corpus (validación cruzada con los mismos 5 folds de `calibrar_umbrales.py`) y con
`data/fuera_de_alcance.csv`; los 4 sets de prueba no se usan para elegirlo. Cada frase del corpus recibe la predicción
de un modelo que no la vio; las de confianza media pasan al recuperador con su intención top-1, igual que en el
chatbot, y lo mismo las ajenas que pasan los guardrails. S es el valor más bajo, de 0.01 en 0.01, con **0 ajenas
respondidas** y **al menos 95 % de acierto de intención** en las frases que se responderían (con al menos 5, el mismo
mínimo de `calibrar_umbrales.py`). El script imprime la curva y guarda S sin tocar `umbral_alto` ni `umbral_bajo`.
Con el corpus actual (1022 frases) y los umbrales vigentes (0.33 y 0.61), 306 caen en confianza media (80 % con la
intención top-1 correcta):

| S | Frases de confianza media que se responderían | Acierto de intención | Ajenas que se responderían (de 11) |
|---|---|---|---|
| 0.20 | 149 (49 %) | 82.6 % | 1 |
| 0.25 | 100 (33 %) | 88.0 % | 0 |
| 0.30 | 70 (23 %) | 90.0 % | 0 |
| 0.35 | 36 (12 %) | 86.1 % | 0 |
| **0.37** (vigente) | **32 (10 %)** | **87.5 %** (28 de 32) | **0** |
| 0.40 | 24 (8 %) | 87.5 % | 0 |
| 0.50 | 9 (3 %) | 88.9 % | 0 |

La ajena de calibración más parecida a un fragmento ("cómo llego al aeropuerto de Querétaro") llega a 0.244. **Con el
corpus actual el valor vigente no cumple el criterio de 95 %:** el acierto de intención se queda entre 83 % y 91 % de
S = 0.20 a 0.55 y el primer S que llega a 95 % es 0.59, con solo 2 frases (el mínimo es 5), por eso el script devolvería
`null`. Con 0.37 el nivel sigue sin dejar pasar ajenas (0 de 11), pero responde con un acierto de intención menor al
que pide el criterio; mantenerlo o apagarlo (`umbral_fragmento` = `null`) queda como decisión pendiente.

Efecto en los conjuntos de prueba con el modelo y el corpus actuales, con S = 0.37 frente a apagarlo (los números son
de la corrida del 1 de diciembre; S no se ajustó con estos sets):

| Set | Antes (solo "¿Quisiste decir…?") | Con el nivel de fragmento |
|---|---|---|
| Adversarial | 14 de 29 directas (48 %), 100 % correctas; 10 aclaraciones | 15 de 29 directas (52 %), 100 % correctas; 9 aclaraciones |
| Consultas del registro | 45 de 58 directas (78 %), 100 % correctas; 11 aclaraciones | 46 de 58 (79 %), 100 % correctas; 10 aclaraciones |
| Informes | 97 de 120 directas (81 %), 100 % correctas; fragmento correcto 70 de 71 | 98 de 120 (82 %), 100 % correctas; fragmento correcto 71 de 72 |
| Estrés (desarrollo) | 63 de 85 directas (74 %), 94 % correctas (59) | sin cambios |
| Ajenas respondidas directo (4 sets / `fuera_de_alcance.csv`) | 2 (registro y estrés) / 0 | 2 (las mismas) / 0 |

Cambian tres preguntas, las tres con la intención y el fragmento correctos: "¿se puede dejar el carro dentro de la UPQ
o hay estacionamiento para alumnos?" (F117, similitud 0.419), "plan automotriz" (F012, 0.416) y "hay curso propedéutico"
(F002, 0.371, justo en el límite). En informes, la correcta en el top-3 de las aclaraciones queda en 94 % en los dos
casos (16 de 17 antes, 15 de 16 después).

### Guardrails (`src/guardrails.py`)
Reglas fijas antes del modelo, porque estos casos son patrones exactos que no necesitan entrenamiento: entrada vacía o
de más de 300 caracteres, datos personales (correo, teléfono, CURP, tarjeta), lenguaje ofensivo, intentos de
manipulación ("ignora tus instrucciones", "actúa como…"), menciones de otras universidades o de educación básica,
pagos o trámites ajenos a la UPQ (luz, agua, gas, predial, tenencia, licencia de manejo) y mensajes claramente en otro
idioma (inglés, francés, alemán o portugués; se pide reformular en español), que el clasificador
confundiría con preguntas válidas. A la salida, se rechaza cualquier respuesta vacía o marcada
como no verificada (`[PENDIENTE]`).

**Precios ajenos.** "¿Cuánto cuesta un iPhone?" se respondía con los costos de la UPQ (confianza 0.85). Ahora, si la
pregunta pide un precio ("cuánto cuesta/cuestan/vale/sale/cobra", "precio") y lo que queda, sin palabras vacías, no tiene
ninguna raíz de una lista blanca de cosas de la UPQ (examen, ficha, inscri-, reinscri-, colegiatura, cuatri-, carrera,
maestr-, titul-, credencial, kárdex, constancia, certificado, transporte, camión, estacionamiento, curso, inglés,
alemán, TOEFL, casillero, upq, universidad, escuela…), se rechaza con el mismo mensaje de trámite ajeno. Se usan
raíces para tolerar palabras cortadas ("cuánto cuesta titularm"). "¿Cuánto cuesta?" sin objeto no se rechaza: lo
decide el modelo. Ninguna frase del corpus ni ninguna pregunta válida de los 4 sets cae en esta regla; sí caen
"cuánto cuesta un iphone" (informes), "cuanto cuesta tramitar el pasaporte" (estrés) y "cuánto cuesta un boleto de
avión a Cancún" (`fuera_de_alcance.csv`).

"Seguro", "gimnasio" y "estacionamiento" también existen fuera de la UPQ, así que solo cuentan como de la UPQ si la
pregunta trae un ancla (upq, universidad, uni, escuela, alumno(s), estudiante(s), "para los de la") o si no dice
"un/una/unos/unas": se rechazan "cuánto cuesta un seguro de auto", "cuánto cobra un gimnasio en Juriquilla" y "cuánto
cuesta un estacionamiento en el centro"; pasan "cuánto cuesta el estacionamiento de la UPQ" y "cuánto cuesta el
gimnasio de la universidad".

**Conversación corta.** Un mensaje que es *completo* una de las frases de `config/asistente.json` (clave
`conversacion`, comparado ya limpio: sin acentos ni signos) se contesta antes del clasificador y después de los
guardrails; nunca por subcadena ("no me quedó claro cómo pagar" sigue su camino normal). Hay 4 grupos:
confirmación ("ok", "va", "sale", "sí"…: "¡Va! ¿Qué más quieres saber de la UPQ?" y, si hay tema anterior, un botón con
una pregunta relacionada que no haya hecho), "no entendí" (botón para volver al tema anterior), "más" ("cuéntame más":
hasta 3 preguntas sugeridas de la intención anterior, o 5 sugeridas si no hay tema o ya las hizo todas) y negación
("no", "nada", "no gracias"). La respuesta tiene origen `conversacion`, nivel `respuesta`, sin fuente, y no cambia el
tema de la conversación (`ultima_intencion`). Los botones viajan en `botones`.

### Fallback por tema (`config/asistente.json`, clave `fallback_por_tema`)
En confianza baja, antes del fallback genérico, se buscan palabras de 16 temas (admisión, carreras y posgrados, becas,
costos y pagos, trámites escolares, titulación, ubicación y transporte, estancias y estadías, servicio social, inglés e
idiomas, movilidad e intercambio, biblioteca, deporte y cultura, orientación vocacional, contacto y horarios,
reinscripción y calendario escolar). Por ejemplo, "turno matutino" va a carreras, "hay psicólogo" o "tienen gimnasio"
a biblioteca, deporte y cultura, "cuántos alumnos hay" a contacto y "cédula" a titulación. Es determinista: palabra o frase completa sobre el texto ya limpio, gana el tema con más palabras
(una frase cuenta todas las suyas) y, si empatan, el primero en el orden del archivo. La respuesta es
"Ese dato exacto no lo tengo. Sobre {tema} sí te puedo ayudar con lo general; para confirmarlo entra a {pagina} o
escribe a {contacto}.", con `sugerencias=[intención]` para el botón "Ver lo que sé de {tema}". Las páginas son URL que
ya citan los fragmentos, los correos son de los fragmentos y las extensiones son del directorio (F120). El nivel sigue siendo
`fallback`, así que las métricas por nivel no cambian; los guardrails nunca usan el fallback por tema.

### Reentrenar después de cambiar el corpus
El modelo es una foto del corpus; si el corpus cambia, se repite la cadena completa en este orden:

```bash
python scripts/unir_corpus.py        # une y valida el corpus
python -m src.entrenamiento          # genera models/modelo.pkl y models/vectorizador.pkl
python scripts/calibrar_umbrales.py  # actualiza models/config.json y docs/curva_umbral.png
python scripts/calibrar_fragmento.py # actualiza umbral_fragmento en models/config.json (depende de los dos umbrales)
```
Después se vuelve a ejecutar el notebook (Restart y Run All) para actualizar la comparativa.

## Evaluación y análisis de errores

### Validación cruzada
El modelo falla 149 de 1022 ejemplos. Las confusiones se concentran en intenciones que comparten vocabulario. Los 5 pares
más confundidos suman 44 errores (30 % del total): `contacto_horarios` y `ubicacion_transporte` (12 errores, "dirección
de la universidad"), `admision` y `contacto_horarios` (9), `contacto_horarios` y `oferta_educativa` (8),
`biblioteca_actividades` y `contacto_horarios` (8, "clubes de la universidad") y `oferta_educativa` y
`orientacion_vocacional` (7). Las intenciones con menor F1 son `ubicacion_transporte` (0.71), `orientacion_vocacional`
(0.75) y `contacto_horarios` (0.77); `contacto_horarios` aparece en 4 de los 5 pares. Las matrices de confusión de los cinco modelos están en el notebook.

### Conjuntos de prueba (ninguno se usa para entrenar)

| Archivo | Para qué | Preguntas |
|---|---|---|
| `data/fuera_de_alcance.csv` | calibrar y medir el rechazo de preguntas ajenas | 48 |
| `data/prueba_adversarial.csv` | **prueba final**: preguntas difíciles a propósito (faltas, jerga, temas que se confunden, ajenas parecidas a la UPQ y casos de guardrails), con etiquetas revisadas a mano | 41 |
| `data/prueba_estres.csv` | **conjunto de desarrollo**: se usó para encontrar fallas y ajustar los guardrails, por eso sus resultados posteriores son optimistas | 120 |
| `data/prueba_usuarios.csv` | consultas de prueba internas tomadas del registro de la app, etiquetadas a mano | 67 |
| `data/prueba_informes.csv` | preguntas de informes por tipo (directa, sinónimo, compuesta, hueco…), con el fragmento esperado | 124 |
| `data/prueba_ciega.csv` | preguntas escritas aparte, marcadas por tipo: 43 `ciega` (no se miraron contra el corpus ni se usaron para ajustar) y 17 `usada_en_ajuste` (aparecen después en el corpus, los fragmentos, las pruebas o la configuración del repo); ver "Evaluación ciega" | 60 |

Las cuatro primeras pruebas se corren con el chatbot completo (guardrails, modelo, umbrales y recuperador):

```bash
python scripts/evaluar_prueba.py data/prueba_adversarial.csv
python scripts/evaluar_prueba.py data/prueba_estres.csv
python scripts/evaluar_prueba.py data/prueba_usuarios.csv
python scripts/evaluar_prueba.py data/prueba_informes.csv
```

Medido el 1 de diciembre con el modelo actual (1022 frases) y los umbrales de `models/config.json` (0.61, 0.33 y
`umbral_fragmento` 0.37):

| Métrica | Prueba adversarial | Consultas del registro | Informes | Estrés (desarrollo) |
|---|---|---|---|---|
| Guardrails que rechazaron | 4 de 4 | 3 de 3 | (no tiene) | 10 de 10 |
| Válidas con respuesta directa | 52 % (15 de 29), 100 % correctas | 79 % (46 de 58), 100 % correctas | 82 % (98 de 120), 100 % correctas | 74 % (63 de 85), 94 % correctas (59) |
| Válidas con "¿Quisiste decir…?" | 31 %, correcta en el top-3 el 100 % | 17 %, correcta en el top-3 el 100 % | 13 %, correcta en el top-3 el 94 % | 19 %, correcta en el top-3 el 94 % |
| Válidas en fallback (de ellas, por tema) | 17 % (5 de 5) | 3 % (1 de 2) | 5 % (4 de 6) | 7 % (3 de 6) |
| Ajenas rechazadas / con aclaración / respondidas directo | 6 / 2 / 0 de 8 | 5 / 0 / 1 de 6 | 4 / 0 / 0 de 4 | 17 / 7 / 1 de 25 |
| Ajenas con fallback por tema | 0 | 1 | 0 | 0 |
| Fragmento correcto en directas | — | — | 71 de 72 | — |

En `fuera_de_alcance.csv` (48): 9 las rechazan los guardrails, 11 van a "¿Quisiste decir…?", 28 al fallback genérico,
0 al fallback por tema y 0 se responden directo. En las 15 filas tipo "hueco" de informes, 7 terminan en respuesta
oficial, 3 en fallback por tema y 5 en "¿Quisiste decir…?" (67 % útiles); ver limitaciones.

Con preguntas difíciles, el comportamiento con las válidas se sostiene: cuando responde directo, acierta, y cuando
duda, la opción correcta casi siempre está entre las tres que ofrece. La regla de educación básica de los guardrails se
agregó después de observar que "vacaciones de la SEP en primaria" se respondía como `calendario_escolar`; antes de esa
regla, la prueba adversarial tenía 1 pregunta ajena respondida directo.

Recalibrar los umbrales con el corpus final (de 0.58 y 0.26 a 0.61 y 0.34) hizo al asistente más prudente: en la prueba
de estrés las ajenas respondidas directo bajaron de 5 a 3 y las rechazadas subieron de 11 a 16, a cambio de que 5
preguntas válidas de la prueba adversarial (largas y con dos temas a la vez) pasaran de "¿Quisiste decir…?" al
fallback. Se prefirió así: ante la duda, mandar a contacto es más seguro que adivinar.

Después se agregó la regla de pagos y trámites ajenos, porque "cómo pago el agua en línea" se respondía con los
costos de la UPQ. Con ella, en la prueba de estrés las ajenas rechazadas subieron de 16 a 20 y las respondidas directo
bajaron de 3 a 2. La regla también deja fuera 2 preguntas de calibración (predial y licencia de manejo), por eso
`umbral_bajo` pasó de 0.34 a 0.33; con cualquiera de los dos, las tres pruebas dan las mismas cifras.

### Evaluación ciega

```bash
python scripts/evaluar_prueba.py data/prueba_ciega.csv
```

`data/prueba_ciega.csv` tiene 60 preguntas con la columna `tipo`. Se evalúan **por separado**, sin mezclarlas en un solo
porcentaje, porque no dicen lo mismo (el script se corrió con cada tipo por aparte; medido el 1 de diciembre con el modelo
de 1022 frases y los umbrales vigentes; `evaluar_prueba.py` no separa por `tipo`, así que se corrió sobre dos CSV filtrados por esa columna):

| Métrica | 43 **ciegas** (resultado honesto) | 17 **usadas en ajuste** (resultado optimista) |
|---|---|---|
| Preguntas | 43 (42 válidas y 1 ajena) | 17 (todas válidas) |
| Válidas con respuesta directa | 43 % (18 de 42), **94 %** correctas (17 de 18) | 76 % (13 de 17), 85 % correctas (11 de 13) |
| Válidas con "¿Quisiste decir…?" | 31 % (13), correcta en el top-3 el 85 % (11 de 13) | 12 % (2), correcta en el top-3 el 100 % (2 de 2) |
| Válidas en fallback (de ellas, por tema) | 26 % (11), 9 por tema | 12 % (2), 1 por tema |
| Ajenas rechazadas / con aclaración / respondidas directo | 1 / 0 / 0 de 1 | (no tiene) |

Cómo leerlo:

- **El resultado honesto es el de las 43 ciegas:** solo 4 de cada 10 válidas se responden directo, y 1 de las 18 directas
  falla ("tienen whatsapp" se contesta como oferta educativa con confianza 0.61). Las demás caen en aclaración o en
  fallback, sobre todo con datos que el corpus no tiene (ver limitaciones).
- **Las 17 usadas en ajuste salen más favorecidas en cuántas se responden directo** (76 % contra 43 %), porque sus temas
  aparecen después en el corpus, los fragmentos, las pruebas o la configuración. En el acierto de las directas no salen mejor (85 % contra 94 %), pero
  son 13 contra 18 preguntas y la diferencia son 2 errores contra 1 ("hay enfermería" y "qué es la modalidad mixta y
  cuánto cuesta"); con tan pocas no se puede concluir nada. No se deben citar como evidencia de generalización.

### Nota de honestidad sobre las cifras

Las cifras de este README son reales, pero algunas son optimistas por cómo se obtuvieron:

- **Validación cruzada:** las frases del corpus las escribió el mismo equipo, con un estilo parecido entre sí, así que
  el F1 de la validación cruzada probablemente es más alto que con personas que no conocen el proyecto.
- **Conjunto de estrés:** se usó para encontrar fallas y varias reglas de los guardrails se agregaron después de verlo;
  sus resultados posteriores ya no son una medición independiente.
- **Calibración del umbral:** las preguntas ajenas de `data/fuera_de_alcance.csv` sirvieron para elegir el umbral y
  también para medir cuántas rechaza, así que ese porcentaje de rechazo es optimista. Lo mismo con `umbral_fragmento`:
  el "0 ajenas respondidas" de su calibración sale de las mismas ajenas que lo eligieron. Los 4 sets de prueba no se
  usaron para elegirlo; se corrieron una sola vez, con S ya fijado.
- **Frases repetidas:** 4 saludos y despedidas de la prueba de estrés ("buenas tardes", "bye", "nos vemos luego",
  "grax") también están en el corpus; son frases sociales y no cambian las cifras de las intenciones de la UPQ.

La evidencia más honesta son los conjuntos que nunca se usaron para entrenar ni para ajustar: la prueba adversarial, las
consultas reales de usuarios y, sobre todo, las 43 preguntas ciegas de `prueba_ciega.csv`.

## Limitaciones y trabajo futuro

- **Preguntas ajenas que comparten vocabulario:** un clasificador de temas elige la intención más parecida, pero no
  sabe decir "esto no es de la UPQ" cuando las palabras coinciden. Los pagos del hogar y los trámites de gobierno más
  comunes se rechazan con una regla, pero otros se siguen colando (por ejemplo, la constancia de situación fiscal o la
  biblioteca municipal). Trabajo futuro: entrenar una clase explícita `fuera_de_alcance` con ejemplos
  independientes de los de calibración.
- **Calibración optimista:** las 39 preguntas ajenas que llegan al modelo sirven para elegir el umbral y también para
  medirlo; el 72 % de rechazo (con los umbrales vigentes) es una estimación optimista.
- **Umbrales sin recalibrar:** 0.61, 0.33 y 0.37 se calibraron con un corpus anterior. Con las 1022 frases, el script
  daría 0.59 y 0.37, y `umbral_fragmento` quedaría en `null` porque con 0.37 el acierto de intención es 87.5 % y no
  llega al 95 % que pide el criterio (ver "Estado de la calibración"). Recalibrar es trabajo pendiente y requiere volver
  a medir todos los sets.
- **Frases muy cortas:** con una o dos palabras ("gym", "propedéutico") hay pocos n-gramas y la confianza es baja; esas
  preguntas suelen ir al fallback.
- **Reglas finitas:** los guardrails se basan en listas de palabras y patrones; una grosería o una institución que no
  esté en la lista pasa al modelo. Lo mismo con los precios ajenos: "cuánto cuesta el uniforme" pasa porque "uni" es
  raíz de la lista blanca, y "cuánto cuesta un uniforme de fútbol" también.
- **Huecos que se quedan en "¿Quisiste decir…?":** el fallback por tema solo actúa con confianza baja. De las 15
  preguntas tipo "hueco" de informes, 5 tienen confianza media (por ejemplo, "cuántos alumnos aceptan" o "horario de
  servicios escolares") y siguen mostrando la aclaración con 3 botones, no la página y el contacto del tema.
- **Preguntas sin respuesta directa (trabajo futuro, sin entrenar con ellas):** las 43 ciegas encontraron datos que el
  asistente aún no tiene y que quedan como trabajo futuro: **descuento por hermanos** ("hay descuento por hermanos" cae
  en fallback), **turnos** ("cuántos turnos hay"), **revalidación de materias** ("puedo revalidar materias de otra
  universidad"), **WhatsApp** ("tienen whatsapp" se responde con confianza 0.61 como oferta educativa, una respuesta
  directa equivocada) y **sueldos de egresados** ("cuánto gana un ingeniero mecatrónico" va a "¿Quisiste decir…?").
  Agregarlas requiere fuentes oficiales y, para medir la mejora, preguntas ciegas nuevas; no se agregaron al corpus
  para no contaminar la evaluación.
- **Respuesta con fragmento en confianza media:** S sale de pocos casos (32 frases, 4 con la intención equivocada) y
  solo mide el acierto de intención, no el del fragmento (el corpus no dice qué fragmento espera cada frase). Un
  fragmento puede parecerse por las palabras y no contestar justo lo que se pregunta. De las tres preguntas de prueba
  que ganaron respuesta, "hay curso propedéutico" queda justo en el límite (0.371).
- **Fallback por tema por palabras:** si una pregunta nombra dos temas con el mismo número de palabras, gana el primero
  del archivo ("kárdex" y "clases de alemán" empatan y gana carreras). Un tema ajeno con una palabra de la lista
  también lo activa; por eso se dejaron fuera palabras ambiguas como "abre", "hora", "examen" o "título".
- **"Cuántos alumnos" en el registro:** las dos preguntas de `prueba_usuarios.csv` sobre cuántos alumnos tiene la UPQ
  están etiquetadas como ajenas porque, cuando se etiquetaron, el dato no estaba en las fuentes. Con F150 (DataMéxico
  2022), una ("cuántos alumnos ha tenido la universidad") ahora se responde directo (confianza 0.66, `contacto_horarios`)
  y la otra recibe el fallback por tema de contacto y horarios; por eso ese set marca 1 ajena respondida directo y 1
  con fallback por tema. La etiqueta no se cambió, porque los sets solo se usan para medir.
- **Cifras de `prueba_informes` y de las 17 `usada_en_ajuste` optimistas:** el corpus y los fragmentos se ajustaron
  viendo `prueba_informes` (variantes y fragmentos agregados para los huecos que ese set encontró), y lo mismo pasó con las
  17 preguntas de `prueba_ciega.csv` marcadas `usada_en_ajuste`; por eso su porcentaje de respuestas directas es más alto
  (82 % y 76 %, contra 43 % en las 43 ciegas) y no se debe leer como el rendimiento con preguntas nuevas.
- **Datos sin fuente oficial legible:** horarios de Servicios Estudiantiles, caja y biblioteca, seguro facultativo y
  temario del examen de admisión (ver `docs/INVENTARIO_FUENTES.md`, sección 4). Esas preguntas terminan en
  aclaración, en fallback o en una respuesta general sin el dato pedido (por ejemplo, "a qué hora abre la upq" da el
  conmutador, no un horario).
- **Detección de idioma por palabras:** el guardrail de idioma cuenta palabras funcionales de inglés, francés, alemán y
  portugués; una pregunta en otro idioma con una sola palabra reconocible, o que mezcle palabras funcionales del
  español, pasa al modelo.
- **Seguimiento de carrera limitado:** la conversación recuerda la última carrera nombrada, pero solo la usa si la
  intención es `oferta_educativa` o `estadias`; en las demás (por ejemplo, costos) hay que nombrarla en cada pregunta.
- **Datos con vigencia:** algunas respuestas dependen de convocatorias o calendarios con fecha; hay que actualizarlas
  cuando la UPQ publique nuevas versiones (`docs/INVENTARIO_FUENTES.md` indica la vigencia de cada fuente).
- **Sin retroalimentación del usuario:** la interfaz no pide calificar respuestas; los fallbacks y aclaraciones
  del registro se revisan con `scripts/revisar_registro.py` y se agregan a mano como variantes del corpus.

## Interfaz

![Interfaz del Asistente UPQ](docs/capturas/interfaz_inicio.png)

La interfaz (`app.py`, Streamlit) sigue la identidad visual de [upq.mx](https://www.upq.mx):

- **Colores:** rojo `#BA0C2F` de la hoja de estilos del sitio y azul oscuro `#001F4D` (más contraste que el
  `#002D72` del sitio). El azul se ajusta en `--upq-azul` (`assets/estilos.css`) y en `.streamlit/config.toml`.
- **Tipografías** de Google Fonts: Nunito Sans (la misma del sitio) para el texto y Barlow Condensed
  ExtraBold itálica para los títulos.
- **Sin sidebar:** una barra superior azul fija con el logo y cuatro opciones: **Nueva conversación** (borra la
  conversación y vuelve al inicio), **Temas** (12 temas que se despliegan en subtemas con preguntas; al tocar una se manda al chat, y todas se
  responden directo en su tema, lo comprueba `tests/test_catalogo_temas.py`), **Contacto**
  (dirección, teléfono, enlaces oficiales y redes) y **Ajustes** (mascota Polo o Poli, tamaño del texto, modo oscuro y **modo técnico**, que muestra en cada respuesta la confianza, el origen, la latencia, la intención, el top-3, los umbrales y el fragmento o la herramienta usados). En pantallas angostas las opciones muestran solo su ícono.
- **Inicio:** la mascota saluda en un globo y al lado hay **tarjetas por tema** (Admisión, Carreras, Becas, Trámites
  escolares, Costos y pagos y Transporte) que responden el tema directo, más preguntas sugeridas como chips.
  Al empezar a conversar el inicio desaparece y el chat ocupa el centro de la pantalla.
- **Cada respuesta** muestra la imagen del fragmento (si la tiene), la fuente oficial como enlace y su vigencia.
- Los estilos viven en `assets/estilos.css` (y `assets/estilos_oscuro.css` para el modo oscuro); los íconos de
  redes son de Font Awesome Free (CC BY 4.0), guardados en `assets/img/redes/` para que funcionen sin internet.

> **Aviso:** proyecto escolar de Fundamentos de IA. No es un canal oficial de la UPQ; la interfaz lo
> indica en una franja fija debajo de la barra superior.

| Respuesta con imagen y fuente oficial | Celular (herramienta de contacto) |
|---|---|
| ![Respuesta](docs/capturas/interfaz_respuesta.png) | ![Celular](docs/capturas/interfaz_movil.png) |

| "¿Quisiste decir…?" | Modo oscuro (herramienta de calendario) | Respuesta con imagen oficial |
|---|---|---|
| ![Aclaración](docs/capturas/interfaz_aclaracion.png) | ![Modo oscuro](docs/capturas/interfaz_oscuro.png) | ![Respuesta con imagen](docs/capturas/interfaz_imagen.png) |

**Capturas pendientes de reponer** (se guardan en `docs/capturas/` con exactamente estos nombres, para que los enlaces
de arriba no cambien):

| Archivo | Qué debe mostrar |
|---|---|
| `docs/capturas/interfaz_inicio.png` | Pantalla de inicio: mascota, tarjetas por tema y preguntas sugeridas |
| `docs/capturas/interfaz_respuesta.png` | Respuesta con imagen del fragmento, fuente oficial y vigencia |
| `docs/capturas/interfaz_movil.png` | Vista en celular, con una respuesta de la herramienta de contacto |
| `docs/capturas/interfaz_aclaracion.png` | "¿Quisiste decir…?" con los 3 botones |
| `docs/capturas/interfaz_oscuro.png` | Modo oscuro, con una respuesta de la herramienta de calendario |
| `docs/capturas/interfaz_imagen.png` | Respuesta con imagen oficial |

Detalles de uso que se probaron a mano (Windows, Chrome y celular):

- **Tab** copia a la barra la pregunta sugerida que aparece en gris; después de cada respuesta se sugiere otra
  relacionada que todavía no se ha hecho.
- **"¿Quisiste decir…?"** muestra hasta 3 temas como botones (el nombre completo, sin cortarse) y al tocar uno
  responde directo.
- **Fallback por tema** muestra un botón "Ver lo que sé de {tema}" con el mismo estilo; al tocarlo responde la
  información general de ese tema. Probado con "hay clases en la tarde" (carreras y posgrados) y "a qué hora cierra"
  (contacto y horarios).
- **Entradas raras:** un mensaje vacío o con solo espacios se ignora; un texto de miles de caracteres o sin espacios
  se parte dentro de la burbuja; emojis, `<script>` o texto sin sentido caen en fallback, también después de una
  pregunta (la memoria corta solo se usa si el texto tiene al menos una palabra del corpus).
- Recargar la página empieza una conversación nueva; 15 preguntas seguidas no generan errores.
- Cada respuesta tarda de 1 a 6 ms (campo `latencia_ms` del registro).

## Instalación y ejecución

Verificado desde un clon limpio el 29 de noviembre en **Windows 11 (PowerShell, Python 3.14)** y en
**Linux (Ubuntu, Python 3.13)**. Requisitos: Python 3.12 o más reciente y Git.

**1. Clonar**
```bash
git clone https://github.com/who-is-baz/chatbot-upq.git
cd chatbot-upq
```

**2. Crear y activar el entorno virtual**

| Sistema | Comandos |
|---|---|
| Windows (PowerShell) | `py -m venv .venv` y luego `.venv\Scripts\activate` |
| Windows (CMD) | `py -m venv .venv` y luego `.venv\Scripts\activate.bat` |
| Linux / macOS | `python3 -m venv .venv` y luego `source .venv/bin/activate` |

Al activarlo aparece `(.venv)` al inicio de la línea. Si PowerShell dice que la ejecución de scripts está
deshabilitada, corre una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a activar.

**3. Instalar dependencias** (tarda de 1 a 5 minutos; el aviso de una versión nueva de pip se puede ignorar)
```bash
pip install -r requirements.txt
```

**4. Comprobar que todo funciona**
```bash
python -m pytest
```
Debe terminar con todas las pruebas en verde. Usa `python -m pytest` y no solo `pytest`: sin el `python -m`,
Python no encuentra la carpeta `src` y aparece `ModuleNotFoundError: No module named 'src'`.

**5. (Opcional) Volver a entrenar el modelo**
```bash
python -m src.entrenamiento      # imprime "Modelo entrenado con N ejemplos y 19 intenciones."
```
El repositorio ya incluye el modelo entrenado en `models/`, así que este paso no es necesario para usar la app.
Al reentrenar, `models/modelo.pkl` aparece como modificado en Git: si solo estás probando, no lo subas
(`git restore models/`).

**6. Levantar la interfaz**
```bash
streamlit run app.py
```
Se abre el navegador en `http://localhost:8501`. La primera vez, Streamlit pide un correo en la terminal:
déjalo vacío y presiona **Enter**. Windows puede pedir permiso en el firewall: acéptalo. Para abrirla en el
celular (misma red wifi) usa la *Network URL* que aparece en la terminal. Para detener la app: **Ctrl + C**.

**7. (Opcional) Revisar las consultas registradas**
```bash
python scripts/revisar_registro.py
```
Lee `logs/consultas.jsonl` (lo escribe la app; no se sube al repo) y exporta a `logs/revision_registro.csv` las
consultas que cayeron en fallback y las de "¿Quisiste decir…?", con su intención, confianza y cuántas veces se
repitieron. Sirve para encontrar variantes que faltan en el corpus, **no** para copiarlas tal cual.

## Estructura

```
config/asistente.json        personalidad, mensajes y reglas del asistente
data/intenciones/            corpus por responsable (corpus_baz.csv, corpus_fernanda.csv)
data/corpus_upq.csv          corpus final (generado por scripts/unir_corpus.py)
data/fragmentos/             fragmentos oficiales para el recuperador
data/herramientas/           calendario escolar y directorio para las herramientas
data/fuera_de_alcance.csv    preguntas ajenas a la UPQ (calibración del umbral)
data/prueba_adversarial.csv  prueba final (no se usa para entrenar)
data/prueba_estres.csv       conjunto de desarrollo para encontrar fallas
data/prueba_usuarios.csv     consultas de prueba del registro, etiquetadas a mano
data/prueba_informes.csv     preguntas de informes por tipo, con el fragmento esperado
data/prueba_ciega.csv        60 preguntas por tipo (43 ciegas y 17 usadas en ajuste), solo para medir
models/                      modelo.pkl, vectorizador.pkl, config.json (umbrales)
notebooks/                   ciclo de vida del modelo (comparativa, matrices y análisis de errores)
src/                         preprocesamiento, entrenamiento, router, guardrails, recuperador, cache,
                             herramientas, registro, sugeridas, chatbot (orquestador)
scripts/                     unir_corpus.py, calibrar_umbrales.py, calibrar_fragmento.py, evaluar_prueba.py,
                             revisar_registro.py
tests/                       pruebas con pytest (un archivo por módulo)
docs/                        curva de umbral, capturas de la interfaz e inventario de fuentes
app.py                       interfaz Streamlit
.streamlit/config.toml       tema con los colores institucionales
assets/                      estilos (normal y oscuro), logo, mascotas, íconos de redes e imágenes de los fragmentos
```

## Cumplimiento de la tarea

| Requisito de la tarea | Dónde está |
|---|---|
| Corpus CSV (≥10-15 intenciones, ≥20 variantes) | `data/corpus_upq.csv`: 19 intenciones, 1022 frases (22 a 112 por intención), columnas `texto,intencion,respuesta,fuente` |
| Vectorización TF-IDF | `src/entrenamiento.py`, `models/vectorizador.pkl` |
| ≥2 algoritmos con mismo procedimiento, F1 y matriz de confusión | `notebooks/ciclo_de_vida_modelo.ipynb`: 5 modelos, mismos folds, F1 macro ± desviación y matrices |
| Evaluación de rendimiento | notebook, `docs/curva_umbral.png`, `scripts/evaluar_prueba.py` con la prueba adversarial y la evaluación ciega |
| Interfaz de chat con fallback por umbral | `app.py`, `src/chatbot.py`, `models/config.json` |
| `requirements.txt` y README paso a paso | este archivo y `requirements.txt` (versiones fijas, probadas desde un clon limpio) |
| Modelos entrenados | `models/modelo.pkl`, `models/vectorizador.pkl` |

## Contrato entre módulos

`ChatbotUPQ.responder(texto, contexto=None, carrera=None, textos_usuario=None) -> dict` con: `intencion`, `confianza`, `respuesta`, `fuente`,
`es_fallback`, `top3`, `origen` (`guardrail` | `conversacion` | `cache` | `modelo` | `modelo+fragmento` | `fallback`), `nivel` (`respuesta` |
`aclaracion` | `fallback`), `fragmento` (con la `intencion` del fragmento), `herramienta`, `sugerencias`, `contexto_usado`,
`fallback_tema` (la intención del fallback por tema, o `None`), `carrera_usada` (el alias de la carrera de la conversación
con que se buscó, o `None`), `botones` (solo en la conversación corta: `[{"etiqueta", "pregunta"}]` o
`[{"etiqueta", "intencion"}]`), `conversacion` (el grupo de la conversación corta, o `None`) y `latencia_ms`. `carrera` es la última carrera que nombró el usuario: solo se usa si la
pregunta no nombra otra y la intención es `oferta_educativa` o `estadias` ("y sus estadías" después de "de qué trata
meca"); la respuesta empieza con "Sobre <carrera>:". `textos_usuario` (lo que el usuario ya escribió) solo evita repetir preguntas en los botones de la conversación corta.

| Módulo | Función pública |
|---|---|
| `preprocesamiento` | `limpiar_texto(texto) -> str` |
| `router` | `predecir(texto_limpio) -> {"intencion", "confianza", "top3"}` |
| `guardrails` | `validar_entrada(texto) -> (ok, texto, motivo)` · `validar_salida(respuesta) -> bool` |
| `recuperador` | `buscar(texto, intencion, k=1, carrera=None) -> list[Fragmento]` · `carreras_pedidas(texto) -> set[str]` |
| `cache` | `Cache.get(clave)` · `Cache.set(clave, valor)` |
| `herramientas` | `ejecutar(nombre, **args) -> str` |
| `registro` | `registrar(evento: dict)` (sin datos personales) |

Si el contrato cambia, lo modifica el dueño del módulo y avisa por chat antes de subirlo.

## Reparto de trabajo

Cada quien trabajó contra el contrato de arriba y los cambios se integraron por Pull Request. Baz y Fernanda
construyeron la primera versión; después el equipo creció a cinco y el pulido final se dividió en tres listas más un cierre, cada
una dueña de sus archivos:

| Lista | Responsable | Qué hizo |
|---|---|---|
| A · Modelo y corpus | Yael | Reforzó las intenciones débiles y los huecos encontrados por usuarios (corpus de 390 a 627 frases), separación 80/20 y documentación paso a paso del notebook, reentrenamiento del modelo; prueba con 67 consultas del registro, corrección de las preguntas de materias sin cuatrimestre y guardrail de otro idioma |
| B · Respuestas y datos oficiales | André | Guardrails contra más variantes de inyección, cambio de rol y groserías; alias de carreras y filtro por sigla y cuatrimestre en el recuperador; fragmentos nuevos (qué es el SII, qué significa NC, países y universidades de movilidad, información general de la UPQ, idiomas en el directorio de Lengua Extranjera); mensajes de fallback, aclaración y guardrail con un siguiente paso; vigencias aclaradas; precios oficiales del SII y las 6 rutas de transporte |
| C · Interfaz, integración y entrega | Isabella | `app.py` solo con interfaz (la lógica de sugerencias pasó a `src/`), script `revisar_registro.py`, pulido del chat (mensajes vacíos, textos largos, botones cortados, memoria corta con texto sin sentido), instalación verificada en Windows y Linux, README final y guion de la defensa |
| Cierre · Integración final | Baz | Recuperador que reconoce carreras por nombre ("plan de manufactura") y separa las estadías generales de las de cada carrera; foco en la barra y quitar los votos; `st.iframe` en lugar de `components.html`; recalibración de umbrales con el corpus final; notebook re-ejecutado; docstrings faltantes; guardrail de pagos y trámites ajenos (luz, agua, predial, tenencia); limpieza final (código sin uso, pruebas reacomodadas, imágenes sin usar y capturas nuevas) |

### Baz: datos, modelo, evaluación y seguridad
| Entregable | Archivos |
|---|---|
| Preprocesamiento | `src/preprocesamiento.py` |
| Entrenamiento y comparativa de 5 modelos con validación cruzada, F1 macro, matrices y análisis de errores | `src/entrenamiento.py`, `notebooks/ciclo_de_vida_modelo.ipynb` |
| Router y umbrales calibrados | `src/router.py`, `scripts/calibrar_umbrales.py`, `models/*` |
| Guardrails de entrada y salida | `src/guardrails.py` |
| Registro sin datos personales | `src/registro.py` |
| Corpus bloque A, saludo, despedida, agradecimiento, fragmentos oficiales e inventario de fuentes | `data/intenciones/corpus_baz.csv`, `data/fragmentos/`, `docs/INVENTARIO_FUENTES.md` |
| Unión del corpus y conjuntos de prueba | `scripts/unir_corpus.py`, `scripts/evaluar_prueba.py`, `data/fuera_de_alcance.csv`, `data/prueba_adversarial.csv`, `data/prueba_estres.csv` |
| Pruebas | `tests/test_preprocesamiento.py`, `test_entrenamiento.py`, `test_guardrails.py`, `test_registro.py`, `test_unir_corpus.py` |

### Fernanda: producto, recuperación e interfaz
| Entregable | Archivos |
|---|---|
| Orquestador (flujo completo y 3 niveles de fallback) | `src/chatbot.py` |
| Interfaz de chat, preguntas sugeridas y modo oscuro | `app.py`, `assets/`, `.streamlit/config.toml` |
| Recuperador de fragmentos TF-IDF dentro de la intención | `src/recuperador.py` |
| Herramientas deterministas (calendario, contacto, enlaces oficiales) | `src/herramientas.py`, `data/herramientas/` |
| Caché LRU de respuestas | `src/cache.py` |
| Configuración del asistente (personalidad y mensajes) | `config/asistente.json` |
| Corpus bloque B | `data/intenciones/corpus_fernanda.csv` |
| Pruebas del orquestador, caché, herramientas y recuperador | `tests/test_chatbot.py`, `test_cache.py`, `test_herramientas.py`, `test_recuperador.py` |
| Instalación y ejecución verificadas desde cero | `README.md` (sección de instalación) |

En la defensa, **cada quien explica también la parte de los demás**.

## Intenciones

**Bloque A (Baz):** `admision`, `oferta_educativa`, `costos_pagos`, `becas`, `calendario_escolar`,
`reinscripcion`, `estadias`, `orientacion_vocacional`, más `saludo`, `despedida`, `agradecimiento`.

**Bloque B (Fernanda):** `servicio_social`, `titulacion`, `ingles_idiomas`, `movilidad_intercambio`,
`servicios_escolares`, `ubicacion_transporte`, `contacto_horarios`, `biblioteca_actividades`.

Entre 22 y 112 variantes por intención, con estilos distintos: formal, coloquial, con y sin acentos, con faltas
comunes. Toda intención lleva `fuente` oficial; no se inventan costos ni fechas.

## Flujo de Git

- `main` recibe cambios por Pull Request (Squash and merge o merge commit); no se exige aprobación y cada quien mergea lo suyo.
- Una rama por tema con el formato `nombre/tema` (por ejemplo `isa/pulir-chat`); PRs pequeños con descripción de qué
  cambia y cómo se probó, y `python -m pytest` en verde antes de abrirlos.
- `git pull` de `main` antes de empezar cada sesión.
- Cada quien edita únicamente sus archivos (tablas de arriba).

## Convención de commits

`[Tipo] Descripción en español, en presente`

| Prefijo | Uso |
|---|---|
| `[New]` | Funcionalidad nueva |
| `[Update]` | Mejora de algo existente |
| `[Fix]` | Corrección de errores |
| `[Data]` | Cambios al corpus |
| `[Refactor]` | Reestructura sin cambiar comportamiento |
| `[Docs]` | README, docstrings, notebook |
| `[Test]` | Pruebas |
| `[Chore]` | Configuración y dependencias |

Ejemplos: `[Data] Agrega 25 variantes de la intención becas` · `[New] Agrega guardrails de entrada`
