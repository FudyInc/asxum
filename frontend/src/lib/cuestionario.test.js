import test from 'node:test'
import assert from 'node:assert/strict'
import { alternarOpcion, mismasRespuestas } from './cuestionario.js'

test('marcar y desmarcar no toca la lista original', () => {
  const lista = ['a']
  assert.deepEqual(alternarOpcion(lista, 'b'), ['a', 'b'])
  assert.deepEqual(alternarOpcion(lista, 'a'), [])
  assert.deepEqual(lista, ['a'])
})

test('solo cuenta como cambio lo que de verdad cambió', () => {
  const base = { trato: 'tu', datos: ['a', 'b'], evitar: '' }
  assert.equal(mismasRespuestas(base, { datos: ['b', 'a'], evitar: ' ', trato: 'tu' }), true)
  assert.equal(mismasRespuestas(base, { ...base, trato: 'usted' }), false)
  assert.equal(mismasRespuestas(base, { ...base, datos: ['a'] }), false)
})
