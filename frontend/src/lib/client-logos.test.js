import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { clientLogo } from './client-logos.js'

test('los logos registrados existen en public', () => {
  for (const id of ['losetaschile', 'zeroai', 'importus']) {
    assert.ok(existsSync(new URL('../../public' + clientLogo(id), import.meta.url)), id)
  }
})

test('un negocio sin logo no inventa una imagen', () => {
  for (const id of ['acme', '', null, undefined, 'constructor']) assert.equal(clientLogo(id), null)
})
