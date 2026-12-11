"""Interfaz Streamlit con un modelo falso y el grafo sintético (sin clave ni red)."""

from pathlib import Path

import pytest
import streamlit as st
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from agente import agente as radar
from tests.test_agente import buscar_c1, leer_skill, modelo_falso

APP = str(Path(__file__).resolve().parent.parent / "streamlit" / "app.py")


@pytest.fixture
def app(lector, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setenv("RADAR_GRAFO", str(lector.ruta))
    yield
    st.cache_resource.clear()


def test_sin_clave_muestra_el_error(app):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert "OPENAI_API_KEY" in at.error[0].value


def test_pregunta_respuesta_y_contratos_que_la_sustentan(app, monkeypatch):
    modelo = modelo_falso(leer_skill("busqueda-contratos"), buscar_c1(), AIMessage(content="Encontré dos contratos."),
                          AIMessage(content="Sigo aquí."))
    monkeypatch.setattr(radar, "modelo_openai", lambda: modelo)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("parecidos a C1").run()
    assert not at.exception
    assert [m.name for m in at.chat_message] == ["user", "assistant"]
    assert at.chat_message[1].markdown[0].value == "Encontré dos contratos."
    tabla = at.dataframe[0].value
    assert list(tabla["contrato"]) == ["C2", "C3"]
    # Las columnas y su orden salen de agente/skills/busqueda-contratos/vista.toml.
    assert list(tabla.columns)[:3] == ["score", "contrato", "entidad"]
    assert at.expander[0].label.startswith("Contracts found in the graph (2)")

    # El historial se mantiene en la sesión y el agente recuerda el hilo.
    at.chat_input[0].set_value("¿sigues ahí?").run()
    assert [m.name for m in at.chat_message] == ["user", "assistant", "user", "assistant"]
    assert "parecidos a C1" in [m.text for m in modelo.llamadas[-1] if m.type == "human"]


def test_nueva_conversacion_limpia_el_historial(app, monkeypatch):
    monkeypatch.setattr(radar, "modelo_openai", lambda: modelo_falso())
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("hola").run()
    hilo = at.session_state.hilo
    next(b for b in at.button if b.label == "New conversation").click().run()
    assert len(at.chat_message) == 0 and at.session_state.hilo != hilo


def test_ficha_de_oferentes_vinculados(lector_alertas, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setenv("RADAR_GRAFO", str(lector_alertas.ruta))
    llamada = AIMessage(content="", tool_calls=[{"name": "buscar_oferentes_vinculados", "args": {"k": 2}, "id": "t1"}])
    modelo = modelo_falso(leer_skill("oferentes-vinculados"), llamada, AIMessage(content="Hay cuatro pares."))
    monkeypatch.setattr(radar, "modelo_openai", lambda: modelo)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("¿hay oferentes vinculados?").run()
    assert not at.exception
    assert at.expander[0].label.startswith("Linked bidders (2 of 4)")
    textos = [m.value for m in at.markdown]
    assert any("Review priority: high" in t for t in textos)
    # Frase de plantilla con el contacto parcial escapado para markdown.
    assert any(t.startswith("Proveedor P3 and Proveedor P4 bid on 1 tender together and registered the same "
                            r"email (b\*\*\*@dos.co)") for t in textos)
    assert "corporate group" in at.caption[0].value
    procesos = at.dataframe[0].value
    assert list(procesos.columns) == ["fecha", "entidad", "nombre", "ganador", "url_secop"]
    assert list(procesos["ganador"]) == ["Proveedor P9"]

    # "Ver conexiones": un interruptor por ficha; el subgrafo se dibuja solo al activarlo.
    st.cache_data.clear()
    assert [t.label for t in at.toggle] == ["Show connections"] * 2
    assert not at.get("iframe")
    at.toggle[0].set_value(True).run()
    assert not at.exception
    marcos = at.get("iframe")
    assert len(marcos) == 1 and "email: b***@dos.co" in marcos[0].proto.srcdoc
    st.cache_resource.clear()
    st.cache_data.clear()


@pytest.mark.parametrize("herramienta, skill, titulo, insignia, frase", [
    ("buscar_vinculados_entidad", "vinculados-entidad", "Linked suppliers at the same agency (2 of 2)",
     "Review priority: high", "Proveedor V1 and Proveedor V2 registered"),
    ("buscar_antecedentes_sancion", "antecedente-sancion", "Prior sanction records (2 of 2)",
     "Prior sanction record from 2025-06-01", "Proveedor S2 has 1 prior sanction record"),
    ("buscar_fraccionamiento", "fraccionamiento", "Possible contract splitting (1 of 1)",
     "3 similar contracts in 28 days", "Entidad E1 signed 3 contracts"),
    ("buscar_concentracion", "concentracion", "Supplier concentration (1 of 1)",
     "60 % of the agency's spending", "Proveedor C1 received 60 %"),
])
def test_fichas_de_las_demas_senales(lector_alertas, monkeypatch, herramienta, skill, titulo, insignia, frase):
    st.cache_resource.clear()
    monkeypatch.setenv("RADAR_GRAFO", str(lector_alertas.ruta))
    llamada = AIMessage(content="", tool_calls=[{"name": herramienta, "args": {}, "id": "t1"}])
    modelo = modelo_falso(leer_skill(skill), llamada, AIMessage(content="Resumen."))
    monkeypatch.setattr(radar, "modelo_openai", lambda: modelo)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("pregunta").run()
    assert not at.exception
    assert at.expander[0].label.startswith(titulo)
    textos = [m.value for m in at.markdown]
    assert any(insignia in t for t in textos)
    assert any(t.startswith(frase) for t in textos)
    n = int(titulo.split("(")[1].split()[0])
    assert len(at.dataframe) == n  # una tabla por ficha
    if herramienta == "buscar_fraccionamiento":  # y una línea de tiempo por ficha
        assert len(at.get("vega_lite_chart")) == n
    if herramienta == "buscar_concentracion":  # un gráfico de barras para todas
        assert len(at.get("vega_lite_chart")) == 1
    st.cache_resource.clear()


def test_consulta_cypher_con_columnas_automaticas(lector_alertas, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setenv("RADAR_GRAFO", str(lector_alertas.ruta))
    cypher = "MATCH (e:Agency)-[:AWARDED]->(c:Contract) RETURN e.name AS entidad, count(c) AS n ORDER BY entidad LIMIT 2"
    llamada = AIMessage(content="", tool_calls=[{"name": "consultar_grafo", "args": {"cypher": cypher}, "id": "t1"}])
    modelo = modelo_falso(leer_skill("consulta-cypher"), llamada, AIMessage(content="Resumen."))
    monkeypatch.setattr(radar, "modelo_openai", lambda: modelo)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("¿cuántos contratos por entidad?").run()
    assert not at.exception
    assert at.expander[0].label == "Cypher query on the graph (2) · consultar_grafo"
    assert at.code[0].value == cypher
    assert list(at.dataframe[0].value.columns) == ["entidad", "n"]
    st.cache_resource.clear()
