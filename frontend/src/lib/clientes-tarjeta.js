/* Lógica pura de la página Clientes (pages/Clientes.jsx): qué dice cada tarjeta sobre el
   agente de WhatsApp del negocio y cómo se filtra la cartera. Qué cuenta como «listo» lo
   decide el backend (/api/onboarding/status); aquí solo se resume para operar. */
import { construirPasos, conteo, siguientePaso } from './onboarding-pasos.js'

// Con más de estos clientes aparece la búsqueda; con menos, la cartera se ve entera.
export const MAX_SIN_BUSQUEDA = 6

/* Estado del agente en una palabra + una frase, a partir del checklist de onboarding.
   - sin datos (cargando o error) → 'desconocido': no se afirma nada que no se vio.
   - todo lo obligatorio listo   → 'listo', salvo que no esté respondiendo solo: sin
     conversaciones o en manual → 'pausa'; en aprendiz → 'aprendiz'.
   - WhatsApp conectado, falta otra cosa → 'falta' («Conectado, falta …»).
   - sin WhatsApp                → 'falta' («Falta conectar WhatsApp»). */
export function resumenAgente(status) {
  if (!status || !Array.isArray(status.items)) {
    return { estado: 'desconocido', palabra: 'Sin datos', frase: 'No se pudo leer el estado del agente.', listos: null, total: null, conectado: null }
  }
  const pasos = construirPasos(status.items)
  const { listos, total } = conteo(pasos)
  const conectado = !!pasos.find((p) => p.clave === 'whatsapp_conectado')?.ok
  const siguiente = siguientePaso(pasos)
  // `listo` del backend manda; sin él, se deduce de lo obligatorio.
  const listo = typeof status.listo === 'boolean' ? status.listo && !siguiente : !siguiente
  if (listo && status.sin_saldo) return { estado: 'pausa', palabra: 'Sin saldo', frase: 'No responde: se acabaron sus conversaciones.', listos, total, conectado }
  if (listo && status.modo === 'manual') return { estado: 'pausa', palabra: 'Manual', frase: 'Configurado, pero en modo manual: no responde solo.', listos, total, conectado }
  if (listo && status.modo === 'aprendiz') return { estado: 'aprendiz', palabra: 'Aprendiz', frase: 'Propone respuestas y espera tu aprobación.', listos, total, conectado }
  if (listo) return { estado: 'listo', palabra: 'Listo', frase: 'El agente tiene todo lo obligatorio.', listos, total, conectado }
  if (!conectado) return { estado: 'falta', palabra: 'Falta', frase: 'Falta conectar WhatsApp.', listos, total, conectado }
  return {
    estado: 'falta', palabra: 'Falta',
    frase: `Conectado; falta ${siguiente ? siguiente.titulo.toLowerCase() : 'revisar el alta'}.`,
    listos, total, conectado,
  }
}

// El id interno: solo letras y números. Las tildes y la ñ pasan a su letra base.
export const idDeNombre = (nombre) => normalizar(nombre).replace(/[^a-z0-9]/g, '')

// «$79.000» → 79000. Vacío → null; algo que no es un monto → NaN.
export function montoClp(texto) {
  const limpio = String(texto ?? '').replace(/[$\s.]/g, '')
  if (!limpio) return null
  return /^\d+$/.test(limpio) ? Number(limpio) : NaN
}

export function textoPasos(resumen) {
  if (resumen?.listos == null) return 'Pasos sin leer'
  return `${resumen.listos} de ${resumen.total} pasos listos`
}

export function mostrarBusqueda(n) {
  return n > MAX_SIN_BUSQUEDA
}

// Sin tildes ni mayúsculas: «máR» encuentra «Mar Austral».
export const normalizar = (s) => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim()

/* Filtra por id o por nombre visible. `etiqueta` es la función que da el nombre visible
   (useClientLabel); sin consulta devuelve la lista tal cual. */
export function filtrarClientes(cuentas = [], consulta = '', etiqueta = (c) => c) {
  const q = normalizar(consulta)
  if (!q) return cuentas || []
  return (cuentas || []).filter((a) => normalizar(a.client).includes(q) || normalizar(etiqueta(a.client)).includes(q))
}

export function rutaOnboarding(cliente) {
  return `/clientes/${encodeURIComponent(cliente)}/onboarding`
}
