# Atención, reportes y vinculación de WhatsApp

Verificado el 2026-12-27 en código y con dobles y almacenes temporales. Queda pendiente la verificación en producción.

## Si Claude no está disponible

Cada mensaje del agente general usa la política del negocio. Salvo las dos cuentas de `WHATSAPP_ENGINE["con_respaldo"]`, el chat solo se envía a Claude. Una falla breve conserva los reintentos del SDK y del orquestador. Sin clave o sin saldo se deriva de inmediato. El negocio recibe la derivación por su grupo o número configurado. Sin destino, la consulta queda pendiente de atención. Al contacto solo le llega el aviso habitual de derivación.

Se usa `planes.devolver_prepago` cuando no hubo respuesta. La devolución existente comprueba si se registró gasto desde el inicio de la consulta. El aviso de saldo agotado a ASXUM reutiliza `whatsapp_claude_sin_saldo` y no incluye el chat. El aviso preventivo de `scripts/revisar-salud.py` sigue separado.

## Reportar una respuesta

En Conversaciones, el dueño puede elegir **Esta respuesta estuvo mal**, indicar qué debió decir el agente y revisar el fragmento antes de compartirlo. Puede cancelar si todavía aparecen datos privados. La ocultación usa reglas y puede omitir formatos poco comunes. El servidor vuelve a leer el chat y exige que el contenido coincida con la vista previa.

Solo se ofrece la acción para envíos del agente identificados desde este cambio. El historial anterior incluye respuestas manuales con la misma marca de salida. El índice de autoría guarda en la memoria del negocio la huella del identificador y la referencia al contacto. El reporte confirmado guarda la pregunta anterior visible, la respuesta y el comentario con datos ocultos, junto con el negocio, la huella, fecha y estado. Los límites están en `REPORTES`.

En **Conectar**, el administrador puede revisar los reportes del negocio seleccionado, resolverlos y copiar un caso JSON. Copiar no llama al modelo.

## Aviso informativo

Antes de mostrar el QR, iniciar la vinculación o guardar un número se exige aceptar la versión vigente de `AVISO_DATOS`. Al cambiar el texto hay que cambiar su versión. Un negocio ya conectado conserva su servicio y ve el aviso al entrar. Tanto las aceptaciones con fecha y versión como los reportes se guardan en tablas independientes de la base SQLite que ya se respalda junto con el saldo.
