# Privacidad de conversaciones

Verificación local del 27 de diciembre de 2026 sobre la rama FudyInc/a-privacidad. Sin despliegue, consultas a producción ni comprobación de datos reales.

## Alcance y operación

- El permiso se suma a las reglas de rol existentes. Asignar un negocio a un operador no lo convierte en titular. El rol cliente conserva su bandeja y solo administra el permiso de su propio negocio. Fuera del alcance asignado se mantiene el 404 que oculta la existencia del negocio.
- Para terceros se comprueba el permiso en cada petición. Dura 14 días desde el alta y se puede retirar en Conectar. El servidor comprueba el vencimiento en UTC. El panel actualiza el estado cada 30 segundos. No retira copias ya recibidas.
- SQLite local, archivo `privacidad.sqlite3` junto a la ruta configurada para el estado. Debe persistir y compartirse entre los procesos del panel en la misma máquina. La autorización y la anotación se realizan en una transacción. Se agrupan revisiones consecutivas del mismo usuario durante 15 minutos y se conservan los últimos 100 movimientos por negocio. Incluye lecturas automáticas del panel, intentos autorizados que fallen después y altas o cambios de clave local. No incluye datos del chat.
- Las claves iniciales creadas o restablecidas por el panel quedan marcadas. Las anteriores, las altas de consola y los roles asignados en Supabase carecen de esa marca. ASXUM administra el servidor y las cuentas. El control del panel no impide suplantaciones ni registra accesos directos a los archivos.
- Los avisos persistentes a ASXUM se reducen al negocio y problema operativo incluso si hay permiso. El dueño y grupo del negocio mantienen el detalle, excepto destinos identificados como propios de ASXUM. La bitácora de sesión omite contenido e identificadores y Uvicorn oculta parámetros y claves. El CRM, la memoria de conversación y la cola del webhook conservan los datos que usa el motor. No se migran bitácoras antiguas ni se controlan registros de infraestructura externa.
- El CRM distingue el origen de WhatsApp y conserva prospectos identificados de búsqueda. Si no se conoce el origen, una conversación guardada hace privado el contacto. Las funciones y la sincronización manual y programada de Sheets solo reciben prospectos de terceros incluso durante el permiso. La pestaña histórica Leads queda intacta. La nueva pestaña Prospectos se actualiza completa. No hay ruta HTTP de CSV. Los procesos internos y el CLI operan fuera del panel.
- La ficha puede contener preguntas literales copiadas por Atención. El control reconoce la sección de respuestas aprobadas. No identifica datos pegados manualmente en campos libres. Las incidencias de Linear solo salen con permiso y siguen usando el enmascarado previo. Retirar el permiso no elimina lo ya enviado.

## Inventario HTTP

Cada fila indica el comportamiento anterior y el actual para personal externo al negocio sin permiso. «Igual» conserva restricciones de rol, firma y alcance. «Ficha» significa 403 si la ficha contiene el bloque de preguntas aprobadas, también en versiones cuando se consulta el historial o se restaura. Para los negocios propios se conserva el acceso anterior.

| Método y ruta | Antes | Ahora |
|---|---|---|
| `POST /api/login` | Acceso local | Igual |
| `POST /api/login/google` | Acceso con Google | Igual |
| `GET /api/auth/status` | Estado de sesión | Igual |
| `GET /api/team` | Equipo y actividad de sus cuentas | Igual |
| `POST /api/team/{user_id}/role` | Modificar rol de equipo | Igual |
| `POST /api/team/{user_id}/clients` | Asignar negocios | Igual |
| `GET /` | Portada | Igual |
| `GET /favicon.svg` | Icono | Igual |
| `GET /api/health` | Salud del servicio | Igual |
| `GET /api/clients` | Selector de negocios | Igual |
| `GET /api/public/plans` | Planes públicos | Igual |
| `POST /api/public/waitlist` | Inscripción de interesados en ASXUM | Igual |
| `GET /api/accounts` | Cuentas y planes | Igual |
| `GET /api/finance` | Finanzas | Igual |
| `POST /api/sheets/sync` | Exportar cartera y finanzas | Solo prospectos y empresas propias a Prospectos, sin tocar la pestaña histórica Leads |
| `POST /api/accounts/{client}/plan` | Cambiar plan | Igual |
| `GET /api/kpis` | Totales del CRM | Igual |
| `GET /api/pooledge/excel-review` | Revisión de pedidos de PoolEdge | Igual |
| `GET /api/board` | Tablero por etapa | Solo prospectos, sin historial ni notas |
| `GET /api/leads` | Lista y actividad del CRM | Solo prospectos antes de paginar y contar |
| `DELETE /api/leads` | Vaciar todo el CRM | 403 aun con confirmación válida |
| `GET /api/leads/pending` | Borradores pendientes | Solo prospectos |
| `GET /api/leads/search` | Buscar por contacto o empresa | Solo prospectos antes de buscar |
| `GET /api/campaigns` | Resultados de campañas | Igual |
| `GET /api/campaigns/ads` | Anuncios y métricas | Igual |
| `GET /api/campaigns/ads/suggest` | Sugerir mejoras de anuncio | Igual |
| `POST /api/campaigns/sync-leads` | Importar formularios y devolver conteos | Igual |
| `GET /api/metaads/accounts` | Cuentas publicitarias | Igual |
| `GET /api/campaigns/review` | Consultar revisión de campaña | Igual |
| `POST /api/campaigns/review` | Revisar campaña | Igual |
| `GET /api/campaigns/optimize` | Recomendaciones de campaña | Igual |
| `GET /api/marketing` | Configuración de marketing | Igual |
| `POST /api/marketing` | Guardar marketing | Igual |
| `GET /api/instagram/status` | Estado de sincronización de formularios | Igual |
| `POST /api/instagram/forms` | Seleccionar formularios | Igual |
| `POST /api/metaads/token` | Guardar token de publicidad | Igual |
| `GET /api/integrations` | Estado de integraciones | Igual |
| `POST /api/integrations` | Configurar integración | Igual |
| `GET /api/leads/{key}` | Detalle de lead | 403 para contacto privado, prospecto sin texto del chat |
| `GET /api/leads/by-ad/{ad_id}` | Leads por anuncio | Solo prospectos |
| `POST /api/leads/{key}/stage` | Mover etapa y devolver ficha | 403 para contacto privado, ficha filtrada |
| `POST /api/leads/{key}/reply` | Registrar respuesta y devolver ficha | 403 para contacto privado, ficha filtrada |
| `POST /api/leads/{key}/send` | Enviar borrador y devolver ficha | 403 para contacto privado, ficha filtrada |
| `GET /api/whatsapp/status` | Verificar conexión oficial | Igual |
| `GET /api/whatsapp/web/status` | Estado del puente | Solo conexión, QR, cuenta del negocio y número de entradas pendientes |
| `GET /api/pooledge/claude-credit` | Consultar crédito de PoolEdge | Igual |
| `POST /api/pooledge/claude-credit` | Guardar crédito de PoolEdge | Igual |
| `GET /api/whatsapp/readiness` | Preparación del canal | Igual |
| `GET /api/whatsapp/web/chats` | Listado, último mensaje y pausas | 403 |
| `GET /api/whatsapp/web/chats/{chat_id}/messages` | Leer mensajes | 403 |
| `POST /api/whatsapp/web/chats/{chat_id}/messages` | Responder y pausar | 403 |
| `GET /api/whatsapp/web/chats/{chat_id}/media` | Descargar medios del chat | 403 |
| `POST /api/whatsapp/web/chats/{chat_id}/handoff` | Tomar o devolver un chat | 403 |
| `GET /api/whatsapp/attention` | Preguntas y casos pendientes o cerrados | 403 |
| `POST /api/whatsapp/attention/linear` | Crear o actualizar incidencia en Linear | 403 |
| `POST /api/whatsapp/attention/answer` | Responder y enseñar al agente | 403 |
| `POST /api/whatsapp/attention/alias` | Aprender un sinónimo | 403 |
| `POST /api/whatsapp/attention/dismiss` | Descartar caso | 403 |
| `GET /api/webhooks/whatsapp` | Verificación de Meta | Igual |
| `POST /api/webhooks/whatsapp` | Recepción firmada de Meta | Igual |
| `POST /api/webhooks/whatsapp-web` | Recepción firmada del puente | Igual |
| `POST /api/whatsapp/simulate` | Simular con datos de prueba o historial | 403 si lee un lead por clave o una ficha con preguntas aprobadas |
| `POST /api/pipeline` | Buscar prospectos | Igual |
| `POST /api/pipeline/start` | Iniciar búsqueda | Igual |
| `POST /api/pipeline/start-selected` | Iniciar búsqueda con proveedor | Igual |
| `GET /api/pipeline/progress` | Progreso de prospección | Igual |
| `GET /api/pipeline/runs` | Historial de búsquedas de prospectos | Igual |
| `GET /api/avances` | Avances documentados | Igual |
| `GET /api/ciclo/estado` | Cola interna y eventos técnicos | Igual |
| `GET /api/ciclo/salud` | Informes internos de salud | Igual |
| `POST /api/followups` | Generar seguimientos | Solo secuencias de prospectos visibles |
| `POST /api/pitch/compose` | Redactar propuesta | Igual |
| `POST /api/pitch/generate` | Generar propuesta | Igual |
| `POST /api/pitch/send` | Enviar propuesta al destino indicado | Igual |
| `GET /api/emails` | Destinatarios de propuestas comerciales | Igual |
| `POST /api/test-email` | Comprobar correo | Igual |
| `GET /api/icp` | Perfil de prospección | Igual |
| `POST /api/icp` | Guardar perfil de prospección | Igual |
| `GET /api/vendors` | Personalidades | Igual |
| `POST /api/vendors` | Crear personalidad | Igual |
| `GET /api/vendor` | Personalidad asignada | Igual |
| `POST /api/vendor` | Asignar personalidad | Igual |
| `GET /api/agent-profile` | Perfil del agente | Igual |
| `POST /api/agent-profile` | Cambiar perfil y devolver cantidad de pausas | Igual |
| `GET /api/whatsapp-plan` | Plan y uso agregado | Igual |
| `POST /api/whatsapp-plan` | Asignar plan | Igual |
| `POST /api/whatsapp/response-mode` | Cambiar modo y devolver cantidad de pausas | Igual |
| `GET /api/knowledge` | Ficha vigente | Ficha |
| `POST /api/knowledge` | Guardar ficha | Ficha |
| `GET /api/knowledge/versions` | Historial y vista previa de fichas | Ficha |
| `POST /api/knowledge/rollback` | Restaurar y devolver ficha | Ficha |
| `GET /api/onboarding/template` | Plantilla de carga | Igual |
| `POST /api/onboarding/preview` | Vista previa de importación | Ficha |
| `POST /api/onboarding/apply` | Aplicar importación | Ficha |
| `GET /api/onboarding/sheets` | Cuenta de importación de hojas | Igual |
| `POST /api/onboarding/entrada` | Analizar entrada del negocio | Ficha |
| `POST /api/onboarding/entrada/respuestas` | Aclarar entrada | Ficha |
| `POST /api/onboarding/entrada/aplicar` | Aplicar entrada | Ficha |
| `GET /api/onboarding/status` | Lista de preparación | Igual |
| `GET /api/onboarding/reglas` | Reglas del negocio | Igual |
| `POST /api/onboarding/reglas` | Cambiar reglas | Igual |
| `GET /api/cases` | Banco manual de pruebas | Igual |
| `POST /api/cases` | Guardar pruebas | Igual |
| `GET /api/pricing` | Catálogo de precios | Igual |
| `POST /api/pricing` | Guardar precios | Igual |
| `POST /api/quote` | Calcular presupuesto de prueba | Igual |
| `GET /api/conversation` | Historial por lead | 403 |
| `GET /api/forecast` | Pronóstico agregado | Igual |
| `GET /api/functions` | Listar funciones | Oculta resultados históricos sin filtro |
| `POST /api/functions` | Guardar función | Oculta resultados históricos sin filtro |
| `DELETE /api/functions/{function_id}` | Eliminar función | Igual |
| `POST /api/functions/{function_id}/run` | Ejecutar función | Solo prospectos en datos y selección de destinatarios, también en el programador |
| `GET /api/conectar` | Estado de conexión del negocio | Igual |
| `GET /api/conectar/whatsapp` | Conexión y QR | Igual |
| `POST /api/conectar/whatsapp/iniciar` | Iniciar conexión | Igual |
| `POST /api/conectar/whatsapp/numero` | Vincular número | Igual |
| `GET /api/conectar/cuestionario` | Cuestionario | Igual |
| `POST /api/conectar/cuestionario` | Responder cuestionario | Igual |
| `POST /api/conectar/correo` | Vincular correo | Igual |
| `POST /api/conectar/correo/quitar` | Desvincular correo | Igual |
| `POST /api/conectar/meta/iniciar` | Iniciar vínculo de Meta | Igual |
| `POST /api/conectar/meta/terminar` | Completar vínculo de Meta | Igual |
| `GET /api/conectar/meta/opciones` | Cuentas de Meta | Igual |
| `POST /api/conectar/meta/elegir` | Elegir cuenta | Igual |
| `POST /api/conectar/meta/quitar` | Desvincular cuenta | Igual |
| `POST /api/conectar/encender` | Encender agente y devolver conteo de pausas | Igual |
| `POST /api/conectar/contrasena` | Cambiar contraseña propia | Al cambiarla deja de ser inicial |
| `GET /api/accesos` | Listar cuentas locales del negocio | Igual |
| `POST /api/accesos` | Crear acceso o cambiar clave | Registra cuenta, responsable y fecha. Marca la nueva contraseña como inicial |
| `POST /api/accesos/quitar` | Retirar acceso | Igual |
| `POST /api/accesos/meta` | Configurar cuenta de publicidad | Igual |
| `POST /api/saldo` | Gestión de saldo | Igual |
| `GET /api/whatsapp/privacidad` | Nueva | Estado y conteos. Historial solo para el titular |
| `POST /api/whatsapp/privacidad` | Nueva | Solo cliente del negocio, exige cambio de clave inicial para otorgar |
| `GET /api/config` | Estado de configuración | Igual |
| `POST /api/config` | Guardar configuración | Igual |
| `GET /api/agents/telemetry` | Actividad técnica de agentes sin mensajes | Igual |
| `GET /api/config/llaves` | Estado de llaves | Igual |
| `POST /api/config/llaves` | Guardar llave | Igual |
| `POST /api/config/llaves/probar` | Probar llave | Igual |
| `GET /api/assistants` | Asistentes | Igual |
| `GET /api/vapi/numbers` | Números del canal | Igual |
| `POST /api/call` | Llamar al destino indicado | Igual |
| `GET y POST /api/conectar/aprendiz…` | No existía | 403 sin permiso: las propuestas y ejemplos llevan mensajes |
| `GET y POST /api/conectar/reportes…`, `POST /api/conectar/aviso` | No existía | Solo el negocio |
| `GET /api/reportes`, `POST /api/reportes/{identificador}/resolver` | No existía | Administrador: solo lo que el negocio decidió compartir |
| `POST /api/accesos/plantilla` | No existía | Administrador, sin datos de conversaciones |

## Verificación y pendientes

El 27 de diciembre de 2026 pasaron 241 pruebas locales de backend con datos temporales y dobles. Se ejecutó `python3 -m unittest` con los siguientes módulos y clases.

- `tests.test_privacidad`, `tests.test_api_http.OperadorAislamientoHttpTest`, `tests.test_api_http.ProgrammedFunctionsHttpTest`
- `tests.test_whatsapp_chat_photo`, `tests.test_whatsapp_claude_engine`, `tests.test_whatsapp_cloud_engine`, `tests.test_whatsapp_inbox_reply`, `tests.test_whatsapp_event_attention`
- `tests.test_conectar`, `tests.test_derivacion_generica`, `tests.test_sheets`, `tests.test_salud_clientes`, `tests.test_attention`, `tests.test_estado_retenido`

En el frontend pasaron 148 pruebas con `npm test`. La compilación con `npm run build` terminó con una advertencia por el tamaño del paquete. Quedan pendientes la integración con los demás cambios, la prueba visual en navegador y la verificación en un entorno desplegado. No se usaron cuentas reales, puentes de producción ni servicios de pago.
