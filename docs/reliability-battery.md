# Batería de fiabilidad de Oribay Intelligence

Actualizada el 30 de noviembre de 2026. Todas las consultas en vivo son de solo lectura.

## Cobertura y resultado

| Nivel | Cobertura | Resultado |
| --- | --- | --- |
| Rutas sin servicios externos | 103 preguntas de Ventas, Aplicación Adhesiva, Expediciones, herramientas, permisos y seguimientos | 103/103 |
| Router Gemini en vivo | 12 preguntas representativas de los tres agentes, PDF, correo, presentación, selección manual, permisos y memoria | 12/12 rutas correctas tras corregir un falso fallo del evaluador |
| Contrato de datos en vivo | Una consulta agregada por agente; exige respuesta, tabla, SQL y coincidencia de métricas principales | 3/3 verificables en la última ejecución |
| Pruebas de código | Autorización, contexto, alertas, formato de cifras, documentos y extracción de resultados | 73/73 locales |

La batería offline valida la ruta prevista por las reglas de respaldo. La muestra Gemini valida decisiones reales del modelo, pero no agota las 103 formulaciones ni garantiza que futuras respuestas del agente sean correctas. La prueba de datos compara cifras del texto con una tabla devuelta por el mismo agente: no es una verificación independiente contra BigQuery. Las cifras pueden cambiar con las actualizaciones del ERP.

## Hallazgos corregidos

- «Material pendiente de recepción» se desviaba a Ventas; ahora se clasifica como Expediciones.
- «Desglosa esos pedidos por cliente» después de una consulta de Expediciones perdía el agente anterior; ahora conserva ese contexto cuando no se pide explícitamente una métrica comercial.
- Un informe podía aceptar una respuesta de falta de información si venía acompañada de una tabla. Ahora esa negativa bloquea el documento.
- El evaluador interpretaba la ruta manual `@expediciones` como una caída de Gemini. Ahora la verifica como selección manual.
- Los agentes varían los nombres de las columnas y a veces la granularidad de las tablas. La prueba en vivo admite alias y coincidencias semánticas únicas, y marca como **no concluyente** lo que no puede comparar. Una contradicción numérica sigue siendo un fallo.

## Cómo repetirlo

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe evaluate_router.py
```

Para la muestra del router con identidad de Google autorizada:

```powershell
$env:ORIBAY_TEST_ACCESS_TOKEN = gcloud auth print-access-token
.\.venv\Scripts\python.exe evaluate_router.py --live --delay 4 --case 'sales_monthly_chart,adhesive_oee_week,logistics_overdue_month,logistics_unreprogrammed,logistics_pending_reception,tool_sales_email,tool_oee_pdf,tool_logistics_slides,context_logistics_same_agent,context_logistics_to_sales,manual_logistics_customer,access_sales_only_logistics'
.\.venv\Scripts\python.exe evaluate_agents_live.py
Remove-Item Env:ORIBAY_TEST_ACCESS_TOKEN
```

La ejecución de los 103 casos contra Gemini puede alcanzar el límite de solicitudes. El evaluador permite seleccionar casos y espaciar las llamadas. El test en vivo necesita un token de usuario con acceso a los tres agentes y no imprime las cifras comerciales devueltas.

## Siguiente nivel de verificación

Para certificar cifras de negocio hace falta contrastar consultas y periodos con resultados BigQuery independientes y fijar definiciones aprobadas de facturación, OEE, pedidos vencidos y stock. Para correo, PDF y presentaciones falta una prueba automatizada de que el artefacto conserva exactamente las cifras de la respuesta verificada; el envío de correo debe seguir requiriendo confirmación del usuario.
