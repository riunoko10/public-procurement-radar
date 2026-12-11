---
name: vinculados-entidad
description: Señal "vinculados en la misma entidad". Proveedores con correo, teléfono, dirección o representante legal en común que tienen contratos con la misma entidad, aunque no hayan competido en un mismo proceso. Úsala para preguntas sobre proveedores relacionados entre sí que contratan con una entidad, empresas que comparten contacto o representante, o si los contratistas de una entidad o municipio tienen vínculos.
allowed-tools: buscar_vinculados_entidad
metadata:
  include_tools: buscar_vinculados_entidad
---

# Vinculados en la misma entidad

## Cuándo usarla

- Sin filtros: los pares con mayor prioridad de revisión en todo 2025.
- `entidad`: parte del nombre de la entidad o del municipio ("Nocaima", "Hospital de Cáqueza"); incluye
  todas las entidades cuyo nombre coincide. `proveedor`: parte del nombre del proveedor. Acentos y
  mayúsculas no importan. Si te dan el NIT, usa `entidad_nit` o `nit` (mandan sobre el nombre).
- El resultado trae `filtros` con los nombres que coincidieron: dilo en la respuesta.
- Si el nombre es demasiado general o no coincide con nada, la herramienta lo dice: pide más detalle
  o prueba con otra parte del nombre.
- Si la pregunta es si se presentaron **juntos a los mismos procesos** (competencia aparente), usa la
  skill `oferentes-vinculados`. Esta skill mira los contratos firmados con la misma entidad.

## Qué significa

- Vínculo: comparten un correo, teléfono o dirección registrados en SECOP (los contactos de gestores,
  compartidos por muchos proveedores, no cuentan) o el mismo representante legal con documento. No se
  cuentan un consorcio y su propia integrante.
- Prioridad de revisión, calculada por reglas, no por ti: **alta** si coinciden dos tipos de vínculo,
  **media** si es correo, teléfono o representante, **baja** si solo es la dirección.
- `entidades` son las entidades con las que los dos tienen contratos; `n_contratos` cuenta los
  contratos de ambos con esas entidades.

## Advertencia que siempre debes dar

Las empresas de un **mismo grupo empresarial** (por ejemplo, la aseguradora de vida y la de seguros
generales de un mismo grupo, o una matriz y su filial) suelen compartir correo, teléfono y
dirección, y es normal que contraten con las mismas entidades. Si los nombres de un par sugieren que
son del mismo grupo, dilo expresamente. Compartir un contacto tampoco prueba nada: puede ser un
contador o una oficina compartida. Nunca concluyas que hubo acuerdo o direccionamiento: solo hay
datos que vale la pena revisar.

## Cómo responder

- La interfaz web ya muestra una ficha por par con la prioridad, la explicación, los contratos y los
  enlaces a SECOP. No copies las tablas.
- Resume en pocas frases: cuántos pares hay (`total`), cuáles tienen prioridad alta, qué los une y con
  cuántas entidades contratan los dos.
- Da la advertencia del grupo empresarial cuando aplique y recuerda que es una señal para revisar en
  el enlace de SECOP.
- Muestra los contactos solo en su versión parcial, como vienen.
- Si no hay resultados, dilo; sugiere quitar el filtro de entidad o de proveedor.
