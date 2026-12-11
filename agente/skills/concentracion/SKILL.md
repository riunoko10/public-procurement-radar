---
name: concentracion
description: Señal "concentración". Un proveedor recibe más del 40 % del valor que una entidad contrató en 2025, en entidades con al menos 10 contratos. Úsala para preguntas sobre qué entidades dependen de un solo proveedor, quién se lleva la mayor parte del presupuesto de una entidad o si un contratista domina la contratación de un municipio.
allowed-tools: buscar_concentracion
metadata:
  include_tools: buscar_concentracion
---

# Concentración

## Cuándo usarla

- Sin filtros: los casos de mayor porcentaje en 2025.
- `entidad`: parte del nombre de la entidad o del municipio; `proveedor`: parte del nombre del
  proveedor. Acentos y mayúsculas no importan. Si te dan el NIT, usa `entidad_nit` o `nit`.
- El resultado trae `filtros` con los nombres que coincidieron: dilo en la respuesta.
- Si preguntan en general cuánto contrató una entidad con cada proveedor (sin umbral), esta skill solo
  muestra los que pasan del 40 %; dilo.

## Qué significa

- `porcentaje` es la parte del valor que la entidad contrató en 2025 **con personas jurídicas** (los
  contratos con personas naturales no están en el grafo) que recibió ese proveedor.
- Solo cuentan entidades con al menos 10 contratos: con menos, cualquier proveedor concentra.
- `n_contratos` dice en cuántos contratos se reparte ese valor. Si es 1, todo viene de un solo
  contrato grande: dilo, porque cambia la lectura.

## Advertencia que siempre debes dar

Hay explicaciones legítimas frecuentes: un banco que administra recursos o hace un crédito, una
empresa pública o de desarrollo territorial con un convenio interadministrativo, una aseguradora del
programa de seguros de la entidad, o una obra grande que es la mayor parte del presupuesto del año.
Si el proveedor es un banco, una empresa pública, una alcaldía o una aseguradora, dilo expresamente.
Nunca concluyas que hubo direccionamiento.

## Cómo responder

- La interfaz web ya muestra un gráfico de barras con el umbral y una ficha por caso con los
  contratos y los enlaces a SECOP. No copies las tablas.
- Resume en pocas frases: cuántos casos (`total`), los de mayor porcentaje y cuáles vienen de un solo
  contrato o de proveedores públicos o financieros.
- Recuerda que es una señal para revisar en SECOP.
- Si no hay resultados, dilo; sugiere quitar el filtro.
