// Solo navegaciones. No almacenar el dashboard, mensajes ni respuestas de la API.
self.addEventListener('fetch', event => {
  const { request } = event
  if (request.mode !== 'navigate' || request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin || /^\/api(?:\/|$)/.test(url.pathname)) return
  event.respondWith(fetch(request).catch(() => new Response(`<!doctype html>
    <html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>ASXUM · Sin conexión</title>
    <style>body{margin:0;min-height:100dvh;display:grid;place-items:center;background:#eae6df;color:#0b0b0b;font:16px/1.5 system-ui}main{padding:24px;max-width:24rem}a{display:inline-block;padding:12px 20px;background:#0b0b0b;color:white;text-decoration:none;border-radius:24px}</style>
    <main><strong>ASXUM</strong><h1>Sin conexión</h1><p>Revisa tu conexión a internet para abrir el panel y ver los datos actualizados.</p>
    <a href="">Reintentar</a></main></html>`, {
    status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
  })))
})
