"""Renderizadores de la interfaz: uno por tipo de vista de las skills (`agente/skills/*/vista.toml`).

Cada llamada a herramienta que devuelve `agente.responder(...).evidencia` trae el nombre de su
skill; `mostrar` busca la vista de esa skill y la pinta con el renderizador de su `tipo`. Las
columnas, etiquetas, formatos y títulos salen de la vista, no del código ni del modelo.

`clave` hace únicos los widgets (la misma ficha puede salir en varios mensajes) y `conexiones`,
que pasa la app, devuelve el HTML del subgrafo de una ficha: `conexiones(senal, ficha) -> str`.
"""

import json
from collections.abc import Callable

import altair as alt
import pandas as pd
import streamlit as st

# Textos comunes a todas las vistas, en inglés (el jurado del hackathon habla inglés). Los de cada
# skill están en su vista.toml.
TEXTOS = {
    "resultados": "Results",
    "consulta": "Graph query",
    "sin_filas": "No rows.",
    "de": "of",              # "(2 of 4)" en el título de las fichas
    "y": "and",              # "a, b and c"
    "filtro": "Filter by",
    "campos_filtro": {"entidades": "agencies", "proveedores": "suppliers"},
}


def _columna(c: dict):
    if c["tipo"] == "numero":
        return st.column_config.NumberColumn(c["etiqueta"], format=c.get("formato"))
    if c["tipo"] == "enlace":
        return st.column_config.LinkColumn(c["etiqueta"], display_text=c.get("texto"))
    return st.column_config.TextColumn(c["etiqueta"], width=c.get("ancho"))


def _argumentos(llamada: dict) -> dict:
    return {k: v for k, v in llamada["argumentos"].items() if v not in ("", None)}


def _texto(valor):
    """Celda de una tabla automática: nodos, listas y mapas como texto JSON."""
    return json.dumps(valor, ensure_ascii=False, default=str) if isinstance(valor, (dict, list)) else valor


def _dataframe(filas: list[dict], vista: dict) -> None:
    if vista["columnas"] == "auto":  # consultas libres: todas las columnas, en el orden del resultado
        st.dataframe(pd.DataFrame([{k: _texto(v) for k, v in f.items()} for f in filas]), hide_index=True,
                     width="stretch")
        return
    filas = pd.DataFrame(filas)
    columnas = [c for c in vista["columnas"] if c["campo"] in filas]
    st.dataframe(filas[[c["campo"] for c in columnas]],
                 column_config={c["campo"]: _columna(c) for c in columnas},
                 hide_index=True, width="stretch")


def tabla(llamada: dict, vista: dict, **_) -> None:
    """Lista de filas en una tabla con las columnas de la vista, dentro de un desplegable."""
    resultado = llamada["resultado"]
    if "filas" in vista and isinstance(resultado, dict):  # resultado con las filas en un campo
        filas = resultado.get(vista["filas"], [])
    else:
        filas = resultado if isinstance(resultado, list) else []
    n = len(filas)
    etiqueta = f"{vista.get('titulo', TEXTOS['resultados'])} ({n})" if n else TEXTOS["consulta"]
    argumentos = "" if vista.get("mostrar_argumento") else f" {_argumentos(llamada)}"  # ya va en un bloque aparte
    with st.expander(f"{etiqueta} · {llamada['herramienta']}{argumentos}"):
        if vista.get("mostrar_argumento") and llamada["argumentos"].get(vista["mostrar_argumento"]):
            st.code(llamada["argumentos"][vista["mostrar_argumento"]], language=vista.get("lenguaje"))
        if not n:
            st.info(str(resultado) if not isinstance(resultado, dict) else vista.get("vacio", TEXTOS["sin_filas"]))
            return
        if isinstance(resultado, dict) and resultado.get("truncado") and vista.get("truncado"):
            st.caption(vista["truncado"])
        _dataframe(filas, vista)


def _enumerar(partes: list[str]) -> str:
    """["a"] -> "a"; ["a", "b"] -> "a and b"; ["a", "b", "c"] -> "a, b and c"."""
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + f" {TEXTOS['y']} " + partes[-1]


_MARKDOWN = str.maketrans({c: "\\" + c for c in "\\`*_{}[]<>#|$~"})


def escapar(texto: str) -> str:
    """Texto literal para st.markdown: los contactos parciales traen asteriscos (a***@x.co)."""
    return texto.translate(_MARKDOWN)


def _vinculos(ficha: dict, f: dict) -> str:
    return _enumerar([f["vinculos"][v["tipo"]].format(**v) for v in ficha["vinculos"]])


def _frase_oferentes(ficha: dict, f: dict) -> str:
    a, b = ficha["proveedores"]
    n = ficha["n_procesos"]
    texto = f["principal"].format(a=a["nombre"], b=b["nombre"], n=n, procesos=f["proceso"][n != 1],
                                  vinculos=_vinculos(ficha, f))
    ganados = [f["ganados"].format(nombre=p["nombre"], n=p["ganados"]) for p in ficha["proveedores"] if p["ganados"]]
    return texto + (f["ganadores"].format(lista=_enumerar(ganados)) if ganados else f["ninguno"])


def _frase_entidad(ficha: dict, f: dict) -> str:
    a, b = ficha["proveedores"]
    n, maximo = ficha["n_contratos"], f["max_entidades"]
    entidades = ficha["entidades"][:maximo]
    if ficha["n_entidades"] > maximo:
        entidades.append(f["otras"].format(n=ficha["n_entidades"] - maximo))
    return f["principal"].format(a=a["nombre"], b=b["nombre"], vinculos=_vinculos(ficha, f),
                                 entidades=_enumerar(entidades), n=n, contratos=f["contrato"][n != 1])


def pesos(valor) -> str:
    """1234567.8 -> "COP 1,234,568" (pesos colombianos, separadores en inglés)."""
    return f"COP {valor or 0:,.0f}"


def _decimal(x: float) -> str:
    return f"{x:g}"


def _frase_sancion(ficha: dict, f: dict) -> str:
    sanciones = [f["sancion"].format(fecha=s["fecha"], valor=pesos(s["valor"])) for s in ficha["sanciones"]]
    n, ns = ficha["n_contratos"], len(sanciones)
    return f["principal"].format(
        proveedor=ficha["proveedor"]["nombre"], n_sanciones=ns, antecedentes=f["antecedente"][ns != 1],
        lista=_enumerar(sanciones), n=n, contratos=f["contrato"][n != 1], valor=pesos(ficha["valor_total"]),
        anios=_decimal(ficha["anios"]), fecha_sancion=ficha["fecha_sancion"])


def _frase_fraccionamiento(ficha: dict, f: dict) -> str:
    return f["principal"].format(
        entidad=ficha["entidad"]["nombre"], proveedor=ficha["proveedor"]["nombre"], n=ficha["n_contratos"],
        dias=ficha["dias"], desde=ficha["desde"], hasta=ficha["hasta"], valor=pesos(ficha["valor_total"]),
        modalidades=_enumerar(ficha["modalidades"]) if ficha["modalidades"] else f["sin_modalidad"])


def _frase_concentracion(ficha: dict, f: dict) -> str:
    texto = f["principal"].format(
        proveedor=ficha["proveedor"]["nombre"], entidad=ficha["entidad"]["nombre"],
        porcentaje=_decimal(ficha["porcentaje"]), valor=pesos(ficha["valor"]),
        valor_entidad=pesos(ficha["valor_entidad"]), n=ficha["n_contratos"], n_entidad=ficha["n_contratos_entidad"])
    return texto + (f["un_contrato"] if ficha["n_contratos"] == 1 else "")


# Cómo se arma la frase de una ficha según su señal (el campo "senal" del resultado de la alerta).
FRASES = {"oferentes_vinculados": _frase_oferentes, "vinculados_entidad": _frase_entidad,
          "antecedente_sancion": _frase_sancion, "fraccionamiento": _frase_fraccionamiento,
          "concentracion": _frase_concentracion}


def _barras(resultado: dict, vista: dict) -> None:
    """Porcentaje de cada ficha en barras horizontales, con una regla vertical en el umbral."""
    g = vista["grafico"]
    datos = pd.DataFrame([{"caso": f"{_corto(f['proveedor']['nombre'])} · {_corto(f['entidad']['nombre'])}",
                           "porcentaje": f["porcentaje"], "proveedor": f["proveedor"]["nombre"],
                           "entidad": f["entidad"]["nombre"], "contratos": f["n_contratos"]}
                          for f in resultado["fichas"]])
    barras = alt.Chart(datos).mark_bar().encode(
        x=alt.X("porcentaje:Q", title=g["x"], scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("caso:N", title=None, sort="-x", axis=alt.Axis(labelLimit=g.get("ancho_etiquetas", 420))),
        tooltip=[alt.Tooltip(c["campo"], title=c["etiqueta"]) for c in g["tooltip"]])
    umbral = alt.Chart(pd.DataFrame({"umbral": [resultado["umbral"]]})).mark_rule(strokeDash=[4, 4]).encode(
        x="umbral:Q", tooltip=[alt.Tooltip("umbral", title=g["umbral"])])
    st.altair_chart(barras + umbral, height=max(120, 28 * len(datos) + 60))


def _corto(texto: str, n: int = 32) -> str:
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def _linea_tiempo(filas: list[dict], vista: dict) -> None:
    """Contratos de una ficha en el tiempo: fecha de firma contra valor, con el objeto al pasar el cursor."""
    g = vista["grafico"]
    datos = pd.DataFrame(filas).assign(fecha=lambda d: pd.to_datetime(d["fecha_firma"]))
    base = alt.Chart(datos).encode(
        x=alt.X("fecha:T", title=g["x"], scale=alt.Scale(padding=g.get("margen", 24)),
                axis=alt.Axis(format=g.get("formato_fecha", "%Y-%m-%d"), tickCount=g.get("marcas", 8))),
        y=alt.Y("valor:Q", title=g["y"], axis=alt.Axis(format=g.get("formato_valor", ",.0f"))),
        tooltip=[alt.Tooltip(c["campo"], title=c["etiqueta"]) for c in g["tooltip"]])
    st.altair_chart(base.mark_rule() + base.mark_circle(size=120), height=g.get("alto", 220))


def frase(ficha: dict, vista: dict, senal: str = "oferentes_vinculados") -> str:
    """Explicación de una ficha de señal armada con las plantillas de la vista (no la redacta el modelo)."""
    return FRASES[senal](ficha, vista["frases"])


def _conexiones(senal: str, f: dict, vista: dict, clave: str, conexiones: Callable[[str, dict], str]) -> None:
    c = vista["conexiones"]
    if st.toggle(c["etiqueta"], key=f"conexiones-{clave}", help=c.get("ayuda")):
        st.iframe(conexiones(senal, f), height=c.get("alto", 520), alt=c["etiqueta"])


def ficha(llamada: dict, vista: dict, clave: str = "", conexiones: Callable[[str, dict], str] | None = None,
          grafico: Callable[[list[dict], dict], None] | None = None,
          resumen: Callable[[dict, dict], None] | None = None) -> None:
    """Una ficha por hallazgo: prioridad con color (o encabezado de plantilla), frase de plantilla, el
    gráfico de sus filas si el tipo de vista lo trae, tabla de evidencia con enlaces y, si la vista tiene
    [conexiones] y la app da cómo dibujarlo, el subgrafo a pedido."""
    resultado = llamada["resultado"]
    fichas = resultado.get("fichas", []) if isinstance(resultado, dict) else []
    if not fichas:
        with st.expander(f"{TEXTOS['consulta']} · {llamada['herramienta']} {_argumentos(llamada)}"):
            st.info(str(resultado))
        return
    titulo = f"{vista['titulo']} ({len(fichas)} {TEXTOS['de']} {resultado.get('total', len(fichas))})"
    with st.expander(f"{titulo} · {llamada['herramienta']} {_argumentos(llamada)}", expanded=True):
        if resultado.get("filtros"):  # nombres que coincidieron con el filtro por nombre
            campos = TEXTOS["campos_filtro"]
            st.caption(escapar(f"{TEXTOS['filtro']} " + "; ".join(f"{campos.get(campo, campo)}: {', '.join(v)}"
                                                                  for campo, v in resultado["filtros"].items())))
        if vista.get("nota"):
            st.caption(vista["nota"])
        if resumen:  # gráfico de todas las fichas, antes de verlas una a una
            resumen(resultado, vista)
        for i, f in enumerate(fichas):
            with st.container(border=True):
                if "prioridad" in vista:  # señales de vínculo: prioridad de revisión con su color
                    p = vista["prioridad"]
                    nombre = p.get("nombres", {}).get(f["prioridad"], f["prioridad"])
                    st.badge(p["etiqueta"].format(prioridad=nombre), color=p["colores"][f["prioridad"]])
                else:  # las demás: encabezado de plantilla con los campos de la ficha
                    e = vista["encabezado"]
                    st.badge(e["etiqueta"].format(**f), color=e["color"])
                st.markdown(escapar(frase(f, vista, resultado.get("senal", "oferentes_vinculados"))))
                if grafico:
                    grafico(f[vista["filas"]], vista)
                _dataframe(f[vista["filas"]], vista)
                if vista.get("conexiones") and conexiones and resultado.get("senal"):
                    _conexiones(resultado["senal"], f, vista, f"{clave}-{i}", conexiones)


def linea_tiempo(llamada: dict, vista: dict, **kwargs) -> None:
    """Ficha con los contratos de cada hallazgo en una línea de tiempo (fecha de firma y valor)."""
    ficha(llamada, vista, grafico=_linea_tiempo, **kwargs)


def barras(llamada: dict, vista: dict, **kwargs) -> None:
    """Fichas con un gráfico de barras de todas arriba (porcentaje y umbral)."""
    ficha(llamada, vista, resumen=_barras, **kwargs)


RENDERIZADORES = {"tabla": tabla, "ficha": ficha, "linea_tiempo": linea_tiempo, "barras": barras}


def mostrar(llamada: dict, vistas: dict[str, dict], clave: str = "",
            conexiones: Callable[[str, dict], str] | None = None) -> None:
    """Pinta una llamada con la vista de su skill. Sin vista conocida, muestra los datos tal cual."""
    vista = vistas.get(llamada.get("skill"))
    if vista is None:
        with st.expander(f"{TEXTOS['consulta']} · {llamada['herramienta']} {_argumentos(llamada)}"):
            st.write(llamada["resultado"])
        return
    RENDERIZADORES[vista["tipo"]](llamada, vista, clave=clave, conexiones=conexiones)
