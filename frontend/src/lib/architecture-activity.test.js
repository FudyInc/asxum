import test from 'node:test'
import assert from 'node:assert/strict'
import { architectureActivity, motivoError } from './architecture-activity.js'

test('la vista operativa no presenta fixtures como actividad o motores reales', () => {
  const engines = ['mock', "<Mock name='mock.primary.model'>", 'ScriptedBackend', 'BoomBackend', 'qwen2.5:14b', 'OpenAIBackend']
  const data = { recientes: engines.map((engine, i) => ({ agent: 'PROSPECTOR', engine, ms: i * 100, status: i === 5 ? 'error' : 'done' })), eventos: 200, agentes: [{ agent: 'CONCIERGE', corridas: 190 }] }
  const result = architectureActivity(data)
  assert.equal(result.eventos, 2)
  assert.equal(result.agentes.length, 1)
  assert.equal(result.agentes[0].corridas, 2)
  assert.equal(result.agentes[0].errores, 1)
  assert.deepEqual(result.agentes[0].engines, ['qwen2.5:14b', 'OpenAIBackend'])
  assert.equal(data.recientes.length, 6)
})

test('no oculta errores sin motor informado', () => {
  const result = architectureActivity({ recientes: [{ agent: 'PROSPECTOR', status: 'error' }] })
  assert.equal(result.eventos, 1)
  assert.equal(result.agentes[0].errores, 1)
  assert.deepEqual(result.agentes[0].engines, [])
})

test('sin ejecuciones reales la vista queda sin actividad', () => {
  assert.deepEqual(architectureActivity().agentes, [])
  assert.equal(architectureActivity({ recientes: [{ engine: 'mock' }] }).eventos, 0)
})

test('ni las pruebas ni los errores antiguos cuentan como fallas vigentes', () => {
  const ahora = 1_000_000, h = 3600
  const e = (ts, extra) => ({ agent: 'CONCIERGE', engine: 'x', status: 'error', ts, ...extra })
  const data = { errores_horas: 24, claude_sin_saldo_desde: 5, recientes: [
    e(ahora - h, { motivo: 'limite' }), e(ahora - 2 * h, { prueba: true }), e(ahora - 25 * h)] }
  const result = architectureActivity(data, ahora)
  assert.equal(result.agentes[0].errores, 1)
  assert.equal(result.eventos, 2)
  assert.deepEqual(result.recientes.map(x => x.errorVigente), [true, false, false])
  assert.equal(result.sinSaldoDesde, 5)
  assert.equal(motivoError(data.recientes[0]), 'Demasiadas solicitudes por minuto')
  assert.equal(motivoError(data.recientes[2]), 'Causa no registrada')
  assert.equal(motivoError({ status: 'done' }), '')
})
