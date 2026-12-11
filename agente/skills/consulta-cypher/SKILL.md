---
name: consulta-cypher
description: Consulta libre de solo lectura al grafo con Cypher. Úsala para preguntas que ninguna otra skill responde - conteos, rankings, totales por entidad o proveedor, modalidades, procesos y oferentes, modificaciones, supervisores, recorridos puntuales entre nodos. Si la pregunta es una de las señales (vínculos, oferentes, sanciones, fraccionamiento, concentración) o una búsqueda por tema, usa esa skill.
allowed-tools: consultar_grafo
metadata:
  include_tools: consultar_grafo
---

# Consulta Cypher al grafo

## Cuándo usarla

- Preguntas de datos que no son una señal: "¿cuántos contratos firmó Zipaquirá?", "¿qué entidades
  contrataron más en 2025?", "¿cuántos oferentes tuvo este proceso?", "¿quién supervisa este contrato?".
- Antes, revisa si alguna otra skill responde la pregunta: las señales traen reglas, prioridades y
  advertencias que una consulta libre no tiene.
- Una consulta por llamada. Si falla, la herramienta explica por qué: corrígela y vuelve a intentar
  (máximo dos veces); si sigue fallando, dilo.

## Dialecto (Relate, openCypher; no es Neo4j)

- Solo lectura: `MATCH`, `OPTIONAL MATCH`, `WITH`, `UNWIND`, `WHERE`, `RETURN`, `ORDER BY`, `LIMIT`,
  subconsultas `EXISTS { ... }` y `CALL () { ... }`. Nada de `CREATE`, `MERGE`, `SET` ni `DELETE`.
- `LIMIT` obligatorio (máximo 50 filas). Para totales usa agregaciones (`count`, `sum`, `avg`,
  `collect`) y devuelve pocas filas.
- Sin APOC ni GDS. `id()` está obsoleto: usa `elementId(n)` si necesitas un id.
- El grafo está en inglés (etiquetas, relaciones y propiedades); los valores de SECOP (nombres,
  objetos, modalidad, estado) siguen en español, tal como se publican.
- Fechas: `Contract.signed_on`, `Tender.published_on` y `Sanction.date` son `date`; compáralas con
  `date('2025-06-01')`. Diferencia en días: `duration.inDays(a, b).days`.
- Busca nombres sin acentos ni mayúsculas exactas con `toLower(a.name) CONTAINS 'zipaquir'` (los
  nombres pueden traer o no tildes: usa una parte sin la vocal acentuada).
- Devuelve propiedades con alias en inglés (`RETURN a.name AS agency, count(c) AS contracts`), no
  nodos completos, salvo que necesites todas sus propiedades.
- Incluye `secop_url` cuando devuelvas contratos o procesos concretos.

## Modelo del grafo

Nodos y propiedades consultables:

- `Agency {agency_id (NIT), name, government_level}`: entidad pública
- `Tender {id, procedure_id, reference, name, procurement_method, base_price, published_on, year, lot_count, status, bidder_count, secop_url, invited_suppliers, responses, views, bids_received_at, responses_opened_at, awarded_at, awarded_value, duration, duration_unit}`: proceso de contratación
- `Contract {id, description, value, signed_on, year, procurement_method, status, secop_url, entity_id (NIT de la entidad), days_added, amount_paid, amount_invoiced, amount_pending, advance_payment, start_date, end_date, duration, settled, contract_type, sector, branch, main_category, method_justification, awarded_to_consortium}`
- `Supplier {name, document_id (NIT), secop_code, document_type, created_on, company_type, is_sme, is_consortium}`: proveedor (persona jurídica); los consorcios y uniones temporales tienen además la etiqueta `Consortium` y `natural_person_members`.
- `Amendment {id, type, contract_value, days_extended, purpose, status, approved_at, version}`: modificación
- `Official {document_masked, document_type, name}`: funcionario
- `LegalRepresentative {name, document_type, document_masked, is_company, has_document}`
- `Contact {contact_type, value_masked, is_intermediary, supplier_count}` (tipo: `email`, `phone` o `address`; `is_intermediary` = contacto de gestor)
- `Sanction {id, date, amount, reason, url}`: antecedente de sanción
- `Municipality {code, name, department}`

Relaciones:

- `(Agency)-[:LOCATED_IN]->(Municipality)` y `(Supplier)-[:LOCATED_IN]->(Municipality)`
- `(Agency)-[:PUBLISHED]->(Tender)-[:RESULTED_IN]->(Contract)`
- `(Agency)-[:AWARDED]->(Contract)-[:AWARDED_TO]->(Supplier)`
- `(Supplier)-[:BID_ON {bid_id, value, date, direct_invitation}]->(Tender)`
- `(Supplier)-[:APPLIED_TO {date}]->(Tender)` (manifestó interés o se presentó)
- `(Contract)-[:HAS_AMENDMENT]->(Amendment)`
- `(Supplier)-[:MEMBER_OF {share, is_leader}]->(Supplier:Consortium)`
- `(Official)-[:SUPERVISES]->(Contract)` y `(Official)-[:AUTHORIZES_SPENDING]->(Contract)`
- `(LegalRepresentative)-[:REPRESENTS {contracts}]->(Supplier)`
- `(Supplier)-[:HAS_CONTACT]->(Contact)`
- `(Supplier)-[:HAS_SANCTION_RECORD]->(Sanction)`

Solo hay contratos de 2025 con personas jurídicas; los totales por entidad no incluyen lo contratado
con personas naturales. Dilo cuando des un total.

## Ejemplos

```cypher
MATCH (a:Agency)-[:AWARDED]->(c:Contract)
WHERE toLower(a.name) CONTAINS 'zipaquir'
RETURN a.name AS agency, count(c) AS contracts, sum(c.value) AS value ORDER BY value DESC LIMIT 10
```

```cypher
MATCH (t:Tender {id: 'CO1.BDOS.7309692'})<-[b:BID_ON]-(s:Supplier)
RETURN s.name AS supplier, b.value AS bid_value, t.bidder_count AS bidders, t.secop_url AS secop LIMIT 50
```

La herramienta no recibe parámetros: escribe los valores literales en la consulta, entre comillas.

## Privacidad

Los documentos de personas, los hashes y los vectores salen como "[hidden]" u omitidos: no intentes
obtenerlos de otra forma. Muestra solo `document_masked` y `value_masked`.

## Cómo responder

- La interfaz muestra la consulta y su tabla. Resume el resultado en pocas frases y di qué recorrido
  del grafo usaste (por ejemplo, Agency → Contract → Supplier).
- Si `truncado` es verdadero, di que hay más filas y cuál es el criterio de orden.
- Un dato no es una señal: no lo califiques como irregular.
