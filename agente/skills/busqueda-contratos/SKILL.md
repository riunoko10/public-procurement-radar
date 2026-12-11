---
name: busqueda-contratos
description: Buscar contratos de 2025 por tema o hallar los parecidos a un contrato dado (búsqueda por significado sobre el objeto del contrato). Úsala para preguntas como "contratos de mantenimiento de vías", "qué entidades contrataron combustible" o "contratos parecidos a CO1.PCCNTR.123".
allowed-tools: buscar_contratos_similares
metadata:
  include_tools: buscar_contratos_similares
---

# Búsqueda de contratos

## Cuándo usarla

- Por tema: `consulta` con texto libre que describa lo contratado ("suministro de combustible").
- Parecidos a un contrato: `contrato_id` con el id del grafo ("CO1.PCCNTR.8124472"). El propio
  contrato no se devuelve.
- Usa exactamente uno de los dos. `k` es cuántos resultados.
- Para limitar a una entidad: `entidad` con parte del nombre ("Guaduas", "Alcaldía de Zipaquirá"; incluye
  hasta 10 entidades cuyo nombre coincide) o `entidad_nit` si te dan el NIT.
- Buscar por texto libre necesita la clave de OpenAI; si la herramienta lo indica, ofrece buscar
  parecidos a un `contrato_id`.

## Cómo responder

- La interfaz web ya muestra la tabla completa (entidad, proveedor, valor, fecha, objeto y enlace a
  SECOP). No la copies entera.
- Resume en pocas frases lo que encontraste y menciona hasta cinco contratos relevantes con el
  camino Entidad → Contrato → Proveedor, el valor y su enlace `url_secop`.
- El score es similitud coseno (0 a 1). Que dos contratos se parezcan no es una señal por sí solo.
- Si no hay resultados, dilo y sugiere ampliar la búsqueda o quitar el filtro de entidad.
