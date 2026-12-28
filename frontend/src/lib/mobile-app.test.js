import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import test from 'node:test'

const asset = path => readFileSync(new URL('../../public/' + path, import.meta.url))

test('El manifiesto abre el panel y usa iconos de las dimensiones declaradas', () => {
  const manifest = JSON.parse(asset('manifest.webmanifest'))
  assert.equal(manifest.display, 'standalone')
  assert.equal(manifest.start_url, '/')
  assert.deepEqual(manifest.icons.map(i => i.sizes), ['192x192', '512x512'])
  for (const icon of manifest.icons) {
    const png = asset(icon.src.slice(1))
    assert.equal(icon.sizes, png.readUInt32BE(16) + 'x' + png.readUInt32BE(20))
  }
})

test('Sin conexión solo sustituye navegaciones, nunca llamadas a la API', async () => {
  const origin = 'https://dashboard.example'
  let handle
  runInNewContext(asset('sw.js').toString(), {
    self: { location: { origin }, addEventListener(type, fn) { if (type === 'fetch') handle = fn } },
    fetch: async () => { throw new Error('sin red') }, URL, Response,
  })
  function navigate(path, mode = 'navigate', method = 'GET') {
    let response
    handle({ request: { url: new URL(path, origin).href, mode, method }, respondWith(value) { response = value } })
    return response
  }
  assert.equal(navigate('/api/clients'), undefined)
  assert.equal(navigate('/api'), undefined)
  assert.equal(navigate('/whatsapp', 'cors'), undefined)
  assert.equal(navigate('/whatsapp', 'navigate', 'POST'), undefined)
  assert.equal(navigate('https://example.org/'), undefined)
  const response = await navigate('/whatsapp?tab=bandeja')
  assert.equal(response.status, 503)
  assert.equal(response.headers.get('Cache-Control'), 'no-store')
  assert.match(await response.text(), /Reintentar/)
})
