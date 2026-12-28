import test from 'node:test'
import assert from 'node:assert/strict'
import { mobileDestinations } from './mobile-nav.js'
import { PAGE_ROLES, canSeePage, canStartPipeline, homePath } from './roles.js'

for (const role of ['admin', 'cco', 'cro', 'cto', 'operador']) {
  test('Navegación móvil sin rutas ajenas a ' + role, () => {
    const items = Object.keys(PAGE_ROLES).filter(to => canSeePage(to, role, true)).map(to => ({ to }))
    const links = mobileDestinations([{ items }]).map(item => item.to)
    assert.equal(links[0], homePath(role))
    assert.ok(links.length <= 4 && links.every(to => canSeePage(to, role, true)))
    assert.equal(links.includes('/whatsapp'), canSeePage('/whatsapp', role, true))
    if (role === 'operador') assert.deepEqual(links, ['/pipeline', '/leads', '/agentes'])
  })
}

test('El dueño de un negocio llega a sus conversaciones y a Conectar desde la barra', () => {
  const items = Object.keys(PAGE_ROLES).filter(to => canSeePage(to, 'cliente', true)).map(to => ({ to }))
  assert.deepEqual(mobileDestinations([{ items }]).map(item => item.to), ['/conectar', '/conversaciones'])
})

test('Buscar leads solo se ofrece a roles con acceso al inicio del pipeline', () => {
  for (const role of ['admin', 'cro', 'cto', 'operador']) assert.ok(canStartPipeline(role, true))
  for (const role of ['cco', null, 'desconocido']) assert.equal(canStartPipeline(role, true), false)
  assert.ok(canStartPipeline(null, false))
})
