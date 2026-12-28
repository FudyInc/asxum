// El historial solo guarda una referencia opaca. Al desmontar la bandeja
// (cambio de cliente, de número o de sesión) las referencias caducan.
export function createInboxHistory() {
  const chats = new Map()
  return {
    open(chatId, profile, fromAlert) {
      const key = crypto.getRandomValues(new Uint32Array(4)).join('-')
      chats.set(key, chatId)
      return { waPanel: { key, profile, fromAlert } }
    },
    read(state) {
      const panel = state?.waPanel
      const chatId = chats.get(panel?.key)
      return chatId ? { ...panel, chatId } : null
    },
  }
}

// Solo memoria de la bandeja montada. Ni el historial ni localStorage guardan texto.
export function updateDraft(previous, id, value, expected) {
  if (expected !== undefined && previous.get(id) !== expected) return previous
  const next = new Map(previous)
  if (value) next.set(id, value)
  else next.delete(id)
  return next
}
