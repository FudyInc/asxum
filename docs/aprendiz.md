# Aprendiz en WhatsApp

Verificación local del 27 de diciembre de 2026 con dobles y almacenes temporales. Falta comprobar el funcionamiento en producción.

En **Conectar**, al encender el agente se recomienda **Aprendiz**. El dueño elige si pasa a automático. En **Respuestas por aprobar** puede enviar, corregir y enviar o descartar. Al salir de Aprendiz se descartan las propuestas pendientes. Las correcciones siguen disponibles para consulta y borrado en el mismo panel. PoolEdge mantiene sus modos anteriores.

## Qué se guarda

- Hay una propuesta vigente por negocio y chat. La siguiente consulta invalida la anterior, incluso si termina en derivación. El historial solo registra el turno del agente cuando WhatsApp acepta el envío. Esa aceptación no garantiza la entrega al teléfono.
- La métrica cuenta cuántas de las últimas 30 respuestas aprobadas salieron sin cambios. Se excluyen descartes y fallos.
- Solo las correcciones enviadas producen ejemplos. Se ocultan teléfonos, correos, enlaces y direcciones evidentes antes de limitar cada campo a 450 caracteres. Es un filtro heurístico. Conviene revisar los ejemplos y borrar los que aún identifiquen a alguien.
- Se conservan hasta 80 ejemplos por negocio. El agente recibe hasta tres pares de pregunta y corrección con palabras en común, en un campo de datos separado de las instrucciones y de la ficha. Los límites están en el bloque Aprendiz de `zero/config.py`.
- La API y el proceso de entrada deben compartir el archivo local `aprendiz.sqlite3` o la ruta indicada por `ZERO_APRENDIZ_PATH`. Contiene consultas y propuestas sin anonimizar mientras se revisan. Debe quedar fuera de Git y bajo acceso restringido.

## Envío y consumo

Una reserva en SQLite impide que dos aprobaciones simultáneas envíen la misma propuesta. Se vuelven a comprobar modo, cuenta, pausa e historial del chat. WhatsApp Web también compara el último mensaje en vivo y el puente repite esa comprobación al enviar. Para Meta solo se conocen los mensajes y las intervenciones registrados por el motor. Si el proceso se interrumpe durante el envío, la reserva queda en revisión sin reintento automático. Hay que comprobar el chat antes de intervenir.

Se mantiene la admisión del plan antes de redactar y la devolución condicional de prepago cuando el motor no devuelve respuesta. La respuesta normal cuenta al proponerla, aunque se descarte o reemplace. Aprobar o corregir no genera otro consumo. Los resúmenes de ofertas ya pendientes y los acuses de presupuesto conservan su tratamiento anterior sin sumar un turno al contador del plan. Las derivaciones conservan sus avisos y pausas.
