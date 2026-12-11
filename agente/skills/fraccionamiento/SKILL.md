---
name: fraccionamiento
description: Señal "posible fraccionamiento". Grupos de tres o más contratos de una misma entidad con un mismo proveedor, de objeto muy parecido y firmados a pocas semanas uno de otro. Úsala para preguntas sobre contratos partidos, divididos o repetidos, compras que se hicieron por partes, o muchos contratos parecidos con el mismo contratista.
allowed-tools: buscar_fraccionamiento
metadata:
  include_tools: buscar_fraccionamiento
---

# Posible fraccionamiento

## Cuándo usarla

- Sin filtros: los grupos de mayor valor total en 2025.
- `entidad`: parte del nombre de la entidad o del municipio; `proveedor`: parte del nombre del
  proveedor. Acentos y mayúsculas no importan. Si te dan el NIT, usa `entidad_nit` o `nit`.
- El resultado trae `filtros` con los nombres que coincidieron: dilo en la respuesta.
- Para ver contratos parecidos a uno concreto, sin importar el proveedor, usa la skill
  `busqueda-contratos`.

## Qué significa

- Un grupo son contratos de la misma entidad y el mismo proveedor, firmados a no más de 60 días uno de
  otro, cuyo objeto se parece mucho según los vectores del texto (similitud de 0,9 o más en una
  escala de 0 a 1). Se forman con el grafo (misma entidad, mismo proveedor) y se comparan con los
  vectores. No se cuentan los lotes de un mismo proceso ni los convenios interadministrativos.
- Fraccionar es partir lo que debía contratarse en un solo proceso para usar una modalidad más simple.
  El radar no sabe si eso pasó: muestra contratos que vale la pena mirar juntos.

## Advertencia que siempre debes dar

Hay explicaciones legítimas frecuentes: suministros periódicos (alimentos, medicamentos, insumos), la
misma necesidad en sedes o programas distintos, adiciones que se tramitaron como contratos nuevos o
procesos competitivos separados que ganó la misma empresa. Las entidades de régimen especial (hospitales
públicos, convenios del Decreto 092) siguen sus propios manuales de contratación. Dilo cuando aplique y
nunca concluyas que hubo fraccionamiento.

## Cómo responder

- La interfaz web ya muestra una ficha por grupo con la línea de tiempo, la explicación, los contratos y
  los enlaces a SECOP. No copies las tablas.
- Resume en pocas frases: cuántos grupos hay (`total`), los de más valor o más contratos, en cuántos
  días y con qué modalidad. Señala si las modalidades son de mínima cuantía o contratación directa,
  donde el patrón pesa más, o si son procesos competitivos.
- Recuerda que es una señal para revisar en SECOP.
- Si no hay resultados, dilo; sugiere quitar el filtro.
