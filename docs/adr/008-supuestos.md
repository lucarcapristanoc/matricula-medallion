# ADR 008: Supuestos y decisiones

- **Estado:** aceptado
- **Fecha:** 2026-12-05

Decisiones tomadas donde la especificación no era explícita.

## Generador

1. `COD_ESTUDIANTE` = `EST` + 8 dígitos, uno por registro base. Cada matrícula pertenece a un estudiante distinto, así que `dim_estudiante` tiene tantas filas como matrículas válidas.
2. Nombres y apellidos limpios en MAYÚSCULAS, compuestos por dos nombres y dos apellidos de listas fijas sin tildes.
3. La mutación "mayúsculas" de nombre y carrera no altera el texto (el valor limpio ya está en mayúsculas). Se cuenta igual como mutación.
4. La mutación de sexo `m`/`f` pasa a minúscula el sexo original del registro.
5. DNI "corto" = primeros 5 a 7 dígitos; "con letras" = se reemplazan los dígitos 5 y 6 por `AB`.
6. Truncamiento y mutación son excluyentes: un registro truncado no se muta.
7. Si se duplica un registro inválido, su duplicado también cuenta como línea inválida esperada.
8. `tasa_rechazo_esperada` = `lineas_invalidas_esperadas / lineas_totales` (incluye las líneas vacías).
9. Promedios con 2 decimales entre 8,00 y 20,00; montos con 2 decimales entre 200,00 y 2500,00.
10. `_resumen.json` se escribe en la misma carpeta que el CSV.

## Ingesta

11. `cargar_bronze` crea el esquema `BRONZE` si falta (además del stage y la tabla), para poder correr sin el DDL previo.
12. Si `_resumen.json` no existe, no se compara y no se advierte.
13. `ejecutar_ddl` intenta crear el warehouse; si el rol no tiene privilegio, registra una advertencia y continúa.
14. La CLI sin `--id-ejecucion` usa `manual_<AAAAMMDD_HHMMSS>`.
15. En `parsear_contenido`, `TRIM` recorta solo espacios (igual que `TRIM` de Snowflake sin argumentos).

## SILVER

16. `ID_MATRICULA` y `COD_ESTUDIANTE` vacíos se convierten en NULL (`NULLIF`).
17. `EDAD_INVALIDA` también aplica si la edad no se puede calcular.
18. `matricula` incremental filtra por `_CARGADO_EN` mayor al máximo ya cargado. Si un ID llega en una carga posterior, el `merge` lo sobrescribe con la versión más reciente.
19. `matricula_rechazada` se reconstruye completa (tabla) sobre todo BRONZE.
20. El test singular de tasa de rechazo evalúa todo `int_matricula_validada` (todas las cargas).

## GOLD

21. `dim_carrera` se construye desde el seed (fuente de verdad), no desde los datos.
22. `fct_matricula`, las dimensiones y los agregados son tablas completas (no incrementales).
23. `total_activos` = estado `MATRICULADO`; `pct_retiro` = retirados / total × 100 con 2 decimales.
24. `ingresos` usa `NUMBER(18,2)`.
25. Se declaran también la FK de `agg_resumen_carrera` hacia `dim_carrera` y la de `agg_matricula_diaria` hacia `dim_fecha` (informativas).
26. Nombres de mes y día en español, en mayúsculas y sin tildes (`SETIEMBRE`, `MIERCOLES`, `SABADO`).

## CONTROL y orquestación

27. `CONTROL.EJECUCION.ESTADO` refleja el último paso registrado: vuelve a `INICIADO` al empezar cada asset y termina en `EXITOSO`; `FALLIDO` nunca se sobrescribe.
28. `CONTROL.RECHAZO` resume la última carga de BRONZE (la `_ID_EJECUCION` con `_CARGADO_EN` más reciente).
29. En `CONTROL.CALIDAD`, el modelo de un test es su `attached_node`; para los tests singulares, el primer nodo del que depende. La regla de los tests singulares es su nombre.
30. Mapeo de estados de dbt: `pass`/`success` → PASS, `fail`/`error` → FAIL, `warn`/`skipped` → WARN.
31. El sensor usa como `run_key` el nombre del CSV y su fecha de modificación.

## Herramientas

32. `dbt-core` y `dbt-snowflake` se fijan en `>=1.10,<1.12` (ver ADR 002).
33. `make` no viene con Windows. Se documenta cómo instalarlo y el comando equivalente de cada objetivo.
34. Los commits los firma la identidad global de git configurada en la máquina.
