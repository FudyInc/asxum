import assert from 'node:assert/strict'
import test from 'node:test'
import { formatPhone, leadIdentity } from './leadIdentity.js'

test('nombre como título y teléfono conservado aunque exista correo', () => {
  assert.deepEqual(leadIdentity({ name: '  María   Pérez ', company: '  Piscinas  Sur ', phone: '+56 9 0000 0001', email: 'cliente@example.test' }), {
    title: 'María Pérez', unnamed: false, company: 'Piscinas Sur', phone: '+56 9 0000 0001', email: 'cliente@example.test',
  })
})

test('números y puntuación no sustituyen un nombre ausente', () => {
  for (const name of [null, '', '   ', '56900000001', '+56 (9) 0000-0001', ' ... ', 123]) {
    assert.equal(leadIdentity({ name, company: '+56 9 0000 0001', key: 'private-contact-key' }).title, 'Sin nombre registrado')
  }
})

test('empresa real sirve de título cuando falta el nombre', () => {
  assert.deepEqual(leadIdentity({ company: '  Piscinas   Sur ', phone: '56900000001' }), {
    title: 'Piscinas Sur', unnamed: false, company: '', phone: '+56 9 0000 0001', email: '',
  })
})

test('no se duplica empresa igual al nombre ni se usa número como empresa', () => {
  assert.equal(leadIdentity({ name: 'María Pérez', company: ' maría   pérez ' }).company, '')
  assert.equal(leadIdentity({ name: 'María Pérez', company: '56900000001' }).company, '')
})

test('no inventa identidad desde key ni modifica datos recibidos', () => {
  const original = Object.freeze({ name: ' 李   明 ', phone: ' 56900000001 ', key: 'opaque-key' })
  assert.equal(leadIdentity(original).title, '李 明')
  assert.equal(leadIdentity(original).phone, '+56 9 0000 0001')
  assert.equal(leadIdentity({ key: 'opaque-key' }).title, 'Sin nombre registrado')
  assert.equal(leadIdentity().title, 'Sin nombre registrado')
})

test('sin nombre, el título es el teléfono o el correo y queda marcado como sin nombre', () => {
  const lead = leadIdentity({ name: '56900000001', phone: '56900000001', email: 'a@example.test' })
  assert.equal(lead.title, '+56 9 0000 0001')
  assert.equal(lead.unnamed, true)
  assert.equal(leadIdentity({ email: 'a@example.test' }).title, 'a@example.test')
})

test('solo se reordena un celular chileno completo', () => {
  assert.equal(formatPhone('+56 (9) 1234-5678'), '+56 9 1234 5678')
  assert.equal(formatPhone('5491112345678'), '5491112345678')
  assert.equal(formatPhone('12345'), '12345')
})
