# Diccionario de datos del grafo

Modelo objetivo descrito en `docs/schema_domain.md`. Para cada propiedad se indica tipo en Relate, origen (conjunto y columna real de datos.gov.co, ver `ingesta/columnas.md`), transformación y reglas de privacidad.

Desde el 2026-12-09 las etiquetas, relaciones y propiedades del grafo están en inglés (el jurado del hackathon habla inglés); cada nodo indica entre paréntesis su nombre anterior en español. Los CSV limpios conservan los nombres en español y `grafo/cargar.py` traduce columna → propiedad. Los valores que vienen de SECOP (nombres, objetos, modalidad, estado) siguen en español.

Conjuntos de origen:

| Sigla | Conjunto | Id |
| --- | --- | --- |
| CE | SECOP II - Contratos Electrónicos (Cundinamarca, firmados en 2025) | `jbjy-vk9h` |
| MS | Multas y Sanciones SECOP I | `4n4q-k399` |
| PR | SECOP II - Proveedores Registrados | `qmzu-gj57` |
| PC | SECOP II - Procesos de Contratación | `p6dx-8zbt` |
| OF | SECOPII - Ofertas Por Proceso 2025_2026 (registros desde el 2024-12-31; 2023-2024 en `b28v-edj8`, antes en `bpan-xvj3`) | `wi7w-2nvm` |
| PP | Proponentes por Proceso SECOP II | `hgi6-6wh3` |
| GP | Grupos de Proveedores - SECOP II (consorcios y uniones temporales) | `ceth-n4bn` |
| MO | SECOP II - Modificaciones a contratos | `u8cx-r425` |
| AD | SECOP II - Adiciones (subconjunto de MO; solo aporta el tipo) | `cb9c-h8sn` |

Convenciones:

- **Clave**: propiedad con constraint de unicidad; las cargas hacen `MERGE` sobre ella.
- **Obligatoria**: sí = nunca nula en el grafo; no = puede faltar (Relate no guarda propiedades nulas).
- **Técnica**: no es parte del dominio, pero la necesitan los índices o las consultas.
- Documento normalizado (`ingesta/normalizar.py::normalizar_nit`): solo dígitos, sin dígito de verificación (un NIT de 10 dígitos que empieza por 8 o 9 pierde el último).
- Hash (`ingesta/privacidad.py::hash_valor`): HMAC-SHA256 truncado a 32 hex, con secreto fuera del repositorio. Parcial: versión enmascarada para mostrar.

## Resumen del modelo

```
(:Agency)-[:LOCATED_IN]->(:Municipality)
(:Agency)-[:AWARDED]->(:Contract)
(:Agency)-[:PUBLISHED]->(:Tender)
(:Tender)-[:RESULTED_IN]->(:Contract)
(:Supplier)-[:BID_ON]->(:Tender)
(:Supplier)-[:APPLIED_TO]->(:Tender)
(:Contract)-[:AWARDED_TO]->(:Supplier)
(:Contract)-[:HAS_AMENDMENT]->(:Amendment)
(:Supplier)-[:MEMBER_OF]->(:Supplier:Consortium)
(:Official)-[:SUPERVISES]->(:Contract)
(:Official)-[:AUTHORIZES_SPENDING]->(:Contract)
(:LegalRepresentative)-[:REPRESENTS]->(:Supplier)
(:Supplier)-[:HAS_SANCTION_RECORD]->(:Sanction)
(:Supplier)-[:HAS_CONTACT]->(:Contact)
(:Supplier)-[:LOCATED_IN]->(:Municipality)
```

Un consorcio o unión temporal es un `Supplier` con la etiqueta adicional `Consortium` (doble etiqueta, comprobada en Relate 1.0.1): las consultas sobre `Supplier` lo siguen encontrando, y `MATCH (g:Consortium)` filtra solo los consorcios.

## Nodos

### Agency (`Entidad`)

Entidad estatal que adjudica contratos. Una por NIT.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `agency_id` | texto | sí, **clave** | CE `nit_entidad` | Documento normalizado. Se descartan contratos sin NIT de entidad. |
| `name` | texto | sí | CE `nombre_entidad` | Mayúsculas y espacios limpios; si varía entre contratos, el valor más frecuente. |
| `government_level` | texto | sí | CE `orden` | Nacional, Territorial, etc. Valor más frecuente. |

### Tender (`Proceso`)

Proceso de contratación publicado por una entidad en SECOP II: la convocatoria a la que se presentan ofertas y de la que salen uno o más contratos (uno por lote). Se crea uno por cada `proceso_de_compra` distinto de los contratos cargados; también los de contratación directa, que no tienen ofertas.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `id` | texto | sí, **clave** | PC `id_del_portafolio` = CE `proceso_de_compra` = OF `id_del_proceso_de_compra` | Formato `CO1.BDOS.n`. Es el identificador que comparten contratos y ofertas. |
| `procedure_id` | texto | no | PC `id_del_proceso` | Formato `CO1.REQ.n`. Enlace con Proponentes por Proceso (`hgi6-6wh3`) si después se cubre 2024. |
| `reference` | texto | no | PC `referencia_del_proceso` | Código interno de la entidad (`CD-078-2024`). |
| `name` | texto | no | PC `nombre_del_procedimiento` | Texto limpio; cédulas enmascaradas como en `Contract.description`. |
| `procurement_method` | texto | sí | PC `modalidad_de_contratacion` (respaldo: CE) | Mismos valores que `Contract.procurement_method`. |
| `base_price` | entero o decimal | no | PC `precio_base` | Presupuesto oficial del proceso. Base para comparar ofertas. |
| `published_on` | fecha (`date`) | no | PC `fecha_de_publicacion_del` | Solo la fecha (se descarta la hora). |
| `year` | entero | no | derivado de `published_on` | |
| `lot_count` | entero | no | PC `numero_de_lotes` | `0` = sin lotes (un solo contrato). |
| `status` | texto | no | PC `estado_del_procedimiento` | Seleccionado, Evaluación, Desierto, etc. |
| `bidder_count` | entero | sí, técnica | calculado de OF y PP | Proveedores distintos con oferta (OF) o como proponentes (PP), **incluidas personas naturales** (que no tienen nodo). Se identifican por documento, si no por código y, si tampoco hay código (consorcios con NIT y código `No definido`), por nombre: el nombre solo se usa para contar, nunca crea relaciones. `0` si no hay ninguno registrado. |
| `secop_url` | texto (URL) | no | PC `urlproceso.url` | Enlace a la publicación del proceso. |
| `invited_suppliers` | entero | no | PC `proveedores_invitados` | Solo tiene datos en ~11 % de los procesos (el resto, `0`). |
| `responses` | entero | no | PC `respuestas_al_procedimiento` | Respuestas recibidas según SECOP; puede diferir de `bidder_count`. |
| `views` | entero | no | PC `visualizaciones_del` | Veces que se vio el proceso. Un proceso competitivo con pocas visualizaciones tuvo poca difusión. |
| `bids_received_at` | fecha y hora (`localdatetime`) | no | PC `fecha_de_recepcion_de` | Cierre de recepción de respuestas. Con `published_on` da los días disponibles para ofertar. ~68 % con dato. |
| `responses_opened_at` | fecha y hora (`localdatetime`) | no | PC `fecha_de_apertura_de_respuesta` | Apertura de las ofertas. |
| `awarded_at` | fecha y hora (`localdatetime`) | no | PC `fecha_adjudicacion` | ~42 % con dato. |
| `awarded_value` | entero o decimal | no | PC `valor_total_adjudicacion` | Valor inicial adjudicado; `0` de la fuente pasa a nulo. Base para comparar con `Contract.value` (valor actual, ya con adiciones). |
| `duration` | entero | no | PC `duracion` | Se lee junto con `duration_unit`. |
| `duration_unit` | texto | no | PC `unidad_de_duracion` | `día(s)`, `Mes(es)`, `Año(s)`. |

No se usa `proveedores_que_manifestaron`: vale `0` en todas las filas de una muestra de 386.

Carga completa de 2025: 9.572 procesos para 9.699 contratos, todos encontrados en PC; 5.226 con ofertas y 2.545 con 2 o más oferentes. En la muestra previa de 300 contratos, 288 procesos generaban un contrato y 12 entre 2 y 12 (con lotes, salvo un caso de 12 contratos sin explicar).

Calidad de PC: un mismo `id_del_portafolio` puede tener **varias filas** (una por publicación o fase, con distinto `id_del_proceso`; 1.643 procesos en 2025). Se toma la fila con `fecha_de_publicacion_del` más reciente.

### Contract (`Contrato`)

Contrato electrónico firmado en 2025. Uno por `id_contrato`.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `id` | texto | sí, **clave** | CE `id_contrato` | Si se repite, se conserva la fila con `ultima_actualizacion` más reciente. |
| `description` | texto | sí (puede ser `''`) | CE `objeto_del_contrato` | Texto limpio; las cédulas que aparezcan dentro se enmascaran. Es lo único que se vectoriza. |
| `value` | entero o decimal | sí | CE `valor_del_contrato` | Pesos colombianos. Se conservan valores cero o negativos (quedan contados en el informe). |
| `signed_on` | fecha (`date`) | sí, índice | CE `fecha_de_firma` | ISO `AAAA-MM-DD`. Sin fecha el contrato se descarta. |
| `year` | entero | sí | derivado de `signed_on` | 2025 (alcance actual). Filtro del índice vectorial. |
| `procurement_method` | texto | sí | CE `modalidad_de_contratacion` | Contratación directa, mínima cuantía, licitación, etc. |
| `status` | texto | sí | CE `estado_contrato` | Estado en SECOP al momento de la descarga. |
| `secop_url` | texto (URL) | sí | CE `urlproceso.url` | Enlace al proceso original; toda alerta lo muestra. |
| `embedding` | vector(768, FLOAT32) | no | OpenAI `text-embedding-3-small` sobre `description`, reducido a 768 (primeros 768 valores renormalizados) | Sin prefijos ni otros campos. Falta si `description` está vacío o no hubo clave ni caché. |
| `entity_id` | texto | sí, técnica | copia de `Agency.agency_id` | Filtro dentro del `SEARCH` vectorial (solo admite propiedades del propio nodo). |
| `description_search` | texto | sí, técnica | derivado de `description` | Copia sin acentos para el índice de texto completo (Relate no quita acentos). |
| `tender_id` | texto | sí, técnica | CE `proceso_de_compra` | Copia de `Tender.id`. Contratos sin proceso `CO1.*` se descartan (`sin_proceso` en descartes). |
| `days_added` | entero | no | CE `dias_adicionados` | Días de prórroga acumulados. |
| `amount_paid` | entero o decimal | no | CE `valor_pagado` | Pesos. |
| `amount_invoiced` | entero o decimal | no | CE `valor_facturado` | Pesos. |
| `amount_pending` | entero o decimal | no | CE `valor_pendiente_de_pago` | Pesos. |
| `advance_payment` | entero o decimal | no | CE `valor_de_pago_adelantado` | Pesos (anticipo). |
| `start_date` | fecha (`date`) | no | CE `fecha_de_inicio_del_contrato` | Solo la fecha. |
| `end_date` | fecha (`date`) | no | CE `fecha_de_fin_del_contrato` | Solo la fecha; refleja las prórrogas. |
| `duration` | texto | no | CE `duraci_n_del_contrato` | Tal como viene (`2 Mes(es)`, `15 Dia(s)`). |
| `settled` | booleano | no | CE `liquidaci_n` | `Si`/`No` → `true`/`false`. |
| `contract_type` | texto | no | CE `tipo_de_contrato` | Prestación de servicios, Obra, Suministros, Decreto 092 de 2017... |
| `sector` | texto | no | CE `sector` | Sector de la entidad. |
| `branch` | texto | no | CE `rama` | Ejecutivo, Legislativo, Corporación Autónoma... |
| `main_category` | texto | no | CE `codigo_de_categoria_principal` | Código UNSPSC tal como viene (`V1.80111600`). |
| `method_justification` | texto | no | CE `justificacion_modalidad_de` | Causal declarada (p. ej. "Presupuesto inferior al 10% de la menor cuantía"). |
| `awarded_to_consortium` | booleano | no | CE `es_grupo` | `true` si se adjudicó a un consorcio o unión temporal. |

En todas las columnas de texto nuevas, `No definido` pasa a nulo. Los nombres del supervisor y del ordenador del gasto no son propiedades del contrato: están en `Official`.

### Supplier (`Proveedor`)

Contratista adjudicado, oferente, proponente o integrante de un consorcio. Solo personas jurídicas (NIT de 9 dígitos que empieza por 8 o 9) y consorcios o uniones temporales; los contratos y ofertas de personas naturales se descartan en la ingesta. Un oferente que nunca ganó también es `Supplier`, sin `AWARDED_TO`.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `document_id` | texto | sí, **clave** | CE `documento_proveedor` / OF `nit_del_proveedor` / PP `nit_proveedor` / GP `nit_participante` | Documento normalizado. Es NIT de empresa: se guarda en claro. Un consorcio sin NIT jurídico en ninguna fuente usa `GRUPO-<codigo_grupo>`. |
| `secop_code` | texto | no | CE `codigo_proveedor` / OF `c_digo_proveedor` / PP `codigo_proveedor` / PR `codigo` / GP `codigo_grupo` o `codigo_participante` | Código del proveedor en SECOP II. Enlaza ofertas y proponentes con NIT `No Definido` (consorcios, uniones temporales). |
| `document_type` | texto | sí | CE `tipodocproveedor` | `NIT`; `Código SECOP` para el consorcio con clave `GRUPO-*`. |
| `is_consortium` | booleano | sí | derivado de GP | `true` si es consorcio o unión temporal (tiene además la etiqueta `Consortium`). |
| `name` | texto | sí | CE `proveedor_adjudicado` | Nombre saneado; si varía, el más frecuente. |
| `created_on` | fecha (`date`) | no | PR `fecha_creacion` | Fecha de registro del proveedor en SECOP II. Solo si el NIT está en PR. |
| `company_type` | texto | no | PR `tipo_empresa` | Solo si el NIT está en PR. |
| `is_sme` | booleano | no | PR `espyme` (respaldo: CE `es_pyme`) | `Si`/`No` → `true`/`false`; otro valor queda nulo. |

### Consortium (`Consorcio`) (etiqueta adicional de `Supplier`)

Consorcio o unión temporal que aparece en el alcance: adjudicado en un contrato, oferente o proponente. Se descargan de GP solo los grupos cuyo `codigo_grupo` está en contratos, ofertas o proponentes de Cundinamarca 2025, con todos sus integrantes.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `document_id` | texto | sí, **clave** (la de `Supplier`) | GP `nit_grupo` / CE `documento_proveedor` / OF / PP / PR `nit` / `codigo_grupo` | El primer NIT jurídico **que no sea de un integrante**: `nit_grupo` y luego los NIT con que aparece el código en CE, OF, PP o PR. Si no hay, `GRUPO-<codigo_grupo>` (`ingesta/limpiar.py::clave_grupo`). GP trae `No Definido`, `0000`, `NNA`, cédulas y, en 253 grupos, el NIT del líder: usarlo fundiría el consorcio con una de sus empresas. En 2025, 326 consorcios tienen NIT propio y 1.763 usan `GRUPO-*`; las otras fuentes nunca aportan un NIT distinto. |
| `name` | texto | sí | GP `nombre_grupo` (respaldo: el nombre en CE u OF) | Nombre saneado. |
| `company_type` | texto | no | GP `tipo_empresa_grupo` | `Consorcio`, `Unión Temporal`. |
| `natural_person_members` | entero | sí, técnica | calculado de GP | Integrantes que son personas naturales: no tienen nodo, solo se cuentan. |

Solo se toman los grupos de tipo `Consorcio` o `Unión Temporal`; las 26 filas de GP con otro tipo (SAS, entidad estatal...) se ignoran.

**El código del grupo manda sobre el NIT.** Un contrato, oferta o proponente cuyo código de proveedor (CE `codigo_proveedor`, OF `c_digo_proveedor`, PP `codigo_proveedor`) es un `codigo_grupo` se asigna al consorcio aunque traiga un NIT: en 2025, 618 ofertas y 7 contratos traían el NIT de otra empresa, casi siempre el del líder del consorcio. Así se recuperan 19 contratos que antes se descartaban por no tener NIT jurídico y 205 ofertas sin NIT jurídico. En 240 contratos ofertó el consorcio pero el contrato quedó a nombre de una de sus empresas (sobre todo aseguradoras en unión temporal): el vínculo se ve por `(ganador)-[:MEMBER_OF]->(consorcio)-[:BID_ON]->(proceso)`.

### Amendment (`Modificacion`)

Modificación de un contrato registrada en SECOP II (adición, prórroga, suspensión, cesión, terminación...). Una por identificador `CO1.CTRMOD.n`. AD es un subconjunto de MO (514 de 516 identificadores coinciden en una muestra): de AD solo se toma `tipo`; si un identificador está solo en AD, el nodo se crea con lo que AD trae.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `id` | texto | sí, **clave** | MO `identificador_modificacion` = AD `identificador` | `CO1.CTRMOD.n`. |
| `type` | texto | no | AD `tipo` | Modificacion General, Adicion en el valor, Suspensión, Reactivación, Conclusion, Cesion, No definido. |
| `contract_value` | entero o decimal | no | MO `valor_modificacion` | **Valor del contrato en esa versión**, no el monto agregado: la última modificación publicada coincide con el valor actual del contrato en 263 de 275 casos. No se deriva un monto agregado porque `version` no ordena las versiones de forma fiable (se repite y los valores suben y bajan). |
| `days_extended` | entero | no | MO `dias_extendidos` | Días de prórroga de esa modificación. |
| `purpose` | texto | no | MO `proposito_modificacion` (respaldo: AD `descripcion`) | Texto limpio; cédulas enmascaradas como en `Contract.description`. |
| `status` | texto | no | MO `estado_modificacion` | Publicado, Cancelado, Rechazado por el Proveedor, En Edición... Las consultas de alerta usan solo `Publicado` o `Aprobado`. |
| `approved_at` | fecha y hora (`localdatetime`) | no | MO `fecha_de_aprobacion` (respaldo: AD `fecharegistro`) | Orden cronológico de las modificaciones. |
| `version` | entero | no | MO `numero_version` | Solo referencia; no sirve para ordenar. |

### Official (`Funcionario`)

Persona que supervisa un contrato o que ordena su gasto, según CE. Solo se crea si tiene número de documento: un funcionario sin documento no tiene nodo y se cuenta en el informe (el nombre nunca une contratos).

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `document_id` | texto | sí, **clave** | CE `n_mero_de_documento_supervisor` / `n_mero_de_documento_ordenador_del_gasto` | `hash_valor("cedula", dígitos)`: **el mismo hash que el `LegalRepresentative` persona**, así que un documento que aparece como funcionario y como representante se detecta comparando `document_id`. Nunca en claro. |
| `document_masked` | texto | sí | derivado | Últimos 4 dígitos (`******1234`). |
| `document_type` | texto | no | CE `tipo_de_documento_supervisor` / `tipo_de_documento_ordenador_del_gasto` | Cédula de Ciudadanía (también `Citizenship Identification`), Otro, NIT de persona natural. |
| `name` | texto | sí | CE `nombre_supervisor` / `nombre_ordenador_del_gasto` | Valor más frecuente. Solo evidencia, como el nombre del representante. |

Casos (`ingesta/limpiar.py::clasificar_funcionario`): documento de persona (cédula, extranjería, pasaporte, Otro, NIT que no es de persona jurídica) → nodo con hash; número con forma de NIT de persona jurídica (9 dígitos que empiezan por 8 o 9), **sea cual sea el tipo declarado** → se descarta (suele ser el NIT de la entidad escrito como cédula; un funcionario es una persona y ese nodo uniría contratos sin relación; 45 supervisores y 160 ordenadores en 2025); `No definido` o sin dígitos → sin nodo. En una muestra de 300 contratos, 78 % traen documento de supervisor y 84 % de ordenador del gasto.

### LegalRepresentative (`RepresentanteLegal`)

Persona o empresa que figura como representante legal del proveedor en algún contrato. Se crea según el tipo y el número de documento (`ingesta/limpiar.py::clasificar_representante`; los conteos reales están en `datos/limpio/informe.md`):

| Caso en CE | Contratos 2025 | Qué se hace |
| --- | --- | --- |
| Cédula de ciudadanía, cédula de extranjería, pasaporte u "Otro" | 1.566 | Nodo de **persona**: documento como hash. |
| `NIT` igual al NIT del proveedor | 548 | **Se descarta**: error de diligenciamiento (la empresa se pone a sí misma); uniría al proveedor consigo mismo. |
| `NIT` de **otra** persona jurídica (9 dígitos, empieza por 8 o 9) | 49 | Nodo de **empresa**: NIT en claro. |
| `NIT` que no es de persona jurídica (no empieza por 8 o 9) | 11 | Nodo de **persona**: es el NIT de una persona natural, que coincide con su cédula. Documento como hash, igual que una cédula. |
| Sin tipo de documento ("Sin Descripcion"), tarjeta de identidad o número vacío, **con nombre** distinto al del proveedor | 6.786 | Nodo **sin documento** (decisión del 2026-11-16): clave `hash("representante_sin_documento", NIT del proveedor + nombre)`, así que es propio de ese proveedor y el mismo nombre nunca une a dos. `con_documento = false`. |
| Sin número ni nombre utilizable, o nombre igual al del proveedor | 739 | No crea nodo. |

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `document_id` | texto | sí, **clave** | CE `identificaci_n_representante_legal` | **Persona:** hash HMAC de los dígitos, nunca en claro. **Empresa:** NIT normalizado, en claro (dato público). **Sin documento:** hash del NIT del proveedor y el nombre. No chocan: el hash tiene 32 caracteres hexadecimales y el NIT, 9 dígitos. |
| `document_masked` | texto | no | derivado del documento | Persona: últimos 4 dígitos visibles (`******1234`). Empresa: el NIT completo. Sin documento: vacío. Es lo que se muestra. |
| `document_type` | texto | no | CE `tipo_de_identificaci_n_representante_legal` | Cédula de Ciudadanía, Cédula de Extranjería, Pasaporte, Otro o NIT. Vacío si no tiene documento. |
| `is_company` | booleano | sí | derivado | `true` si es NIT de persona jurídica. Las alertas y la interfaz lo usan para decir "empresa que representa a..." en vez de "persona". |
| `has_document` | booleano | sí | derivado | `false` para el representante sin documento. La alerta de representante compartido solo usa `true`. |
| `name` | texto | sí | CE `nombre_representante_legal` | Valor más frecuente. Solo evidencia: el nombre nunca crea relaciones ni une nodos. |

Notas:

- El hash de una persona se calcula igual venga como cédula o como NIT de persona natural (`hash_valor("cedula", dígitos)`), para que sea el mismo nodo. Falta verificar con datos si esos NIT traen dígito de verificación al final; si es así, hay que quitarlo antes del hash.
- Si el NIT de una empresa representante también es un `Supplier`, los dos nodos comparten `document_id`. El agente puede cruzarlos por ese valor; no se crea relación entre ellos.

### Contact (`Contacto`)

Correo, teléfono o dirección declarado por el proveedor. Un nodo por valor normalizado, compartido entre los proveedores que lo declaran.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `id` | texto (hash) | sí, **clave** | PR `correo`, `telefono` o `direccion` | Hash HMAC de `tipo:valor normalizado`. El valor real nunca se guarda. |
| `contact_type` | texto | sí, índice | según la columna | `email`, `phone` o `address` (en el CSV limpio, `correo`, `telefono` o `direccion`; `grafo/cargar.py::TIPOS_CONTACTO` los traduce). Fuerza de la señal: email > phone > address. |
| `value_masked` | texto | sí | derivado | Correo: `a***@dominio.com`; teléfono: `310*****67`; dirección: dos primeras palabras + `***`. |
| `supplier_count` | entero | sí, técnica | calculado al cargar | Número de proveedores que comparten el contacto. |
| `is_intermediary` | booleano | sí | calculado al cargar | `supplier_count > umbral_gestor` (`configuracion.toml`, hoy 5). Los gestores se excluyen de la alerta. |

Normalización previa al hash: correo en minúsculas; teléfono solo dígitos sin indicativo 57; dirección con abreviaturas unificadas (CALLE → CL, CARRERA → KR...). Valores como "NO PROVISTO" o "NO APLICA" se descartan.

### Sanction (`Sancion`)

Multa o sanción registrada en SECOP I contra un proveedor del grafo. Se presenta siempre como "antecedente de sanción".

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `id` | texto | sí, **clave** | MS `nit_entidad`, `numero_de_resolucion`, `documento_contratista` | `{nit entidad}-{resolución}-{documento}`. |
| `date` | fecha (`date`) | sí | MS `fecha_de_firmeza` (respaldo: `fecha_de_publicacion`) | Sin ventana de tiempo: cuentan todas las sanciones. |
| `amount` | entero o decimal | sí | MS `valor_sancion` | 0 si viene vacío. |
| `reason` | texto | sí | MS `numero_de_resolucion`, `numero_de_contrato`, `nombre_entidad` | `Resolución X (contrato Y) de ENTIDAD`. |
| `url` | texto (URL) | no | MS `ruta_de_proceso` | Enlace a la fuente. |

Se excluyen los registros de prueba (entidad con "PRUEBA" en el nombre) y las sanciones de documentos que no son proveedores del grafo.

### Municipality (`Ciudad`)

Municipio donde se ubica una entidad o un proveedor.

| Propiedad | Tipo | Oblig. | Origen | Transformación / notas |
| --- | --- | --- | --- | --- |
| `code` | texto | sí, **clave** | derivado de departamento + nombre | Los conjuntos no traen código DIVIPOLA. Clave: `DEPARTAMENTO_MUNICIPIO` sin acentos, en mayúsculas (`CUNDINAMARCA_FUSAGASUGA`). |
| `name` | texto | sí | CE `ciudad` (entidades) / PR `municipio` (proveedores) | Nombre limpio. |
| `department` | texto | sí | CE `departamento` / PR `departamento` | |

## Relaciones

| Relación | Origen → destino | Cardinalidad | Propiedades | Se crea a partir de |
| --- | --- | --- | --- | --- |
| `LOCATED_IN` | Agency → Municipality | N:1 | — | CE `ciudad` + `departamento` (valor más frecuente por entidad). |
| `AWARDED` | Agency → Contract | 1:N | — | CE `nit_entidad` del contrato. Atajo: equivale a `PUBLISHED` + `RESULTED_IN`. |
| `PUBLISHED` | Agency → Tender | 1:N | — | PC `nit_entidad` normalizado (respaldo: la entidad del contrato). |
| `RESULTED_IN` | Tender → Contract | 1:N (96 % 1:1) | — | CE `proceso_de_compra` = PC `id_del_portafolio`. |
| `BID_ON` | Supplier → Tender | N:M | `bid_id`: texto, clave de carga (OF `identificador_de_la_oferta`); `value`: número (OF `valor_de_la_oferta`); `date`: fecha y hora (OF `fecha_de_registro`); `direct_invitation`: booleano (OF `invitacion_directa`, `Si`/`No`) | OF, deduplicado por `identificador_de_la_oferta`. El proveedor se identifica por NIT normalizado o, si es `No Definido`, por `c_digo_proveedor`. Solo personas jurídicas. |
| `APPLIED_TO` | Supplier → Tender | N:M | `date`: fecha (PP `fecha_publicaci_n`) | PP, deduplicado por (proceso, proveedor). PP `id_procedimiento` (`CO1.REQ`) se traduce a `Tender.id` con **todas** las filas de PC (`id_del_proceso` → `id_del_portafolio`), no solo la elegida. Proveedor por NIT o por código, como en `BID_ON`. Solo personas jurídicas y consorcios. Coincide en gran parte con `BID_ON` (en una muestra, 296 de 344 filas ya estaban en OF). |
| `AWARDED_TO` | Contract → Supplier | N:1 | — | CE `documento_proveedor` normalizado. |
| `HAS_AMENDMENT` | Contract → Amendment | 1:N | — | MO/AD `id_contrato`. Solo contratos del grafo. |
| `MEMBER_OF` | Supplier → Supplier:Consortium | N:M | `share`: decimal, porcentaje (GP `participacion`); `is_leader`: booleano (GP `es_lider_del_grupo`, `Verdadero`/`Falso`) | GP, solo integrantes personas jurídicas (`nit_participante`). |
| `SUPERVISES` | Official → Contract | 1:N | — | CE documento del supervisor. |
| `AUTHORIZES_SPENDING` | Official → Contract | 1:N | — | CE documento del ordenador del gasto. |
| `REPRESENTS` | LegalRepresentative → Supplier | N:M (sin documento: 1:1) | `contracts`: entero, número de contratos en que figura como representante de ese proveedor | CE documento del representante (hash si es persona, NIT si es empresa) + documento del proveedor. Nunca se crea si el representante tiene el mismo NIT que el proveedor. |
| `HAS_SANCTION_RECORD` | Supplier → Sanction | 1:N | — | MS `documento_contratista` normalizado. |
| `HAS_CONTACT` | Supplier → Contact | N:M | — | PR del mismo NIT. Un contacto con más de un proveedor es una señal de vínculo. |
| `LOCATED_IN` | Supplier → Municipality | N:1 | — | PR `municipio` + `departamento`. Solo si el NIT está en PR. |

### Notas sobre `BID_ON`

- **Cobertura:** OF solo tiene ofertas registradas desde el 2024-12-31. El análisis de oferentes aplica a contratos de 2025, y aun así un proceso publicado a finales de 2024 puede quedar sin ofertas. En la muestra de 300 contratos de 2025, 178 procesos tenían ofertas: todos los competitivos menos 3 licitaciones públicas.
- **Duplicados:** OF repite cada oferta muchas veces (descarga de 2025: 252.324 filas para 16.489 ofertas, 15 por oferta). La descarga deduplica por `identificador_de_la_oferta`.
- **Consorcios:** las ofertas cuyo `c_digo_proveedor` es un `codigo_grupo` de GP se asignan al `Supplier:Consortium`, traigan o no NIT (1.148 en 2025). Quedan sin resolver 1.159 ofertas que no traen ni NIT ni código (`No definido` en los dos; solo el nombre, p. ej. "CONSORCIO RAL 24"): no se cargan, pero cuentan en `bidder_count` por nombre.
- **Personas naturales:** 1.305 ofertas; no se cargan, pero cuentan en `bidder_count`.
- **Ganador:** no se guarda en la relación. Se deduce con `(pr)-[:RESULTED_IN]->(:Contract)-[:AWARDED_TO]->(p)`. En 2025, el proveedor del contrato aparece entre los oferentes jurídicos en 5.072 de 5.343 contratos con ofertas, y en otros 240 integra un consorcio que ofertó (99,4 % en total).
- **Contratación directa y régimen especial** (sin "con ofertas") no tienen ofertas: su `Tender` tiene `bidder_count = 0`.
- Uso principal: alerta de oferentes vinculados (comparten contacto o representante) que se presentan al mismo proceso.

## Índices y constraints

| Nombre | Tipo | Sobre | Uso |
| --- | --- | --- | --- |
| `agency_agency_id` | unicidad | `Agency.agency_id` | Clave de carga. |
| `contract_id` | unicidad | `Contract.id` | Clave de carga. |
| `tender_id` | unicidad | `Tender.id` | Clave de carga. |
| `supplier_document_id` | unicidad | `Supplier.document_id` | Clave de carga. |
| `legalrepresentative_document_id` | unicidad | `LegalRepresentative.document_id` | Clave de carga. |
| `contact_id` | unicidad | `Contact.id` | Clave de carga. |
| `sanction_id` | unicidad | `Sanction.id` | Clave de carga. |
| `municipality_code` | unicidad | `Municipality.code` | Clave de carga. |
| `amendment_id` | unicidad | `Amendment.id` | Clave de carga. |
| `official_document_id` | unicidad | `Official.document_id` | Clave de carga. |
| `contract_signed_on` | rango | `Contract.signed_on` | Fraccionamiento, antecedente de sanción. |
| `contact_contact_type` | rango | `Contact.contact_type` | Alerta de contactos compartidos. |
| `contract_embedding` | vectorial, coseno, 768 | `Contract.embedding`, filtros `year`, `entity_id` | Búsqueda semántica y contratos parecidos. |
| `contract_description_text` | texto completo (BM25) | `Contract.description_search` | Búsqueda por palabras; se fusiona con la vectorial por RRF. |

## Privacidad

| Dato | En el grafo | Se muestra |
| --- | --- | --- |
| NIT de entidad o proveedor | en claro | sí |
| Documento del representante persona (cédula, pasaporte, NIT de persona natural) | solo hash | `document_masked` |
| NIT del representante empresa | en claro | sí |
| Nombre del representante | en claro | solo como evidencia cuando ya hay otra señal entre dos proveedores |
| Correo, teléfono, dirección | solo hash | `value_masked` |
| Cédulas dentro de `Contract.description` y de `Amendment.purpose` | enmascaradas | versión enmascarada |
| Documento del supervisor o del ordenador del gasto | solo hash (mismo espacio que el representante persona) | `document_masked` |
| Nombre del supervisor o del ordenador del gasto | en claro | solo como evidencia cuando ya hay otra señal |
| Documento del representante del consorcio, correo, teléfono y dirección del consorcio (GP) | no se descargan | no |

## Decisiones abiertas

1. **Documento del representante.** `schema_domain.md` lista `numero_documento` sin `documento_parcial`. Por la regla de privacidad, aquí `numero_documento` guarda el hash si es persona (el NIT en claro si es empresa) y se añade `documento_parcial` para mostrar.
2. **Propiedades técnicas.** `schema_domain.md` no incluye `Contract.entity_id`, `Contract.description_search`, `Contact.supplier_count` ni `Sanction.url`; se mantienen porque los usan el índice vectorial, el de texto completo, la marca de gestor y el enlace a la fuente.
3. ~~Nombre del representante.~~ Resuelta (2026-11-16): el representante sin documento crea nodo propio del proveedor; `Proveedor.nombres_representante` se elimina sin perder el nombre.
4. **Clave de Ciudad.** Con proveedores de fuera de Cundinamarca hay municipios homónimos en varios departamentos; por eso la clave incluye el departamento. Si se consigue la tabla DIVIPOLA, usar su código.
5. **Oferentes personas naturales.** Por la regla de solo personas jurídicas no tienen nodo, pero cuentan en `Tender.bidder_count`. Una colusión entre personas naturales no se vería.
6. ~~2024 sin ofertas.~~ Resuelta (2026-11-16): el alcance es solo 2025. Proponentes por Proceso (`hgi6-6wh3`) se usa desde 2026-12-06 como `APPLIED_TO`. Las ofertas de 2023-2024 existen en `b28v-edj8` (mismas columnas que OF) si se amplía el alcance; para los procesos de 2025 sin ofertas en OF casi no aporta (2 de 200 en una muestra).
7. **Proceso con 12 contratos sin lotes** (muestra de 2025): revisar si es un acuerdo marco u otro caso que cambie la cardinalidad de `RESULTED_IN`.
8. **Monto agregado por modificación.** No se deriva (ver `Amendment.contract_value`). Para "adición grande" comparar `Contract.value` (actual) con `Tender.awarded_value` (inicial, ~42 % con dato) o con el menor `valor_contrato` de sus modificaciones publicadas.
