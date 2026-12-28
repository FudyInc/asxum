# Dashboard móvil de ASXUM

La versión móvil del [panel](https://zeroai-six.vercel.app) se publicó por primera vez el 26 de diciembre de 2026 desde una carpeta local, sin pasar por Git, y los despliegues siguientes desde `main` la reemplazaron. Desde el 27 de diciembre forma parte de `main`. El panel se publica solo desde ahí.

Las pruebas de interacción se hicieron en Chromium con datos ficticios. Falta comprobar el uso con sesión real y dispositivos físicos.

[Menú](capturas/movil/menu.png) · [Bandeja](capturas/movil/bandeja.png) · [Chat](capturas/movil/chat.png) · [Ficha](capturas/movil/ficha.png)

## Uso

En teléfonos la barra inferior muestra hasta cuatro accesos según el rol, más **Menú**. El dueño de un negocio ve **Conversaciones** y **Conectar**. Desde el menú se puede cambiar el tema y, con permiso, buscar leads. La lupa superior abre la búsqueda de páginas, negocios y leads. El selector del encabezado cambia el negocio activo.

En WhatsApp, debajo de 1100 px, toca una conversación para abrir el chat a pantalla completa. El botón de ficha muestra los datos del contacto. Atrás devuelve al chat y luego a la lista. El control junto al interruptor general permite desplegar el estado del agente. Enter agrega una línea y el botón de envío manda la respuesta. Cada borrador se mantiene en memoria mientras siga montada la bandeja del mismo negocio y número. Cambiar de negocio, salir de la página o recargar puede descartarlo.

## Instalación web

Abre el dashboard publicado con HTTPS y ve a **Menú → Instalar ASXUM**. Si el navegador ofrece la instalación, confirma en su diálogo. Si no, se muestran instrucciones para añadir el acceso desde el menú del navegador. No se requiere una cuenta de tienda para este flujo.

La aplicación requiere internet. En la compilación de producción un service worker muestra una página de reintento si falla la navegación por falta de red. No intercepta la API ni guarda respuestas en Cache Storage. No se implementaron avisos push en segundo plano, envíos fuera de línea ni paquetes para tiendas.

## Auditoría local

| Área | Qué se comprobó |
| --- | --- |
| Inicio, Clientes, Onboarding, Configuración y Equipo | Ajuste de títulos, acciones y formularios. Antes de los ajustes, el contenido de Onboarding ocupaba 664 px en una pantalla de 320, Equipo 447 y Configuración 439. Después, los tres ocuparon 320 px. |
| Campañas, Finanzas, Forecast y Pipeline | Distribución de indicadores, etapas y controles. |
| Agentes, Llamadas, Funciones, Preferencias, Avances, Por aprobar, Leads, Arquitectura, Vender y Ciclo | Ancho del contenido principal con datos de prueba y estados vacíos. |
| WhatsApp | Lista, chat, ficha, historial, rotación, salto de línea y borradores independientes. Comprobación adicional a 768, 1024 y 1280 px. |
| Navegación e instalación | Menú, búsqueda, selector, permisos, manifiesto, iconos, desconexión y recuperación de conectividad. |

Se probaron las 19 rutas distintas de WhatsApp y dos pestañas adicionales de Configuración a 320 y 390 px. La comprobación de ancho detecta desbordes del contenido principal. No cubre todos los diálogos, permisos ni combinaciones de datos. Las pruebas de WhatsApp interceptaron las solicitudes al servidor y no enviaron mensajes reales.

## Pendiente de comprobar en dispositivos

1. En Safari de iPhone y Chrome de Android, añadir el panel al inicio, abrirlo y comprobar el acceso a la cuenta.
2. En un chat de prueba, abrir y cerrar el teclado, girar el teléfono y verificar que el último mensaje y el botón de envío sigan visibles, también con texto grande.
3. Comprobar el gesto de volver, las zonas seguras, el cambio de negocio y la apertura desde un aviso de atención.
4. Comprobar que el alojamiento sirve el manifiesto y el service worker con el tipo de contenido adecuado y que las rutas directas abren el panel.
