import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createInboxHistory, updateDraft } from './mobile-inbox.js'

test('volver a una ficha solo restaura el mismo negocio y número', () => {
  const inbox = createInboxHistory()
  const other = createInboxHistory()
  const state = inbox.open('contacto@c.us', true, false)
  assert.equal(inbox.read(state).profile, true)
  assert.equal(inbox.read(state).chatId, 'contacto@c.us')
  assert.equal(JSON.stringify(state).includes('contacto'), false)
  assert.equal(other.read(state), null)
  assert.equal(inbox.read(null), null)
})

test('una confirmación tardía no borra otro chat ni un borrador posterior', () => {
  const first = updateDraft(new Map(), 'chat1', 'hola')
  const second = updateDraft(first, 'chat2', 'otro')
  const edited = updateDraft(second, 'chat1', 'nuevo')
  assert.equal(updateDraft(edited, 'chat1', '', 'hola').get('chat1'), 'nuevo')
  const sent = updateDraft(second, 'chat1', '', 'hola')
  assert.equal(sent.has('chat1'), false)
  assert.equal(sent.get('chat2'), 'otro')
  assert.equal(first.size, 1)
})
