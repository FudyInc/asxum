// La lista ya viene filtrada por permisos en Sidebar.
// El dueño de un negocio solo tiene Conversaciones y Conectar; van al final para no
// quitarle espacio a los accesos de la agencia.
const priority = ['/', '/whatsapp', '/aprobar', '/campanas', '/pipeline', '/leads', '/agentes', '/conectar', '/conversaciones']

export function mobileDestinations(sections) {
  const byPath = new Map(sections.flatMap(section => section.items).map(item => [item.to, item]))
  return priority.map(path => byPath.get(path)).filter(Boolean).slice(0, 4)
}
