# Uso de IA y herramientas de terceros

Registro para la declaración de Devpost. Se actualiza al incorporar cada herramienta.

## Herramientas de IA

| Herramienta | Para qué se usa | Desde |
| --- | --- | --- |
| Claude Code (Claude Sonnet 5.5, Claude Fable 5.2 y Claude Opus 5.5) | Escribir y revisar código, leer documentación de Relate | 2026-11-12 |
| OpenAI `text-embedding-3-small` (reducido a 768 dimensiones) | Vector del campo `objeto_del_contrato` de cada contrato y de las búsquedas por texto libre | 2026-11-12 |
| OpenAI `gpt-6-luna` (variable `OPENIA_LLM_MODEL`; respaldo en `configuracion.toml`) | Modelo del agente de chat | 2026-12-05 |

Qué se envía a OpenAI: únicamente el texto del objeto de contratos públicos (con las cédulas que
traía escritas ya en versión parcial) y el texto de las búsquedas. No se envían nombres de
personas, documentos, contactos ni ningún otro campo. El chat envía al modelo de OpenAI las
preguntas del usuario, el contexto del agente (`agente/memoria.md`) y los resultados de sus
herramientas (contratos públicos: objeto, valor, entidad, proveedor con NIT de persona jurídica y
enlace SECOP). Las búsquedas por tema del agente se vectorizan con `text-embedding-3-small`.

## Relate y terceros

| Componente | Uso | Licencia / fuente |
| --- | --- | --- |
| Relate (`relate-db` 1.0.1) | Base de datos de grafos embebida, Cypher, búsqueda vectorial | https://relatedb.ai |
| uv | Gestión de entorno y dependencias | https://docs.astral.sh/uv/ |
| Streamlit | Interfaz web del chat | https://streamlit.io, Apache 2.0 |
| SDK `openai` y `numpy` | Cliente de embeddings y caché de vectores | PyPI |
| `deepagents` (LangChain), LangGraph y `langchain-openai` | Bucle del agente, memoria de la conversación (`InMemorySaver`), skills por tipo de pregunta (`SkillsMiddleware`) y cliente del modelo de chat | PyPI, MIT |
| `neo4j-viz` (vía `relate.viz`) | Vista interactiva del grafo: esquema, caso de ejemplo y subgrafo "Ver conexiones" de cada ficha | PyPI, GPL-3.0 |
| Iconos de `grafo/iconos/` | Iconos SVG propios de cada tipo de nodo, dibujados para este proyecto con Claude Code (sin recursos de terceros) | Propios |
| PyYAML | Leer el encabezado de los `SKILL.md` | PyPI, MIT |
| Altair (vía Streamlit) | Gráficos de las señales: barras de concentración con el umbral y línea de tiempo del posible fraccionamiento | PyPI, BSD-3-Clause |
| datos.gov.co (SECOP II, Multas y Sanciones) | Datos abiertos de contratación | Socrata, datos abiertos de Colombia |
