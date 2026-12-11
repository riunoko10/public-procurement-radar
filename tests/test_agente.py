"""Agente: memoria del dominio en el prompt, conversación por hilo y herramientas propias.

Usa un modelo falso y un grafo sintético: ni clave de OpenAI ni red.
"""

from itertools import count

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from agente import agente as mod

HERRAMIENTAS_DE_SERIE = {"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep",
                         "execute", "write_todos", "task"}


class ModeloFalso(GenericFakeChatModel):
    """Responde con los mensajes dados y guarda los mensajes y herramientas que recibe."""

    llamadas: list = []
    herramientas: list = []

    def bind_tools(self, tools, **kwargs):
        self.herramientas.append([getattr(t, "name", None) or t.get("name") for t in tools])
        return self

    def _generate(self, messages, *args, **kwargs):
        self.llamadas.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def modelo_falso(*mensajes):
    # Un AIMessage nuevo por turno: si se repite el mismo objeto conserva su id y LangGraph lo reemplaza.
    respuestas = iter(mensajes) if mensajes else (AIMessage(content="respuesta") for _ in count())
    return ModeloFalso(messages=respuestas, llamadas=[], herramientas=[])


@pytest.fixture
def modelo():
    return modelo_falso()


def _sistema(mensajes) -> str:
    return "\n".join(m.text for m in mensajes if isinstance(m, SystemMessage))


def _humanos(mensajes) -> list[str]:
    return [m.text for m in mensajes if isinstance(m, HumanMessage)]


def test_memoria_del_dominio_entra_al_prompt(modelo, lector):
    agente = mod.crear_agente(modelo, lector=lector)
    assert mod.preguntar(agente, "hola") == "respuesta"
    sistema = _sistema(modelo.llamadas[-1])
    assert "antecedente de sanción" in sistema
    assert "Cundinamarca" in sistema
    assert mod.RUTA_MEMORIA in sistema


def test_conversacion_persiste_por_hilo(modelo, lector):
    agente = mod.crear_agente(modelo, lector=lector)
    mod.preguntar(agente, "primera pregunta", hilo="a")
    mod.preguntar(agente, "segunda pregunta", hilo="a")
    assert _humanos(modelo.llamadas[-1]) == ["primera pregunta", "segunda pregunta"]

    mod.preguntar(agente, "otra conversación", hilo="b")
    assert _humanos(modelo.llamadas[-1]) == ["otra conversación"]
    assert "antecedente de sanción" in _sistema(modelo.llamadas[-1])  # el hilo nuevo también tiene memoria


def leer_skill(nombre: str, id_: str = "s1") -> AIMessage:
    """Turno del modelo que lee el SKILL.md de una skill (así se le muestra su herramienta)."""
    return AIMessage(content="", tool_calls=[
        {"name": "read_file", "args": {"file_path": f"/skills/{nombre}/SKILL.md"}, "id": id_}])


def buscar_c1(id_: str = "t1") -> AIMessage:
    return AIMessage(content="", tool_calls=[
        {"name": "buscar_contratos_similares", "args": {"contrato_id": "C1", "k": 2}, "id": id_}])


def test_las_skills_entran_al_prompt(modelo, lector):
    mod.preguntar(mod.crear_agente(modelo, lector=lector), "hola")
    sistema = _sistema(modelo.llamadas[-1])
    assert "busqueda-contratos" in sistema and "/skills/busqueda-contratos/SKILL.md" in sistema


def test_la_herramienta_aparece_solo_tras_leer_su_skill(lector):
    modelo = modelo_falso(leer_skill("busqueda-contratos"), AIMessage(content="listo"))
    mod.preguntar(mod.crear_agente(modelo, lector=lector), "contratos de vías")
    antes, despues = (set(h) - HERRAMIENTAS_DE_SERIE for h in modelo.herramientas)
    assert antes == set()
    assert despues == {"buscar_contratos_similares"}


def test_el_agente_lee_la_skill_llama_la_busqueda_y_recibe_el_camino(lector):
    modelo = modelo_falso(leer_skill("busqueda-contratos"), buscar_c1(), AIMessage(content="listo"))
    agente = mod.crear_agente(modelo, lector=lector)
    r = mod.responder(agente, "parecidos a C1")
    assert r.texto == "listo"
    resultado = next(m for m in modelo.llamadas[-1] if isinstance(m, ToolMessage) and m.name == "buscar_contratos_similares")
    assert "C2" in resultado.text and "C3" in resultado.text and "Proveedor P2" in resultado.text
    # La evidencia lleva la skill (con ella la interfaz elige la vista); la lectura de la skill no es evidencia.
    assert [(e["herramienta"], e["skill"]) for e in r.evidencia] == [("buscar_contratos_similares", "busqueda-contratos")]
    assert [f["contrato"] for f in r.evidencia[0]["resultado"]] == ["C2", "C3"]


def test_sin_leer_la_skill_la_herramienta_no_corre(lector):
    modelo = modelo_falso(buscar_c1(), AIMessage(content="no pude"))
    r = mod.responder(mod.crear_agente(modelo, lector=lector), "parecidos a C1")
    assert r.evidencia == []


def test_archivos_de_memoria_no_tocan_el_disco(modelo, lector, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mod.preguntar(mod.crear_agente(modelo, lector=lector), "hola")
    assert list(tmp_path.iterdir()) == []


def test_modelo_sale_de_la_variable_y_si_no_de_la_configuracion(monkeypatch):
    assert mod.nombre_modelo() == mod.cargar_configuracion()["agente"]["modelo"]
    monkeypatch.setenv("OPENIA_LLM_MODEL", "modelo-de-prueba")
    assert mod.nombre_modelo() == "modelo-de-prueba"


def test_sin_clave_falla_con_mensaje_claro():
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        mod.crear_agente()
