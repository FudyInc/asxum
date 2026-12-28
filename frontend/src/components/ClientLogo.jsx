import { useState } from 'react'
import { cn } from '../lib/utils'
import { clientLogo } from '../lib/client-logos'

/* Logo del negocio. Si no hay o no carga, muestra `fallback` (por defecto, nada). Es
   decorativo: siempre va junto al nombre escrito, por eso los lectores de pantalla lo saltan. */
export default function ClientLogo({ id, size = 22, className, fallback = null }) {
  const src = clientLogo(id)
  const [failed, setFailed] = useState(null)
  if (!src || failed === src) return fallback
  return <img src={src} alt="" aria-hidden="true" onError={() => setFailed(src)}
    style={{ width: size, height: size, borderRadius: Math.round(size * 0.28) }}
    className={cn('shrink-0 border border-zinc-900/10 bg-white object-contain dark:border-white/10', className)} />
}
