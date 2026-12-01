# Inventario de fuentes UPQ para el chatbot

Revisión del ZIP `DOCUMENTOS UPQ.zip` (190 archivos) del 25 de noviembre de 2026. Los PDF originales van en `docs/fuentes/`, que **no se commitea** (está en `.gitignore`). Al repo solo van los CSV y las imágenes optimizadas.

## 1. Qué se usó y para qué

| Intención | Documento | Vigencia |
|---|---|---|
| admision | Convocatoria UPQ (20 ene 2026, queretaro.gob.mx) | Ingreso sep-dic 2026 |
| admision | Resultados 2do proceso SD2026 · Resultados e Inscripción MA2026 | 2026 |
| admision, oferta_educativa | Convocatoria posgrado ene-abr 2027 (3 ago 2026) | Ingreso ene-abr 2027 |
| oferta_educativa | 7 planes de estudio (mapas curriculares 2024) | Desde sep 2024 |
| oferta_educativa | Fichas de carrera y posgrado de upq.mx | 2026 |
| oferta_educativa | Convocatoria UPQ 2026 · Actores del Programa Dual (PFD) | 2026 |
| calendario_escolar | Calendario Escolar SEP 2026-AGO 2027 | Ciclo 2026-2027 |
| reinscripcion, costos_pagos | Convocatoria Reinscripción SD2026 | sep-dic 2026 |
| reinscripcion | Reglamento de Estudios de PA y Licenciatura (POGEQ 22 nov 2013) | Vigente |
| becas | Lineamientos de becas y exención de pago (POGEQ 24 sep 2021) · Resultados Becas SD2026 | Vigente / 2026 |
| becas, movilidad_intercambio | Becas y convocatorias internacionales · Movilidad · Internacionalización · Convenios | 2025 |
| costos_pagos | Reactivar o liberar pagos 2026 · Facturación · UMA 2026 (INEGI) | 2026 |
| estadias | Planes 2024 · Página Estancias y Estadías · Manual SII estancias | ver contradicción 1 |
| estadias | Vinculación UPQ: Registro de Estancias y Estadías (documento entregado a estudiantes, sin URL pública) | Cuatrimestre may-ago 2026 |
| servicio_social | Reglamento (arts. 78-84) · Infografía Servicio Social · Preguntas frecuentes | Vigente |
| titulacion | Convocatoria de Titulación Licenciatura oct 2026 | oct 2026 |
| ingles_idiomas | Temario Inglés-Alemán SD2025 · Business English · Reubicación de inglés · Peace Corps | Precios 2025 |
| servicios_escolares | Kárdex-Comprobante de estudio · Reposición de credencial 2026 · Estacionamiento · Preguntas frecuentes | 2026 |
| ubicacion_transporte | Convocatoria transporte SD2026 · Rutas de transporte 2026 · Mapa de ubicación | 2026 |
| contacto_horarios | Directorio upq.mx · correos de las convocatorias · redes de los carteles 2026 | 2026 |
| biblioteca_actividades | Desarrollo Humano · Representativos · Catálogo de instalaciones | 2026 |
| contacto_horarios | DataMéxico (Secretaría de Economía), perfil de la UPQ: matrícula y egresados | Dato 2022 |
| contacto_horarios | Decreto de Creación (POGEQ 25 oct 2005) · Historia · Filosofía · Mascotas · Difusión de vacantes · Convocatorias PTC 2026 | — |

Los escaneados (preguntas frecuentes, servicio social, credencial, pagos, estacionamiento, dual, lineamientos de becas) se leyeron por OCR y se revisaron a mano contra la imagen.

## 2. Descartado

- **~55 leyes, códigos, constituciones y tratados** (IVA, ISR, Ley Federal del Trabajo, etc.): marco legal general, no responde preguntas de alumnos.
- **Protocolo sanitario 2021, comunicados COVID 2020, Periódico Oficial 18 y 19 mar 2020**: desactualizados.
- **Catálogo de ingresos 2021** (dos copias): sustituido por los montos en UMA de las convocatorias 2026, que coinciden con él (por ejemplo, admisión 15.93 UMA).
- **Finanzas, nómina, bienes muebles, condiciones de trabajo, minutas del comité de ética, SGC, estructura orgánica, consejos**: no sirven al chatbot.
- **Empresas y RSE** (Colabora con UPQ, ESR, CEMEFI, aliados, GTU): dirigido a empresas, no a alumnos.
- **UPQ en la Sierra 2024, credencialización de egresados 2023**: convocatorias vencidas.
- **Manual de Organización**: es un escaneo sin texto; no se usó.
- **Planes de estudio (7) a (11)**: no son planes, son 5 copias de la convocatoria de posgrado.
- **Tres archivos `.crdownload`**: descargas incompletas. Dos PDF sin estructura válida y una foto truncada. Hay que volver a bajarlos si importaban.

## 3. Contradicciones y datos dudosos (pendientes de decisión)

1. **Estancias vs. estadías.** La página `upq.mx/estancias-estadias` dice: Estancia 1 en 4.º (60 h), Estancia 2 en 7.º (120 h), Estadía en 10.º (600 h). Los planes 2024 dicen: estadía de TSU en 6.º y estadía de licenciatura en 10.º, ambas de 600 h, y las fichas de carrera dicen "2 estadías". Interpretación: la página web describe planes anteriores. El chatbot responde con el plan 2024 y avisa del esquema anterior.
2. **Inicio de enero 2027.** El calendario marca inicio de cuatrimestre el jueves 7 de enero, pero las reinscripciones ordinarias van hasta el 10 y las extemporáneas del 11 al 13. Se transcribió tal cual; conviene confirmarlo en Servicios Estudiantiles.
3. **Directorio.** Las extensiones de carrera usan nombres de programas que ya no se ofertan (Sistemas Computacionales, Redes y Telecomunicaciones, Negocios Internacionales, Administración y Gestión de PyMES).
4. **Modalidad mixta.** La convocatoria de admisión 2026 incluye mixta para 5 carreras (con Administración, Manufactura e ITIID); la de reinscripción solo lista mixta para Comercio y Mecatrónica, porque son las únicas con alumnos mixtos activos.
5. **TSU de ITIID.** La convocatoria lista TSU en Desarrollo de Software Multiplataforma; la reinscripción agrega Infraestructura de Redes Digitales y la ficha web menciona Entornos Virtuales y Negocios Digitales. En los fragmentos, F007 lista el de la convocatoria y F009 aclara que Infraestructura de Redes Digitales viene de la reinscripción.
6. **Becas por excelencia.** Los lineamientos 2021 subieron el promedio mínimo de 9.0 a 9.5 (transitorio segundo). Se usa 9.5.
7. **Dominios de correo.** Conviven `@upq.edu.mx` (la mayoría) y `@upq.mx` (por ejemplo `unidad.transparencia@upq.mx`).
8. **Errores del sitio** (no se copiaron): el perfil de egreso de Administración trae texto de otro programa (física, química, inglés A1) y la ficha de Manufactura Avanzada repite el mismo párrafo en los 3 ciclos.
9. **Salida vespertina del transporte.** F119 decía desde las 12:40; el documento "Rutas de transporte 2026" marca 12:30 en la ruta 5. Se usa 12:30.

## 4. Pendientes (no hay fuente en el ZIP)

- Convocatoria de **admisión 2027** (licenciatura).
- **Catálogo de ingresos 2026** (está en *La Sombra de Arteaga* del 14 nov 2025, No. 91; no se pudo descargar). Falta el costo de recursamiento; otros precios se tomaron del SII (sección 8).
- **Horarios** de biblioteca, de Servicios Estudiantiles y de caja (solo hay el de facturación, en F088). Las páginas de
  upq.mx (Directorio, Servicios Estudiantiles) se cargan con JavaScript y no se pudieron leer de forma automática el
  30-nov-2026; hay que copiarlas a mano desde el navegador.
- **Seguro facultativo:** ninguna fuente oficial leída lo describe. F004 solo pide la "captura del formulario del IMSS"
  al inscribirse. Un resultado de búsqueda de upq.mx/servicios-estudiantiles lo menciona, pero la página dio error 500
  y no se usó.
- **Cupo por carrera, promedio mínimo y temario del examen:** la convocatoria 2026 no los publica (F141 lo dice así). La
  guía de estudio que enlaza está en Dropbox, fuera de los dominios oficiales, y no se usó.
- **Psicología, enfermería o servicio médico, papelería**: no aparecen en ningún documento. Orientación Educativa (ext. 365) existe, pero no hay descripción de sus servicios.
- Que **el deporte sea obligatorio** en los primeros cuatrimestres: no aparece en planes ni reglamento. Solo se confirma que hay actividades co-curriculares por la tarde el primer año.
- **Precios vigentes** de los cursos de idiomas (los que hay son de sep-dic 2025).
- **TikTok:** el handle `@upqoficial` sale de los carteles 2026; falta confirmar el link exacto.

## 5. Valor de la UMA usado

INEGI: $117.31 diarios, vigente del 1 de febrero de 2026 al 31 de enero de 2027. Desde el 1 de febrero de 2027 cambian todos los montos en pesos; los montos en UMA no.

## 6. Nombres de intención

Se alinearon con el README: `ingles_idiomas`, `movilidad_intercambio` y `biblioteca_actividades`. Los fragmentos de modalidades van en `oferta_educativa` y los institucionales en `contacto_horarios`.

## 7. Fragmentos derivados de otros fragmentos

- **F130** (`servicios_escolares`, "Qué es el SII y qué se hace ahí"): resumen sin datos nuevos. Sale de los ids **F004, F086, F087, F091, F096, F097, F099, F114, F115, F119, F108 y F109**. El nombre "Sistema Integral de Información" viene de F086, la dirección sistemaintegral.upq.edu.mx de F001/F006 y el SII de egresados de F108/F109. Usa la fuente oficial de esos fragmentos (https://www.upq.mx/ServiciosEstudiantiles#/ y sus documentos). No repite el procedimiento de contraseñas (F116) ni de constancias (F114), que siguen en sus fragmentos.
- **F131** (`contacto_horarios`, "Qué es la UPQ"): resumen breve sin datos nuevos. Sale de los ids **F126** (decreto del 25 oct 2005, subsistema politécnico, acento automotriz, modelo aula-empresa y laboratorios), **F127** (misión y visión 2030) y **F128** (mascotas Polo y Poli y "Cardenales"). Cita las fuentes oficiales de esos fragmentos (upq.mx/Institucion/Historia, MarcoJuridico, Filosofia y Mascotas). Las respuestas de historia, misión, mascotas y directorio siguen en sus fragmentos.

## 8. Precios tomados del SII

- **F132 y F133** (`costos_pagos`): SII (sistemaintegral.upq.edu.mx), ventana "Solicitar Referencia Bancaria", capturas del 29-nov-2026. Se omitieron los servicios de pruebas de laboratorio. Esa lista no incluye constancia de estudios ni kárdex.
- **F134** (`costos_pagos`): SII, ventana "Solicitar Referencia Bancaria" de kárdex y constancia de estudios, captura del 29-nov-2026.
- **F115 y F088**: se agregaron el costo de la reposición de credencial y el plazo para pedir factura, tomados de las mismas ventanas del SII (29-nov-2026).

## 9. Rutas de transporte 2026

- **F135 a F140** (`ubicacion_transporte`): documento "Rutas de transporte 2026" (PDF de 6 páginas, una por ruta, fechado el 28-may-2026), proporcionado por el equipo. Las imágenes `assets/img/ubicacion/ruta_1.jpg` a `ruta_6.jpg` son esas páginas.
- Se corrigieron erratas evidentes: "Liz" (Luz), "Constitullentes", "Blud." e "ISSTE".
- Datos dudosos que se dejaron como vienen: en la ruta 4 (tarde) la parada 2 (12:42) tiene hora anterior a la parada 1 (12:43); en la ruta 6 (tarde) la parada 2 dice 13:37 entre las 12:35 y las 12:39.

## 10. Fragmentos de huecos de informes (diciembre 2026)

- **F141** (`admision`, promedio mínimo, cupo y guía de estudio): Convocatoria UPQ del 20-ene-2026 (PDF de
  queretaro.gob.mx, leído completo, 3 páginas). Dice lo que la convocatoria pide y que **no** fija promedio mínimo ni
  publica lugares por carrera. No da el temario del examen.
- **F142** (`oferta_educativa`, posgrados): la oferta oficial (convocatoria 2026, convocatoria de posgrado ene-abr 2027 y
  fichas de posgrado de upq.mx, ya usadas en F006, F007 y F079-F081) solo lista 3 maestrías. Por eso dice que en esa
  oferta no hay doctorado.
- **F143** (`oferta_educativa`, qué es el TSU y qué sigue): resumen sin datos nuevos. Sale de **F007** (lista de TSU de
  cada programa, que coincide con la tabla de la convocatoria) y **F008** (TSU al terminar el 6.º cuatrimestre con su
  estadía, estadía de licenciatura en el 10.º).
- **F144** (`contacto_horarios`, rectora): comunicado 001/2026 de la Secretaría de las Mujeres del Gobierno del Estado
  (queretaro.gob.mx, 19-ene-2026), que nombra a "la rectora de la Universidad Politécnica de Querétaro, Diana Pérez
  Mejía". El nombre completo, **Diana Yadira Pérez Mejía**, sale de la firma de la Rectora en la Cuenta Pública 2025
  del estado (formato de flujo de fondos de la UPQ, PDF de cuentapublica2025.queretaro.gob.mx, leído completo). La
  procedencia va solo en la columna fuente, no en el texto: si el texto decía "Gobierno del Estado", "la UPQ es del
  gobierno" se respondía con la rectora en vez de F131. La extensión de Rectoría (101) viene de F120. El Directorio de
  upq.mx no se pudo leer para confirmarlo.
- **F111:** el título cambió de "Cursos sabatinos…" a "Cursos o clases sabatinas…" porque, al agregar F141-F144, cambian
  los pesos del recuperador y "hay clases de inglés" se quedaba en 0.099 de similitud, debajo del umbral de 0.10.

## 11. Estancias y estadías y matrícula (diciembre 2026)

- **F145 a F149** (`estadias`): documento **"Vinculación UPQ: Registro de Estancias y Estadías"** (mayo-agosto 2026),
  **entregado a estudiantes; no tiene URL pública**. El equipo lo transcribió y los fragmentos usan solo esa
  transcripción. La columna fuente cita https://www.upq.mx/Vinculacion#/ (la página del área) y el nombre del
  documento. Vigencia: "Proceso del cuatrimestre mayo-agosto 2026; las fechas cambian cada cuatrimestre: confírmalas
  con tu coordinador". No se copiaron fechas concretas.
  - F145: pasos de registro (SII, pre-registro, buscar empresa, manual de usuario).
  - F146: registro de una empresa propia (Registro de Empresas, documentos de persona moral o física, régimen fiscal,
    instituciones públicas).
  - F147: carta de presentación (correo o formulario; solo con reinscripción vigente).
  - F148: coordinadores de estancias y estadías de los 7 programas, en **un solo fragmento general**. Con los alias
    de carrera entre paréntesis en el título, el filtro de carreras del recuperador lo escondía de "quién es el
    coordinador de estadías" (sin carrera) y "coordinador de estadías de mecatrónica" se iba a las estadías del plan
    (F042). Los nombres de programa vienen como en el documento (algunos son nombres anteriores, ver contradicción 3).
    El correo de Mecatrónica viene con `@upq.mx` (`arturo.hernandez@upq.mx`) y se dejó así (ver contradicción 7).
  - F149: etapas del cuatrimestre en orden (F01, asesor, F02, encuesta, carta de liberación, reporte final).
- **F150** (`contacto_horarios`, cuántos alumnos tiene la UPQ): DataMéxico, Secretaría de Economía
  (https://www.economia.gob.mx/datamexico/es/profile/institution/universidad-politecnica-de-queretaro), consultado el
  1-dic-2026: "En 2022, Universidad Politécnica De Querétaro tuvo 4,272 matriculados" y "En 2022, la institución tuvo
  742 egresados". Vigencia: "Dato 2022".
  En diciembre 2026 el texto pasó a "en 2022 … tuvo 4,272 estudiantes matriculados y ese año egresaron 742" y aclara
  que no es el total histórico, para no chocar con "unos 7,000 egresados" de F126.

## 12. Costos por carrera, modalidad y posgrado (diciembre 2026)

- **F085** (`costos_pagos`): se revisó la Convocatoria UPQ del 20-ene-2026 (PDF de queretaro.gob.mx, leído completo).
  Lista los 7 programas en modalidad presencial y 5 en mixta, y da **un solo costo** del proceso de admisión
  (15.93 UMA) para todos. Por eso F085 agrega: "El precio del proceso de admisión es el mismo en todas las carreras: la
  convocatoria 2026 no distingue por carrera ni por modalidad", y su fuente suma esa convocatoria. La afirmación se
  limita a la admisión: la convocatoria de reinscripción (inscripción y reinscripción, 45 UMA) está en upq.mx, que no se
  pudo leer de forma automática, así que no se afirmó nada nuevo sobre ella.
- **F151** (`costos_pagos`, costos de la maestría): no hay fuente nueva. Repite los montos de la convocatoria de
  admisión a posgrado ene-abr 2027 que ya transcribe **F006** (admisión 23.14 UMA; inscripción 137.20, 123.48, 116.62 y
  82.32 UMA según el tipo de aspirante), con su equivalente en pesos con la UMA 2026, y remite a posgrado@upq.edu.mx
  (ext. 330) para los pagos de los cuatrimestres siguientes. Esa transcripción no trae una "colegiatura" por
  cuatrimestre y el PDF original (upq.mx) no se pudo volver a leer, así que no se inventó ninguno.
