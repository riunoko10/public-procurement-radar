---
name: oferentes-vinculados
description: Señal "oferentes vinculados". Proveedores con correo, teléfono, dirección o representante legal en común que se presentaron al mismo proceso de contratación. Úsala para preguntas sobre oferentes relacionados entre sí, competencia aparente, quiénes se presentan juntos o si los proponentes de un proceso o una entidad tienen vínculos.
allowed-tools: buscar_oferentes_vinculados
metadata:
  include_tools: buscar_oferentes_vinculados
---

# Oferentes vinculados

## Cuándo usarla

- Sin filtros: los pares con mayor prioridad de revisión en todo 2025.
- `entidad`: parte del nombre de la entidad o del municipio ("Zipaquirá", "Alcaldía de Tabio"); incluye
  todas las entidades cuyo nombre coincide. `proveedor`: parte del nombre del proveedor ("GPR").
  Acentos y mayúsculas no importan. Si te dan el NIT, usa `entidad_nit` o `nit` (mandan sobre el nombre).
- El resultado trae `filtros` con los nombres que coincidieron: dilo en la respuesta ("busqué en
  ALCALDIA MUNICIPIO DE ZIPAQUIRA y otras 3 entidades de Zipaquirá").
- Si el nombre es demasiado general o no coincide con nada, la herramienta lo dice: pide más detalle
  al usuario o prueba con otra parte del nombre.
- `k`: cuántos pares. Si la pregunta pide "los casos más importantes", basta con el valor por defecto.

## Qué significa

- Vínculo: comparten un correo, teléfono o dirección registrados en SECOP (los contactos de gestores,
  compartidos por muchos proveedores, no cuentan) o el mismo representante legal con documento.
- Prioridad de revisión, calculada por reglas, no por ti: **alta** si coinciden dos tipos de vínculo,
  **media** si es correo, teléfono o representante, **baja** si solo es la dirección.
- `ganados` cuenta en cuántos de esos procesos ganó cada proveedor. Un proceso por lotes puede tener
  varios ganadores.

## Advertencia que siempre debes dar

Las empresas de un **mismo grupo empresarial** (por ejemplo, la aseguradora de vida y la de seguros
generales de un mismo grupo, o una matriz y su filial) suelen compartir correo, teléfono y
dirección, y es normal que se presenten juntas, sobre todo en programas de seguros o procesos por
lotes. Si los nombres de un par sugieren que son del mismo grupo, dilo expresamente: la coincidencia
puede tener una explicación legítima y la señal pierde peso. Nunca concluyas que hubo acuerdo entre
oferentes: solo hay datos que vale la pena revisar.

## Cómo responder

- La interfaz web ya muestra una ficha por par con la prioridad, la explicación, los procesos y los
  enlaces a SECOP. No copies las tablas.
- Resume en pocas frases: cuántos pares hay (`total`), cuáles tienen prioridad alta y qué los une.
  Destaca los pares que se reparten los procesos (los dos con `ganados` > 0) o que se presentan
  juntos muchas veces.
- Da la advertencia del grupo empresarial cuando aplique y, en general, recuerda que es una señal
  para revisar en el enlace de SECOP.
- Muestra los contactos solo en su versión parcial, como vienen.
- Si no hay resultados, dilo; sugiere quitar el filtro de entidad o de proveedor.
