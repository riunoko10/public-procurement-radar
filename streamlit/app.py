"""Interfaz web del radar: chat con el agente y los contratos que sustentan cada respuesta.

Uso (desde la raíz del repositorio):
    uv run streamlit run streamlit/app.py

La carpeta streamlit/ no lleva __init__.py a propósito: si fuera un paquete, taparía al
paquete `streamlit` real al importarlo desde la raíz.

Requiere OPENAI_API_KEY en el entorno o en .env; el modelo sale de OPENIA_LLM_MODEL. El grafo se
lee de datos/grafo/radar o, si no existe, de la copia versionada datos/grafo/radar.rl (otra ruta con
la variable RADAR_GRAFO).
"""

import os
import sys
import uuid
from pathlib import Path

# Streamlit lanza el script por ruta: la raíz del repositorio va al path y es el directorio de
# trabajo (las rutas del proyecto, como .env y datos/, son relativas a ella).
RAIZ = Path(__file__).resolve().parent.parent
# La carpeta de este script va al path para importar vistas.py (sin __init__.py, ver arriba).
for ruta in (RAIZ, Path(__file__).resolve().parent):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))
os.chdir(RAIZ)

import streamlit as st  # noqa: E402

import vistas  # noqa: E402
from agente import agente as radar  # noqa: E402
from agente import catalogo  # noqa: E402
from grafo import visualizar  # noqa: E402
from grafo.lector import LectorGrafo  # noqa: E402

# Ejemplos en inglés: el jurado del hackathon habla inglés; el agente responde en el idioma de la pregunta.
EJEMPLOS = [
    "Who does GPR Constructora bid alongside?",
    "Do the contractors of Nocaima have links to each other?",
    "Did SENA Cundinamarca split purchases with one supplier?",
    "Which agencies depend most on a single supplier?",
    "Find contracts similar to CO1.PCCNTR.8124472 and who received them",
    "What signals does the radar look for?",
]


RUTA_GRAFO = os.environ.get("RADAR_GRAFO", str(radar.RUTA_GRAFO))


@st.cache_resource(show_spinner="Opening the graph…")
def recursos(ruta: str):
    """Un lector y un agente para todas las sesiones; cada sesión tiene su propio hilo de conversación."""
    modelo = radar.modelo_openai()
    lector = LectorGrafo(ruta)
    lector.abrir()
    return lector, radar.crear_agente(modelo, lector=lector)


def nueva_conversacion() -> None:
    st.session_state.hilo = uuid.uuid4().hex
    st.session_state.mensajes = []


@st.cache_resource
def vistas_por_skill() -> dict[str, dict]:
    """Vista de cada skill (agente/skills/*/vista.toml), por nombre de skill."""
    return {s.nombre: s.vista for s in catalogo.cargar().values()}


@st.cache_data(show_spinner="Drawing the connections…", max_entries=30)
def html_conexiones(senal: str, ficha: dict) -> str:
    """Subgrafo del patrón de una ficha (grafo/visualizar.py::SUBGRAFOS), solo al pedirlo: ~4 MB de HTML."""
    lector, _ = recursos(RUTA_GRAFO)
    return visualizar.html(lector.ejecutar(visualizar.SUBGRAFOS[senal], ficha), "500px")


def mostrar_evidencia(evidencia: list[dict], n_mensaje: int) -> None:
    for j, llamada in enumerate(evidencia):
        vistas.mostrar(llamada, vistas_por_skill(), clave=f"{n_mensaje}-{j}", conexiones=html_conexiones)


def mostrar_mensaje(mensaje: dict, n_mensaje: int) -> None:
    with st.chat_message(mensaje["rol"]):
        st.markdown(mensaje["texto"])
        if mensaje.get("evidencia"):
            mostrar_evidencia(mensaje["evidencia"], n_mensaje)


st.set_page_config(page_title="Public Procurement Radar", page_icon="🔎", layout="wide")
if "hilo" not in st.session_state:
    nueva_conversacion()

with st.sidebar:
    st.title("Public Procurement Radar")
    st.caption("SECOP II · Cundinamarca, Colombia · contracts signed in 2025 · companies only")
    st.button("New conversation", on_click=nueva_conversacion, width="stretch")
    st.subheader("Examples")
    ejemplo = next((e for e in EJEMPLOS if st.button(e, width="stretch")), None)
    st.divider()
    st.caption("The radar shows signals to review, never accusations. "
               "Every contract links to its original record in SECOP.")
    st.caption("Ask in English or Spanish. Agency names and contract descriptions are shown "
               "as recorded in SECOP, in Spanish.")

try:
    _, agente = recursos(RUTA_GRAFO)
except (RuntimeError, FileNotFoundError) as e:
    st.error(str(e))
    st.stop()

st.sidebar.caption(f"Model: {radar.nombre_modelo()}")

for n, mensaje in enumerate(st.session_state.mensajes):
    mostrar_mensaje(mensaje, n)

pregunta = st.chat_input("Ask about public contracting in Cundinamarca") or ejemplo
if pregunta:
    usuario = {"rol": "user", "texto": pregunta}
    st.session_state.mensajes.append(usuario)
    mostrar_mensaje(usuario, len(st.session_state.mensajes) - 1)
    with st.chat_message("assistant"):
        with st.spinner("Querying the graph…"):
            try:
                r = radar.responder(agente, pregunta, st.session_state.hilo)
                respuesta = {"rol": "assistant", "texto": r.texto, "evidencia": r.evidencia}
            except Exception as e:  # error del modelo o de red: se muestra sin romper la sesión
                respuesta = {"rol": "assistant", "texto": f"I could not answer: {type(e).__name__}. Please try again."}
        st.markdown(respuesta["texto"])
        if respuesta.get("evidencia"):
            mostrar_evidencia(respuesta["evidencia"], len(st.session_state.mensajes))
    st.session_state.mensajes.append(respuesta)
