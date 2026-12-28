// La ventana operativa excluye fixtures antiguas; el historial almacenado no cambia.
// `ahora` en segundos. Las pruebas automáticas se listan, pero no cuentan como trabajo ni
// como fallas; y solo es error vigente el de las últimas `errores_horas`.
export function architectureActivity(data, ahora = Date.now() / 1000) {
  const horas = data?.errores_horas || 24
  const recientes = (data?.recientes || []).filter(e => {
    const engine = String(e.engine || '')
    return !/mock|scriptedbackend|boombackend/i.test(engine)
  }).map(e => ({ ...e, errorVigente: e.status === 'error' && !e.prueba && !(ahora - e.ts > horas * 3600) }))
  const operativas = recientes.filter(e => !e.prueba)
  const groups = new Map()
  for (const e of operativas) {
    if (!groups.has(e.agent)) groups.set(e.agent, [])
    groups.get(e.agent).push(e)
  }
  const agentes = [...groups].map(([agent, events]) => {
    const times = events.map(e => Number(e.ms) || 0).sort((a, b) => a - b)
    return {
      agent, corridas: events.length, errores: events.filter(e => e.errorVigente).length,
      engines: [...new Set(events.map(e => e.engine).filter(Boolean))],
      ms_mediana: times[Math.floor(times.length / 2)],
    }
  })
  return { recientes, operativas, agentes, horas, eventos: operativas.length, max_eventos: data?.max_eventos || 200,
    sinSaldoDesde: data?.claude_sin_saldo_desde || null }
}

const MOTIVOS = {
  saldo: 'Sin saldo', limite: 'Demasiadas solicitudes por minuto', conexion: 'El motor no respondió',
  respuesta: 'El motor respondió algo que no se pudo leer', otro: 'Causa sin identificar',
}
export const motivoError = e => e.status === 'error' ? MOTIVOS[e.motivo] || 'Causa no registrada' : ''
