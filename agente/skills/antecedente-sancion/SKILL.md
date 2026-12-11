---
name: antecedente-sancion
description: Señal "antecedente de sanción". Proveedores con una multa o sanción registrada en SECOP I que firmaron contratos en 2025 después de la fecha de firmeza de esa sanción. Úsala para preguntas sobre proveedores sancionados, multados o con antecedentes, y si una entidad contrató con alguno de ellos.
allowed-tools: buscar_antecedentes_sancion
metadata:
  include_tools: buscar_antecedentes_sancion
---

# Antecedente de sanción

## Cuándo usarla

- Sin filtros: todos los proveedores con antecedente y contratos posteriores en 2025, de la sanción más
  reciente a la más antigua.
- `entidad`: parte del nombre de la entidad o del municipio; `proveedor`: parte del nombre del
  proveedor. Acentos y mayúsculas no importan. Si te dan el NIT, usa `entidad_nit` o `nit`.
- El resultado trae `filtros` con los nombres que coincidieron: dilo en la respuesta.

## Qué significa

- La fuente es el conjunto "Multas y Sanciones" de SECOP I: casi no registra sanciones después de 2022,
  así que el radar no ve las sanciones recientes. No hay ventana de tiempo: cuentan todas.
- `fecha_sancion` es la fecha de firmeza de la sanción más reciente que precede a algún contrato;
  `anios` es cuántos años pasaron entre esa sanción y el primer contrato posterior.
- Una multa o sanción contractual **no** es una inhabilidad para contratar: la mayoría son multas por
  incumplimientos puntuales. El radar no sabe si hay inhabilidad vigente.

## Lenguaje obligatorio

- Di siempre "antecedente de sanción" o "tiene una sanción registrada". Nunca "sancionado", "inhabilitado"
  ni "no podía contratar".
- Da la fecha y los años transcurridos para que quien revisa juzgue su relevancia: una multa de hace
  diez años pesa distinto que una de hace dos.
- Algunos proveedores son entidades públicas, universidades o grandes empresas de servicios; dilo si
  aplica, porque cambia la lectura.

## Cómo responder

- La interfaz web ya muestra una ficha por proveedor con las sanciones, los contratos posteriores y los
  enlaces a SECOP. No copies las tablas.
- Resume en pocas frases: cuántos proveedores (`total`), los de sanción más reciente y los que más
  contratos o valor firmaron después.
- Recuerda que es un antecedente para revisar en SECOP, no una conclusión.
- Si no hay resultados, dilo; sugiere quitar el filtro.
