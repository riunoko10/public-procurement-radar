"""Agente del radar con deepagents (LangChain) y modelo de OpenAI (`OPENIA_LLM_MODEL`).

Contexto en memoria, en dos capas:
- Conversación: checkpointer `InMemorySaver`; el historial vive por `thread_id` mientras dure el proceso.
- Dominio: `agente/memoria.md` se copia al sistema de archivos virtual del agente (`StateBackend`,
  en el estado del grafo, nada en disco) como `/memoria/AGENTS.md`, y `MemoryMiddleware` lo
  inyecta en el prompt de sistema.

Las herramientas de serie de deepagents (ls, read_file, write_file, ...) operan sobre ese sistema
de archivos virtual, nunca sobre el disco real. Las herramientas propias (`agente/herramientas.py`)
leen el grafo en solo lectura a través de un `LectorGrafo` (conexión en un hilo dedicado).

Skills: una por tipo de pregunta (`agente/skills/`, ver `agente/catalogo.py`), sembradas en
`/skills/<nombre>/SKILL.md`. Cada herramienta propia pertenece a una skill y `SkillsMiddleware` solo
se la muestra al modelo después de que lee ese `SKILL.md`.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from deepagents.backends.utils import create_file_data
from deepagents.middleware.skills import SkillsMiddleware
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from agente import catalogo
from agente.herramientas import NOMBRES, crear_herramientas
from grafo.configuracion import cargar as cargar_configuracion
from grafo.embeddings import clave_api
from grafo.lector import LectorGrafo, ruta_por_defecto

RUTA_GRAFO = ruta_por_defecto()
RUTA_MEMORIA = "/memoria/AGENTS.md"
ARCHIVO_MEMORIA = Path(__file__).resolve().parent / "memoria.md"

PROMPT_SISTEMA = (
    "Eres el agente del Radar de contratación pública: ayudas a revisar la contratación de "
    "Cundinamarca en el SECOP II. Responde siempre en el idioma de la última pregunta del usuario (inglés o "
    "español), aunque las skills, los datos y los resultados de las herramientas estén en español. Tu "
    "memoria describe el grafo, las señales "
    "y las reglas que debes seguir."
)


def nombre_modelo() -> str:
    """OPENIA_LLM_MODEL (entorno o .env); si falta, `modelo` de configuracion.toml [agente]."""
    return clave_api("OPENIA_LLM_MODEL") or cargar_configuracion()["agente"]["modelo"]


def modelo_openai(nombre: str | None = None) -> BaseChatModel:
    """Chat de OpenAI con OPENAI_API_KEY (entorno o .env, la misma de los embeddings). No la imprime."""
    clave = clave_api("OPENAI_API_KEY")
    if not clave:
        raise RuntimeError("El chat necesita OPENAI_API_KEY (entorno o .env). "
                           "Explorar el grafo no la necesita.")
    return init_chat_model(f"openai:{nombre or nombre_modelo()}", api_key=clave)


def crear_agente(modelo: BaseChatModel | None = None, checkpointer=None, lector: LectorGrafo | None = None,
                 ruta_grafo: Path = RUTA_GRAFO):
    """Agente deepagents con memoria del dominio, conversación en memoria y herramientas de solo lectura.

    Sin `lector`, abre el grafo en `ruta_grafo` en segundo plano (tarda unos segundos la primera vez).
    """
    modelo = modelo or modelo_openai()
    if lector is None:
        lector = LectorGrafo(ruta_grafo)
        lector.abrir()
    # Las herramientas propias van solo al middleware de skills, no a `tools`: así cada una queda
    # oculta hasta que el modelo lee el SKILL.md que la nombra.
    skills = SkillsMiddleware(backend=StateBackend(), sources=[catalogo.RUTA_VIRTUAL],
                              tools=crear_herramientas(lector))
    return create_deep_agent(
        model=modelo,
        tools=[],
        system_prompt=PROMPT_SISTEMA,
        middleware=[skills],
        memory=[RUTA_MEMORIA],
        checkpointer=checkpointer or InMemorySaver(),
        name="radar",
    )


def archivos_iniciales() -> dict:
    """Archivos que se siembran en el sistema de archivos virtual al abrir un hilo: memoria y skills."""
    archivos = {RUTA_MEMORIA: create_file_data(ARCHIVO_MEMORIA.read_text(encoding="utf-8"))}
    for skill in catalogo.cargar().values():
        archivos[skill.ruta_virtual] = create_file_data(skill.texto)
    return archivos


def _texto(mensaje: AIMessage) -> str:
    if isinstance(mensaje.content, str):
        return mensaje.content
    return "".join(b.get("text", "") for b in mensaje.content if isinstance(b, dict) and b.get("type") == "text")


@dataclass
class Respuesta:
    texto: str
    # Llamadas a herramientas propias de este turno: {"herramienta", "skill", "argumentos", "resultado"}.
    # `resultado` son los datos que devolvió la herramienta (decodificados de JSON) o su mensaje de
    # texto; `skill` es el nombre de la skill de la herramienta, con el que la interfaz busca su vista.
    evidencia: list[dict] = field(default_factory=list)


def _resultado(mensaje: ToolMessage):
    try:
        return json.loads(mensaje.text)
    except (json.JSONDecodeError, TypeError):
        return mensaje.text


def responder(agente, texto: str, hilo: str = "principal", herramientas: set[str] = NOMBRES) -> Respuesta:
    """Envía una pregunta en el hilo y devuelve la respuesta con lo que devolvieron las herramientas
    propias (las de serie de deepagents, como write_todos, no son evidencia)."""
    config = {"configurable": {"thread_id": hilo}}
    entrada: dict = {"messages": [{"role": "user", "content": texto}]}
    if not agente.get_state(config).values:  # primer turno del hilo: sembrar la memoria
        entrada["files"] = archivos_iniciales()
    historial = agente.invoke(entrada, config=config)["messages"]
    # Este turno: lo que sigue a la última pregunta del usuario (el historial puede venir resumido).
    inicio = max((i for i, m in enumerate(historial) if isinstance(m, HumanMessage)), default=-1)
    mensajes = historial[inicio + 1:]
    ultimo = next(m for m in reversed(mensajes) if isinstance(m, AIMessage))
    llamadas = {c["id"]: c for m in mensajes if isinstance(m, AIMessage) for c in m.tool_calls}
    skills = catalogo.cargar()
    evidencia = [
        {"herramienta": m.name, "skill": skills[m.name].nombre if m.name in skills else None,
         "argumentos": llamadas.get(m.tool_call_id, {}).get("args", {}), "resultado": _resultado(m)}
        for m in mensajes
        if isinstance(m, ToolMessage) and m.name in herramientas and m.status != "error"
    ]
    return Respuesta(_texto(ultimo), evidencia)


def preguntar(agente, texto: str, hilo: str = "principal") -> str:
    """Envía una pregunta en el hilo indicado y devuelve el texto de la respuesta."""
    return responder(agente, texto, hilo).texto
