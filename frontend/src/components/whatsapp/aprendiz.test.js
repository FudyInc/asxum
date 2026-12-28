import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chatStatus, statusLabels } from './presentation.js'
import { effectiveResponseMode } from './tabs.js'

test('Aprendiz distingue la aprobación de las derivaciones y los grupos', () => {
  const mode = effectiveResponseMode({ response_mode: 'aprendiz' })
  assert.equal(statusLabels[chatStatus({}, mode)], 'Aprendiz')
  assert.equal(chatStatus({ isGroup: true }, mode), 'unknown')
  assert.equal(chatStatus({ handoff: { reason: 'El equipo tomó el chat' } }, mode), 'paused')
  assert.equal(chatStatus({}, mode, true), 'attention')
})
