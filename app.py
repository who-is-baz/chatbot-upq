"""Interfaz de chat del Asistente UPQ (Streamlit). La lógica vive en src/chatbot.py."""
import base64
import html
import json
import re
from pathlib import Path

import streamlit as st

from src.chatbot import NIVEL_ACLARACION, NIVEL_FALLBACK, ChatbotUPQ
from src.recuperador import carreras_pedidas
from src.sugeridas import siguiente_tanda

RAIZ = Path(__file__).resolve().parent
LOGO = RAIZ / "assets" / "img" / "institucion" / "logo_upq.svg"
# Redes oficiales de la UPQ: (nombre, enlace, ícono de Font Awesome Free en assets/img/redes/).
REDES = [
    ("Facebook", "https://www.facebook.com/UPQoficial", "facebook-f"),
    ("X", "https://x.com/UPQoficial", "x-twitter"),
    ("Instagram", "https://www.instagram.com/soyupq", "instagram"),
    ("TikTok", "https://www.tiktok.com/@upqoficial", "tiktok"),
    ("LinkedIn", "https://www.linkedin.com/school/upq", "linkedin-in"),
]
AVISO = ("Proyecto escolar de Fundamentos de IA. No es un canal oficial de la UPQ; "
         "verifica la información en www.upq.mx.")
# Enlaces oficiales, iguales a los del pie de página de upq.mx.
ENLACES_PIE = {
    "Institución": [("Historia", "https://www.upq.mx/Institucion/Historia/"),
                    ("Filosofía", "https://www.upq.mx/Institucion/Filosofia/"),
                    ("Ubicación", "https://www.upq.mx/Institucion/Ubicacion/"),
                    ("Directorio", "https://www.upq.mx/Institucion/Directorio/")],
    "Comunidad": [("Servicios Estudiantiles", "https://www.upq.mx/ServiciosEstudiantiles/"),
                  ("Información Pública", "https://www.upq.mx/InformacionPublica/")],
}
# Tarjetas de temas de la pantalla de inicio: (intención, ícono, nombre corto, descripción). El menú "Temas"
# de la barra usa otra lista, "catalogo_temas" de config/asistente.json, con preguntas por subtema.
# Nombre corto None = se usa bot.etiqueta(intención). Cada descripción resume lo que dice la respuesta
# de bot.responder_intencion(intención, "") para ese tema; si cambia la respuesta, revisa la descripción.
TEMAS = [
    ("admision", ":material/how_to_reg:", None, "Pre-registro, pago, documentos y exámenes de ingreso."),
    ("oferta_educativa", ":material/school:", "Carreras", "Las 7 carreras, las 3 maestrías y sus modalidades."),
    ("becas", ":material/workspace_premium:", None, "Exenciones de pago y beca por proyecto, de hasta el 100%."),
    ("servicios_escolares", ":material/description:", None, "Constancias, kárdex y reposición de credencial."),
    ("costos_pagos", ":material/payments:", None, "Cuotas en UMA y cómo pagar con la referencia del SII."),
    ("ubicacion_transporte", ":material/directions_bus:", "Transporte",
     "Dónde está la UPQ y sus 6 rutas de transporte escolar."),
]

st.set_page_config(page_title="Asistente UPQ", page_icon=str(LOGO), layout="wide")
st.markdown(f"<style>{(RAIZ / 'assets' / 'estilos.css').read_text(encoding='utf-8')}</style>",
            unsafe_allow_html=True)
# El modo oscuro se carga después de los estilos normales para que los sobrescriba.
if st.session_state.get("modo_oscuro"):
    st.markdown(f"<style>{(RAIZ / 'assets' / 'estilos_oscuro.css').read_text(encoding='utf-8')}</style>",
                unsafe_allow_html=True)
# Tamaño del texto (accesibilidad). El control vive en "Ajustes"; el estilo va aquí, fuera del menú,
# para que se aplique aunque el menú esté cerrado.
escala = {"A−": 90, "A": 100, "A+": 118}.get(st.session_state.get("tamano_texto") or "A", 100)
st.markdown(f"<style>html {{ font-size: {escala}%; }}</style>", unsafe_allow_html=True)


def iconos_redes() -> str:
    """Enlaces a las redes con su ícono SVG en línea (el color lo toma del CSS)."""
    enlaces = []
    for nombre, url, icono in REDES:
        svg = (RAIZ / "assets" / "img" / "redes" / f"{icono}.svg").read_text(encoding="utf-8")
        svg = svg.replace("<svg ", '<svg fill="currentColor" aria-hidden="true" ', 1)
        enlaces.append(f'<a href="{url}" target="_blank" rel="noopener" title="{nombre}" '
                       f'aria-label="{nombre} de la UPQ">{svg}</a>')
    return "".join(enlaces)


def contacto_upq() -> str:
    """Datos de contacto, enlaces oficiales y redes de la UPQ (contenido del menú "Contacto")."""
    secciones = "".join(
        f"<h5>{titulo}</h5><ul>"
        + "".join(f'<li><a href="{url}" target="_blank" rel="noopener">{texto}</a></li>' for texto, url in enlaces)
        + "</ul>"
        for titulo, enlaces in ENLACES_PIE.items()
    )
    return f"""<div class="upq-contacto">
<p>Carretera Estatal 420 SN, El Marqués, Querétaro, CP 76240</p>
<p>Tel. 442 101 9000 · comunicacion@upq.mx</p>
{secciones}
<h5>Redes sociales</h5><div class="upq-contacto-redes">{iconos_redes()}</div>
</div>"""


@st.cache_resource
def cargar_bot() -> ChatbotUPQ:
    """Un solo chatbot (modelo, fragmentos y caché) compartido por todas las sesiones."""
    return ChatbotUPQ()


bot = cargar_bot()

estado = st.session_state
estado.setdefault("mensajes", [])     # [{"rol", "texto", "resultado"}]
estado.setdefault("pendiente", None)  # pregunta o intención por responder en este ciclo
# Memoria corta: intención de la última respuesta. Vive en la sesión de cada usuario, no en el bot
# (el bot es compartido por todas las sesiones con st.cache_resource).
estado.setdefault("ultima_intencion", None)
# Última carrera que nombró el usuario (alias principal, p. ej. "meca"), para "y sus estadías" o "y en tercero".
estado.setdefault("ultima_carrera", None)
estado.setdefault("sugerencia", None)    # pregunta relacionada que se muestra en gris en la barra
estado.setdefault("mascota", "polo")      # mascota que da la cara: "polo" o "poli"
# Preguntas sugeridas: 5 a la vez; "Otras preguntas" no repite hasta haber mostrado todas.
if "sugeridas" not in estado:
    estado.sugeridas, estado.sugeridas_vistas = siguiente_tanda(bot.config["preguntas_sugeridas"], [])


def tema_elegido(intencion: str) -> None:
    """Tarjeta de tema del inicio: responde la intención directo, igual que los botones del "¿Quisiste decir…?"."""
    estado.pendiente = {"intencion": intencion, "texto": ""}


logo_b64 = base64.b64encode(LOGO.read_bytes()).decode()

# ---------------------------------------------------------------- barra superior
with st.container(key="barra", horizontal=True, vertical_alignment="center", gap="small"):
    st.markdown(f'<div class="upq-marca"><img src="data:image/svg+xml;base64,{logo_b64}" alt="Logo UPQ">'
                '<span>Asistente UPQ</span></div>', unsafe_allow_html=True, width="content")
    if st.button("Nueva conversación", key="nueva_conversacion", icon=":material/add:", type="tertiary",
                 help="Borra la conversación y vuelve al inicio"):
        estado.mensajes, estado.pendiente, estado.ultima_intencion = [], None, None
        estado.ultima_carrera, estado.sugerencia = None, None
        st.rerun()
    with st.popover("Temas", icon=":material/category:", type="tertiary", key="menu_temas"):
        # Cada tema se despliega en subtemas con preguntas que el bot responde directo y en su tema
        # (lo comprueba tests/test_catalogo_temas.py). Al tocar una, se manda al chat como si se escribiera.
        for t, tema in enumerate(bot.config["catalogo_temas"]):
            with st.expander(tema["tema"], icon=tema["icono"]):
                for s, (subtema, preguntas) in enumerate(tema["subtemas"].items()):
                    st.caption(subtema)
                    for p, pregunta in enumerate(preguntas):
                        if st.button(pregunta, key=f"menu_tema_{t}_{s}_{p}", width="stretch"):
                            estado.pendiente = {"texto": pregunta}
    with st.popover("Contacto", icon=":material/call:", type="tertiary", key="menu_contacto"):
        st.markdown(contacto_upq(), unsafe_allow_html=True, anchors=False)
    with st.popover("Ajustes", icon=":material/settings:", type="tertiary", key="menu_ajustes"):
        mascotas = bot.config["mascotas"]
        elegida = st.segmented_control("Mascota", list(mascotas), default=estado.mascota, key="selector_mascota",
                                       format_func=lambda m: mascotas[m]["nombre"],
                                       help="Elige quién te atiende. Cambia el avatar sin borrar la conversación.")
        estado.mascota = elegida or estado.mascota
        st.segmented_control("Tamaño del texto", ["A−", "A", "A+"], default="A", key="tamano_texto",
                             help="Accesibilidad: reduce o aumenta el texto de la página.")
        st.toggle("Modo oscuro", key="modo_oscuro")
        st.toggle("Modo técnico", key="modo_tecnico",
                  help="Muestra en cada respuesta la intención, la confianza, el top-3, el origen y la latencia.")
        if estado.get("modo_tecnico"):
            cache = bot.cache
            st.caption(f"Caché: {cache.aciertos} aciertos de {cache.aciertos + cache.fallos} consultas · "
                       f"{len(cache)}/{cache.capacidad} guardadas")

with st.container(key="aviso"):
    st.markdown(f":material/info: {AVISO}")
st.caption("Respondo con información tomada de fuentes oficiales de la Universidad Politécnica de Querétaro. "
           "No proceses datos personales: no escribas tu matrícula, CURP ni teléfono.")

mascota = bot.config["mascotas"][estado.mascota]
AVATARES = {"assistant": str(RAIZ / mascota["avatar"]), "user": ":material/person:"}


# ---------------------------------------------------------------- render
def enlaces_fuente(fuente: str) -> list[tuple[str | None, str]]:
    """Convierte "url | nombre; url | nombre" en [(url, nombre), ...]."""
    partes = re.split(r"(https?://\S+)", fuente)
    if len(partes) == 1:
        return [(None, fuente.strip())]
    enlaces = []
    for i in range(1, len(partes), 2):
        url = partes[i]
        nombre = partes[i + 1].strip(" |;") if i + 1 < len(partes) else ""
        enlaces.append((url, nombre or url.split("/")[2]))
    return enlaces


def html_fuente(fuente: str, vigencia: str = "") -> str:
    """HTML de la línea "Fuente oficial" con un enlace por fuente y, si la hay, su vigencia."""
    enlaces = " · ".join(
        f'<a href="{html.escape(url)}" target="_blank" rel="noopener">{html.escape(nombre)}</a>' if url
        else html.escape(nombre)
        for url, nombre in enlaces_fuente(fuente)
    )
    extra = f'<span class="upq-vigencia">Vigencia: {html.escape(vigencia)}</span>' if vigencia else ""
    return f'<div class="upq-fuente"><strong>Fuente oficial:</strong> {enlaces}{extra}</div>'


@st.dialog("Imagen oficial", width="large")
def ver_imagen(ruta: str, titulo: str) -> None:
    """Muestra la imagen de una respuesta completa, en un diálogo encima del chat."""
    st.image(ruta, caption=titulo, use_container_width=True)


def mostrar_respuesta(idx: int, msg: dict) -> None:
    """Dibuja una respuesta del asistente: texto, imagen, fuente y botones ("¿Quisiste decir…?" o del tema)."""
    r = msg["resultado"]
    st.markdown(msg["texto"])
    f = r["fragmento"]
    if f and f["imagen"] and (RAIZ / f["imagen"]).exists():
        st.image(str(RAIZ / f["imagen"]), caption=f["titulo"])
        if st.button("🔍 Ver en grande", key=f"ampliar_{idx}"):
            ver_imagen(str(RAIZ / f["imagen"]), f["titulo"])
    # Los saludos, despedidas y agradecimientos tienen fuente "interno": no se muestra como fuente oficial.
    if r["fuente"] and "http" in r["fuente"]:
        st.markdown(html_fuente(r["fuente"], f["vigencia"] if f else ""), unsafe_allow_html=True)

    if r["nivel"] == NIVEL_ACLARACION:
        columnas = st.columns(len(r["sugerencias"]))
        for col, intencion in zip(columnas, r["sugerencias"]):
            if col.button(bot.etiqueta(intencion), key=f"aclara_{idx}_{intencion}"):
                estado.pendiente = {"intencion": intencion, "texto": msg.get("pregunta", "")}
    elif r["nivel"] == NIVEL_FALLBACK and r["sugerencias"]:
        # Fallback por tema: un botón con lo general del tema. Va sin el texto de la pregunta, porque ese dato
        # exacto no está; así responde la información general de la intención y no un fragmento al azar.
        columnas = st.columns(len(r["sugerencias"]))
        for col, intencion in zip(columnas, r["sugerencias"]):
            if col.button(f"Ver lo que sé de {bot.tema(intencion)}", key=f"aclara_tema_{idx}_{intencion}"):
                estado.pendiente = {"intencion": intencion, "texto": ""}
    elif r["botones"]:
        # Conversación corta ("ok", "no entendí", "cuéntame más"): preguntas sugeridas o volver al tema anterior.
        with st.container(key=f"botones_{idx}", horizontal=True, gap="small"):
            for i, boton in enumerate(r["botones"]):
                if st.button(boton["etiqueta"], key=f"conversacion_{idx}_{i}"):
                    estado.pendiente = ({"texto": boton["pregunta"]} if "pregunta" in boton
                                        else {"intencion": boton["intencion"], "texto": ""})

    if estado.get("modo_tecnico"):
        mostrar_tecnico(r)


def mostrar_tecnico(r: dict) -> None:
    """Modo técnico: cómo se decidió la respuesta (confianza, origen, latencia, intención, top-3 y detalles)."""
    with st.expander("Detalle técnico", icon=":material/analytics:"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Confianza", f"{r['confianza']:.2f}")
        c2.metric("Origen", r["origen"])
        c3.metric("Latencia", f"{r['latencia_ms']} ms")
        st.markdown(f"**Intención:** `{r['intencion']}` · **Nivel:** `{r['nivel']}` · "
                    f"**Umbrales:** alto {bot.umbral_alto}, bajo {bot.umbral_bajo}")
        if r["top3"]:
            st.markdown("**Top-3:** " + " · ".join(f"`{i}` {p:.2f}" for i, p in r["top3"]))
        if r["fragmento"]:
            f = r["fragmento"]
            st.markdown(f"**Fragmento:** {f['id']} — {f['titulo']} (similitud {f['similitud']:.2f})")
        if r.get("herramienta"):
            st.markdown(f"**Herramienta:** `{r['herramienta']}`")
        if r.get("contexto_usado"):
            st.markdown("**Memoria corta:** se respondió con el tema de la pregunta anterior.")
        if r.get("fallback_tema"):
            st.markdown(f"**Fallback por tema:** `{r['fallback_tema']}`")
        if r.get("motivo"):
            st.markdown(f"**Motivo del guardrail:** `{r['motivo']}`")


# ---------------------------------------------------------------- inicio (conversación vacía)
if not estado.mensajes:
    with st.container(key="inicio"):
        izquierda, derecha = st.columns([5, 7], gap="large", vertical_alignment="center")
        with izquierda:
            with st.container(key="globo"):
                # El sonido de la mascota va solo en la bienvenida, nunca en las respuestas con información oficial.
                st.markdown(bot.config["bienvenida_mascota"].format(nombre=mascota["nombre"],
                                                                    sonido=mascota["sonido"]))
            with st.container(key=f"mascota_{estado.mascota}"):
                # Solo el avatar redondo de la mascota elegida, a su tamaño real (160 px) para que no se pixele.
                st.image(str(RAIZ / mascota["avatar"]), width="content",
                         alt=f"{mascota['nombre']}, mascota de la UPQ")
        with derecha:
            st.markdown('<h1 class="upq-titulo">Asistente <span>UPQ</span></h1>'
                        '<p class="upq-lema">Información oficial de la Universidad Politécnica de Querétaro, '
                        'a una pregunta de distancia.</p>'
                        '<p class="upq-etiqueta">Explora por tema</p>', unsafe_allow_html=True, anchors=False)
            # Rejilla de 3x2 (2 columnas en celular); el acomodo lo hace el CSS de .st-key-tarjetas.
            with st.container(key="tarjetas", horizontal=True):
                for intencion, icono, corto, descripcion in TEMAS:
                    nombre = corto or bot.etiqueta(intencion)
                    # Etiqueta en dos renglones: el nombre en negritas y la descripción debajo.
                    if st.button(f"**{nombre}**  \n{descripcion}", key=f"tema_{intencion}", icon=icono,
                                 width="stretch", wrap=True):
                        tema_elegido(intencion)
            with st.container(key="chips", horizontal=True, gap="small"):
                for i, pregunta in enumerate(estado.sugeridas):
                    if st.button(pregunta, key=f"sugerida_{i}"):
                        estado.pendiente = {"texto": pregunta}
                if st.button("Otras preguntas", key="otras_preguntas", icon=":material/refresh:", type="tertiary",
                             help="Muestra otras 5 preguntas sin repetir"):
                    estado.sugeridas, estado.sugeridas_vistas = siguiente_tanda(
                        bot.config["preguntas_sugeridas"], estado.sugeridas_vistas)
                    st.rerun()

# ---------------------------------------------------------------- conversación
with st.container(key="chat"):
    for idx, msg in enumerate(estado.mensajes):
        rol = "user" if msg["rol"] == "usuario" else "assistant"
        with st.chat_message(rol, avatar=AVATARES[rol]):
            if msg["rol"] == "usuario":
                st.markdown(msg["texto"])
            else:
                mostrar_respuesta(idx, msg)


# ---------------------------------------------------------------- entrada
placeholder = f"{estado.sugerencia}   (Tab para usarla)" if estado.sugerencia else "Escribe tu pregunta…"
if estado.mensajes:
    # Con conversación, la caja va abajo (Streamlit baja solo hasta la última respuesta).
    escrito = st.chat_input(placeholder)
else:
    # En el inicio va dentro de la página (el CSS la fija abajo): con la caja en la parte de abajo de
    # Streamlit la página se desplazaría sola hasta el final y taparía el título y las tarjetas.
    with st.container(key="entrada_inicio"):
        escrito = st.chat_input(placeholder)
# Tab copia la sugerencia a la barra cuando está vacía. Streamlit no lo trae: el script asigna el valor
# con el setter nativo del textarea y dispara "input" para que React lo registre.
st.iframe(f"""<script>
// mensajes: {len(estado.mensajes)} (cambia en cada respuesta para que el script vuelva a correr)
const doc = window.parent.document;
const win = window.parent;
window.parent.__upqSugerencia = {json.dumps(estado.sugerencia or "")};
const barra = doc.querySelector('[data-testid="stChatInput"] textarea');
if (barra && !barra.dataset.upqTab) {{
  barra.dataset.upqTab = "1";
  barra.addEventListener("keydown", (e) => {{
    const sugerencia = window.parent.__upqSugerencia;
    if (e.key !== "Tab" || e.shiftKey || barra.value || !sugerencia) return;
    e.preventDefault();
    const setter = Object.getOwnPropertyDescriptor(window.parent.HTMLTextAreaElement.prototype, "value").set;
    setter.call(barra, sugerencia);
    barra.dispatchEvent(new Event("input", {{ bubbles: true }}));
  }});
}}
// Después de cada respuesta el cursor regresa a la barra, salvo que el último clic fuera en un botón
// (aclaración, barra superior, modo oscuro). Clic o envío desde la barra lo vuelve a activar.
if (!win.__upqFocoListo) {{
  win.__upqFocoListo = true;
  doc.addEventListener("pointerdown", (e) => {{
    if (e.target.closest('[data-testid="stChatInput"]')) win.__upqSinFoco = false;
    else if (e.target.closest("button, label, input")) win.__upqSinFoco = true;
  }}, true);
}}
// Si llegó un mensaje nuevo (por ejemplo, una pregunta elegida en el menú "Temas"), se cierra el menú abierto
// para que no tape la respuesta.
if (win.__upqMensajes !== {len(estado.mensajes)}) {{
  win.__upqMensajes = {len(estado.mensajes)};
  if (doc.querySelector('[data-testid="stPopoverBody"]')) {{
    doc.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Escape", code: "Escape", keyCode: 27, bubbles: true }}));
  }}
}}
if (barra && !win.__upqSinFoco) setTimeout(() => barra.focus(), 50);
</script>""", height="content")
if escrito and escrito.strip():  # solo espacios = como si no escribiera nada
    estado.pendiente = {"texto": escrito}

if estado.pendiente:
    pendiente, estado.pendiente = estado.pendiente, None
    if "intencion" in pendiente:
        resultado = bot.responder_intencion(pendiente["intencion"], pendiente["texto"])
        estado.mensajes.append({"rol": "usuario", "texto": bot.etiqueta(pendiente["intencion"])})
    else:
        resultado = bot.responder(pendiente["texto"], contexto=estado.ultima_intencion, carrera=estado.ultima_carrera,
                                  textos_usuario=[m["texto"] for m in estado.mensajes if m["rol"] == "usuario"])
        estado.mensajes.append({"rol": "usuario", "texto": pendiente["texto"]})
        # Una carrera nombrada pasa a ser la de la conversación; si nombra dos o más, ya no hay una sola.
        carreras = carreras_pedidas(pendiente["texto"])
        if carreras:
            estado.ultima_carrera = next(iter(carreras)) if len(carreras) == 1 else None
    estado.mensajes.append({"rol": "asistente", "texto": resultado["respuesta"],
                            "resultado": resultado, "pregunta": pendiente["texto"]})
    if resultado["nivel"] == "respuesta" and resultado["origen"] in ("modelo", "modelo+fragmento", "cache"):
        # El tema es el del fragmento si lo hay: "y sus estadías" de meca da F042, de oferta_educativa, aunque
        # el router dijera estadias; así "y la de administración" sigue en carreras.
        estado.ultima_intencion = (resultado["fragmento"] or {}).get("intencion") or resultado["intencion"]
    textos_usuario = [m["texto"] for m in estado.mensajes if m["rol"] == "usuario"]
    if resultado["origen"] == "conversacion":
        # "ok" no cambia de tema: la sugerencia en gris sigue siendo la misma, salvo que la respuesta traiga una pregunta.
        preguntas = [b["pregunta"] for b in resultado["botones"] if "pregunta" in b]
        estado.sugerencia = preguntas[0] if preguntas else estado.sugerencia
    else:
        estado.sugerencia = bot.sugerencia_relacionada(textos_usuario, resultado["top3"])
    st.rerun()
