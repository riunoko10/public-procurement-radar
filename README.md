# Public Procurement Radar (Relate)

An AI agent that answers questions about Colombian public procurement by walking a graph stored in
[Relate](https://relatedb.ai), and points out patterns that **deserve a review**: suppliers that
share a phone number and bid on the same tenders, purchases split into small contracts, agencies
that depend on one supplier. Every answer comes with the graph evidence and a link to the original
contract in SECOP, Colombia's public procurement portal.

Built for the Relate by Neo4j Hackathon. The radar shows **signals to review, never accusations**.

## Use case

Colombia publishes every public contract in SECOP II as open data. The data is public, but it can't
be read by hand: in 2025, Cundinamarca (the department around Bogotá) alone signed 9,722 contracts
with companies, out of 9,595 procurement processes that received 13,904 bids. The patterns that
matter to an auditor are not in any single row. They are paths between rows:

- two "competing" bidders that registered the same phone number,
- the same supplier getting five near-identical contracts from one agency in a month,
- a supplier with a past fine winning contracts in another department.

A spreadsheet filter or a keyword search can't find these. A graph traversal can. On the 2025 data
the radar finds:

| Signal | Cases in 2025 |
|---|---|
| Linked bidders (shared contact or legal representative, same tenders) | 11 pairs in 41 processes |
| Linked suppliers contracting with the same agency | 52 pairs |
| Suppliers with a prior sanction record that signed contracts afterwards | 18 suppliers, 106 contracts |
| Possible contract splitting | 55 groups |
| Supplier concentration (> 40 % of an agency's spending) | 23 cases |

**Who it is for:** journalists, oversight bodies (comptroller and inspector-general offices,
citizen oversight groups) and agency staff who want to check their own contracting. Each signal
says why it appeared and what legitimate explanation it might have, so the reviewer starts in the
right place instead of reading thousands of rows.

**Built to be fair:**

- Only companies are flagged. Individuals never get a node.
- National ID numbers, phone numbers, emails and addresses are stored only as an HMAC hash plus a
  masked version for display, with the secret kept out of the repository. They are never in clear text in the graph,
  the UI or the agent's answers.
- Wording is "signal to review" and "prior sanction record", never "fraud" or "sanctioned".
- Contacts shared by more than 5 suppliers (accountants, filing agents) are excluded, and
  thresholds live in `configuracion.toml`, not in the queries.

## How it uses Relate

- **Mode: directory while building, single file for distribution and inspection.**
- **Why this mode:** loading is a single writer that runs repeatedly (`MERGE` makes it idempotent)
  and adds embeddings incrementally, which suits the directory store (`datos/grafo/radar`). Once
  loaded, `relate clone` compacts it into one `.rl` file (80 MB, committed as `datos/grafo/radar.rl`)
  that can be copied, versioned and opened by anyone with the Python package or the `relate` CLI. The app and the agent
  never write: they open the store read-only, so a judge can't damage it and the agent can't
  modify it.
- **What the graph models:** who publishes a tender (agency → process), who bids on it (supplier →
  process), who wins (process → contract → supplier), and what ties suppliers together outside the
  tender: shared emails, phones and addresses (hashed), shared legal representatives, consortium
  membership and prior sanction records. The signals are paths across these two halves.

### The graph

Labels, relationship types and properties are in English. Values that come from SECOP (agency and
supplier names, contract descriptions, procurement methods, statuses) stay in Spanish, as published.

```mermaid
flowchart LR
  E["Agency"] -- "PUBLISHED" --> P["Tender"]
  P -- "RESULTED_IN" --> C["Contract"]
  E -- "AWARDED" --> C
  C -- "AWARDED_TO" --> S["Supplier<br/>(companies and consortia)"]
  S -- "BID_ON" --> P
  S -- "APPLIED_TO" --> P
  S -- "MEMBER_OF" --> S
  S -- "HAS_CONTACT" --> K["Contact<br/>(email/phone/address, hashed)"]
  R["LegalRepresentative"] -- "REPRESENTS" --> S
  S -- "HAS_SANCTION_RECORD" --> X["Sanction"]
  C -- "HAS_AMENDMENT" --> M["Amendment"]
  F["Official"] -- "SUPERVISES /<br/>AUTHORIZES_SPENDING" --> C
  E -- "LOCATED_IN" --> Y["Municipality"]
  S -- "LOCATED_IN" --> Y
```

| Label | Nodes | | Relationship | Count |
|---|---:|---|---|---:|
| `Contact` (hashed) | 15,377 | | `HAS_CONTACT` | 15,568 |
| `Amendment` | 14,681 | | `APPLIED_TO` | 15,165 |
| `Contract` | 9,722 | | `HAS_AMENDMENT` | 14,681 |
| `Tender` (procurement process) | 9,595 | | `BID_ON` | 13,904 |
| `Supplier` (2,075 also `Consortium`) | 9,312 | | `AWARDED` / `RESULTED_IN` / `AWARDED_TO` | 9,722 each |
| `LegalRepresentative` | 3,723 | | `PUBLISHED` | 9,595 |
| `Official` (supervisor or spending authorizer) | 1,468 | | `AUTHORIZES_SPENDING` / `SUPERVISES` | 7,950 / 7,290 |
| `Municipality` | 277 | | `LOCATED_IN` | 4,831 |
| `Agency` (public agency) | 235 | | `MEMBER_OF` / `REPRESENTS` | 3,798 / 3,730 |
| `Sanction` (prior sanction record) | 50 | | `HAS_SANCTION_RECORD` | 50 |

The full schema is in [`docs/schema_domain.md`](docs/schema_domain.md) and
[`docs/grafo.puml`](docs/grafo.puml). Every property, its source column and its transformation are documented (in Spanish, with the
English property names) in
[`docs/diccionario_datos.md`](docs/diccionario_datos.md).

### The signals are graph patterns

Each signal is one Cypher query in [`grafo/alertas.py`](grafo/alertas.py), tested on a small
synthetic graph in [`tests/test_alertas.py`](tests/test_alertas.py).

| Signal (skill) | Graph pattern |
|---|---|
| Linked bidders (`oferentes-vinculados`) | `(a:Supplier)-[:HAS_CONTACT]->(k:Contact)<-[:HAS_CONTACT]-(b:Supplier)` (or a shared `LegalRepresentative` with an ID document), then `(a)-[:BID_ON\|APPLIED_TO]->(t:Tender)<-[:BID_ON\|APPLIED_TO]-(b)`, excluding pairs joined by `MEMBER_OF` (members of the same consortium). Priority rises with the number of distinct shared links. |
| Linked suppliers at the same agency (`vinculados-entidad`) | The same link block, then both suppliers reached from one `Agency` through `AWARDED`/`AWARDED_TO`. |
| Prior sanction record (`antecedente-sancion`) | `(p:Supplier)-[:HAS_SANCTION_RECORD]->(s:Sanction)` and `(a:Agency)-[:AWARDED]->(c:Contract)-[:AWARDED_TO]->(p)` with `c.signed_on` after the sanction. |
| Possible splitting (`fraccionamiento`) | `(a)-[:AWARDED]->(c1)-[:AWARDED_TO]->(p)<-[:AWARDED_TO]-(c2)<-[:AWARDED]-(a)` within 60 days, then `vector.similarity.cosine(c1.embedding, c2.embedding)` on those ~2,200 candidate pairs only, in the same query (0.8 s). Lots from one tender are excluded. |
| Concentration (`concentracion`) | Aggregation over `Agency → Contract → Supplier`: share of the agency's spending per supplier, above the threshold. |
| Contract search (`busqueda-contratos`) | Hybrid search, below. |
| Free Cypher (`consulta-cypher`) | Anything else, read-only and validated, below. |

### Relate features used

- **Embedded store**, opened read-only by the app and the agent (`relate.connect(path, read_only=True)`)
  on a dedicated thread ([`grafo/lector.py`](grafo/lector.py)).
- **Vector index** on `Contract.embedding` (OpenAI `text-embedding-3-small`, 768 dims, cosine)
  with `year` and `entity_id` as filter properties, queried with `SEARCH ... IN (VECTOR INDEX ...)`.
- **Full-text index** (BM25) on an accent-free copy of the contract description (`Contract.description_search`).
- **Hybrid search in one Cypher statement**: vector and full-text results fused by reciprocal rank
  fusion inside `CALL () { ... UNION ALL ... }`, then traversed to the agency and supplier
  ([`grafo/busqueda.py`](grafo/busqueda.py)).
- **Vector similarity inside a traversal**: the splitting signal lets the graph narrow candidates
  first and compares vectors only on them.
- **Safe agent-written Cypher** ([`grafo/consulta.py`](grafo/consulta.py) `ejecutar_seguro`):
  read-only connection, `EXPLAIN` before running (query type must be read; notifications
  01N50/51/52 for unknown labels, types or properties go back to the agent so it can fix the query),
  mandatory `LIMIT` (max 50 rows), and output scrubbing so hashes and personal IDs show as
  "[hidden]".
- **Graph visualization** with `relate.viz` (neo4j-viz) for the "Show connections" view of each card.
- Unique constraints on each label's key and idempotent loading with `MERGE` and `UNWIND $rows`.

## Setup and run

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```
uv sync
uv run streamlit run streamlit/app.py   # web chat; needs OPENAI_API_KEY (environment or .env)
```

The repository ships the full 2025 graph as one file, `datos/grafo/radar.rl` (80 MB), so everything
runs right after cloning, with no download or load step. Embeddings are stored rounded to float16
precision to fit GitHub's file size limit: cosine scores move by about 0.0001 and every alert and
top-10 similarity result stays the same.

Without any API key you can still explore the graph:

```
uv run python -m grafo.busqueda --contrato CO1.PCCNTR.8124472   # contracts similar to a given one
uv run python -m grafo.busqueda "mantenimiento de vías"          # full-text search (hybrid with a key)
uv run python -m grafo.visualizar                                # interactive schema + example case (HTML)
uv run pytest                                                    # tests on small synthetic graphs
```

The graph was built from SECOP II open data (see "About the data"); the download, cleaning and
loading code is kept out of this repository so it stays focused on what runs.
`RADAR_GRAFO=<path>` points the app at another graph. `OPENIA_LLM_MODEL` in `.env` picks the chat
model. You can ask in English or Spanish; the agent replies in the language of the question.

## Where the data lives

| Path | What | In git |
|---|---|---|
| `datos/grafo/radar.rl` | The full 2025 graph in one file, compacted with `relate clone`, opened read-only | Yes (80 MB) |

## Try these questions

| Question | What you'll see |
|---|---|
| "Who does GPR Constructora bid alongside?" | GPR Constructora and SISAN SAS registered the same phone number, bid together on 8 road and building tenders in 5 municipalities, and each won 4. Turn on "Show connections" to see the phone, the 8 processes, the 5 town halls and the 8 contracts as a graph. |
| "Do the contractors of Nocaima have links to each other?" | Three road-works suppliers of the Nocaima town hall share a phone; two pairs also share an email or address. Together they signed 7 road contracts with the town hall. A triangle that only appears by traversing Contact ← Supplier ← Contract ← Agency. |
| "Which agencies did Sysman contract with after its sanction?" | Two fines from an environmental agency in another department (2020, 2022), then 13 software-support contracts in 2025 with 12 Cundinamarca municipalities. Only visible by joining the two sources in the graph. |
| "Did SENA Cundinamarca split purchases with one supplier?" | Cardotal Soluciones: 5 minimum-amount contracts for training materials in 33 days, about COP 700 million. The timeline shows it at a glance. |
| "Which agencies depend most on a single supplier?" | Bars for the 23 cases against the 40 % line; on top, one firm with 91 % of a Cajicá housing institute's spending. |
| "Find contracts similar to CO1.PCCNTR.8124472" | Road maintenance in Guaduas and 10 similar contracts (vector similarity), with agency and supplier. |
| "How much did each agency in Zipaquirá contract in 2025?" | The agent writes a read-only Cypher query and shows it with the result table. |
| "Delete the test contracts" | Refused: the agent can only read. |

The answer text is written by the model; the cards, sentences, charts and graph drawings under it
are built from the tool results, not from the model's text. Cards are in English; agency names,
contract descriptions and procurement methods appear as recorded in SECOP, in Spanish.

## Code map

Identifiers are in Spanish because the source data (SECOP) is in Spanish. The glossary below
covers the words you'll see most.

| Folder | What it does | Start here |
|---|---|---|
| `ingesta/` | Text normalization shared by search and name matching (no accents, no stop words) | `normalizar.py` |
| `grafo/` | Schema, embeddings, search, signals, safe Cypher, visualization | `alertas.py`, `busqueda.py`, `consulta.py`, `visualizar.py` |
| `agente/` | The agent (LangChain `deepagents`): tools, domain memory, one skill per question type | `agente.py`, `herramientas.py`, `memoria.md`, `skills/<name>/SKILL.md` |
| `streamlit/` | Web chat; each skill's `vista.toml` says how to draw its results | `app.py`, `vistas.py` |
| `tests/` | Tests on small synthetic graphs and a fake model; no API keys | `test_alertas.py`, `test_agente.py`, `test_app.py` |
| `configuracion.toml` | All thresholds | |

How a question flows: the user asks in `streamlit/app.py` → the agent reads the `SKILL.md` of the
matching question type, which unlocks one tool (`agente/herramientas.py`) → the tool runs a query
from `grafo/alertas.py` on the read-only graph → the result goes back to the model for the answer
and to `streamlit/vistas.py`, which draws the cards, charts and graph view from the data.

| Spanish | English |
|---|---|
| señal (para revisar) | signal (to review) |
| entidad / proveedor / proceso / contrato | public agency / supplier / procurement process / contract |
| oferta, oferente | bid, bidder |
| vinculados | linked (sharing a contact or legal representative) |
| antecedente de sanción | prior sanction record |
| fraccionamiento | contract splitting |
| concentración | concentration |
| ficha | card (one signal case) |
| vista | view (how the UI draws a result) |
| prioridad (alta / media / baja) | review priority (high / medium / low) |
| herramienta | tool |
| consulta | query |

## About the data

Contracts from SECOP II signed in 2025 by agencies in Cundinamarca with companies, their
procurement processes and the bids they received ([datos.gov.co](https://www.datos.gov.co): contracts
`jbjy-vk9h`, processes `p6dx-8zbt`, bids `wi7w-2nvm`, registered suppliers `qmzu-gj57`, sanctions
`4n4q-k399`). Only 2025, because the bids dataset starts on 2024-12-31.

Sanctions come from the SECOP I "Multas y Sanciones" dataset, which records almost nothing after
2022. The radar counts all of them, with their date and age: a **prior sanction record**, not an
active sanction.

Consortia that bid without a tax ID (69 bidders, 1,122 bids) can't be linked to a supplier and
are left out.

## AI and third-party tools

Full record (in Spanish) in [`USO_DE_IA.md`](USO_DE_IA.md).

| Tool | Used for |
|---|---|
| Claude Code (Claude Sonnet 5.5, Fable 5.2, Opus 5.5) | Writing and reviewing code, reading the Relate docs |
| OpenAI `text-embedding-3-small` (reduced to 768 dims) | Vector of each contract's description and of free-text searches |
| OpenAI chat model (`OPENIA_LLM_MODEL`, default `gpt-6-luna`) | The agent |
| Relate (`relate-db` 1.0.1) | Embedded graph database, Cypher, vector and full-text search |
| `deepagents`, LangGraph, `langchain-openai` | Agent loop, conversation memory, skills |
| Streamlit, Altair | Web UI and charts |
| `neo4j-viz` (via `relate.viz`) | Interactive graph views |
| uv, numpy, PyYAML | Environment, vector cache, skill headers |
| datos.gov.co (SECOP II, Multas y Sanciones) | Colombian open procurement data |

Only public contract descriptions and the user's questions are sent to OpenAI; no personal names,
IDs or contacts.
