import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowRight, Building2, User, CornerDownLeft, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { CommandDialog, Command, CommandInput, CommandList, CommandEmpty, CommandItem, CommandShortcut } from './ui/command'
import { useClientLabel } from '../lib/clientLabels'
import { normalizar } from '../lib/clientes-tarjeta'
import ClientLogo from './ClientLogo'

const MIN_LEAD_QUERY = 2
const DEBOUNCE_MS = 300
const HEADINGS = { client: 'Negocios', page: 'Páginas', lead: 'Leads' }

/* Buscador rápido (Cmd/Ctrl+K): salta entre páginas, cambia de cliente, y —si
   el texto no matchea ninguna página/cliente conocido— busca leads del
   cliente seleccionado vía GET /api/leads/search (debounced). La cáscara es
   CommandDialog (components/ui/command: Radix Dialog + superficie neu, con foco
   atrapado y Esc); la lógica de filtrado y teclado sigue siendo la de aquí. */
export default function CommandPalette({ open, onClose, pages, clients, currentClient, onNavigate, onSelectClient, onOpenLead, scoped = false }) {
  const clientLabel = useClientLabel()
  const [q, setQ] = useState('')
  const [active, setActive] = useState(0)
  const [leadResults, setLeadResults] = useState([])
  const [leadSearching, setLeadSearching] = useState(false)
  const inputRef = useRef(null)
  const listRef = useRef(null)

  useEffect(() => {
    if (open) {
      setQ(''); setActive(0); setLeadResults([]); setLeadSearching(false)
      setTimeout(() => inputRef.current?.focus(), 30)
    }
  }, [open])

  // Páginas y clientes conocidos — coincidencia local, instantánea.
  const knownItems = useMemo(() => {
    const needle = normalizar(q)
    const pageItems = pages
      .filter((p) => !needle || normalizar(p.label).includes(needle))
      .map((p) => ({ kind: 'page', key: 'p:' + p.path, label: p.label, path: p.path }))
    const clientItems = scoped ? [] : (clients || [])
      .filter((c) => !needle || normalizar(c).includes(needle) || normalizar(clientLabel(c)).includes(needle))
      .map((c) => ({ kind: 'client', key: 'c:' + c, id: c, label: clientLabel(c) }))
    return [...clientItems, ...pageItems]
  }, [q, pages, clients, scoped, clientLabel])

  // Solo se busca un lead cross-cliente cuando el texto no matchea nada
  // conocido — evita un fetch de más cuando ya hay una página/cliente a mano.
  const shouldSearchLeads = !!currentClient && knownItems.length === 0 && q.trim().length >= MIN_LEAD_QUERY

  useEffect(() => {
    if (!shouldSearchLeads) { setLeadResults([]); setLeadSearching(false); return }
    const needle = q.trim()
    let cancelled = false
    setLeadResults([])
    setLeadSearching(true)
    const t = setTimeout(() => {
      api.searchLeads(currentClient, needle)
        .then((d) => { if (!cancelled) setLeadResults(d.results || []) })
        .catch(() => { if (!cancelled) setLeadResults([]) })
        .finally(() => { if (!cancelled) setLeadSearching(false) })
    }, DEBOUNCE_MS)
    return () => { cancelled = true; clearTimeout(t) }
  }, [shouldSearchLeads, q, currentClient])

  const leadItems = shouldSearchLeads
    ? leadResults.map((r) => ({
      kind: 'lead', key: 'l:' + r.client_id + ':' + r.key,
      label: r.company || r.email || r.phone || r.key,
      sub: r.email || r.phone || '', clientId: r.client_id, leadKey: r.key,
    }))
    : []

  const items = [...knownItems, ...leadItems]

  useEffect(() => { setActive(0) }, [q, leadResults])

  // Con el teclado, el resultado activo siempre queda a la vista.
  const move = (next) => {
    setActive(next)
    listRef.current?.querySelectorAll('[role=option]')[next]?.scrollIntoView({ block: 'nearest' })
  }

  const choose = (item) => {
    if (!item) return
    if (item.kind === 'page') onNavigate(item.path)
    else if (item.kind === 'client') onSelectClient(item.id)
    else if (item.kind === 'lead') { onSelectClient(item.clientId); onOpenLead(item.leadKey) }
    onClose()
  }

  const onKeyDown = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); move(Math.max(0, Math.min(active + 1, items.length - 1))) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); move(Math.max(active - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); choose(items[active]) }
    else if (e.key === 'Escape') onClose()
  }

  return (
    <CommandDialog open={open} onOpenChange={(next) => { if (!next) onClose() }}>
      <Command>
        <CommandInput
          ref={inputRef}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKeyDown}
          aria-label="Buscar"
          placeholder={scoped ? 'Ir a una página o buscar un lead…' : 'Ir a una página, cambiar de cliente o buscar un lead…'}
          trailing={leadSearching
            ? <Loader2 size={14} className="text-zinc-400 shrink-0 animate-spin" />
            : <CommandShortcut>esc</CommandShortcut>}
        />

        <div ref={listRef}><CommandList>
          {items.length === 0 && !leadSearching && (
            <CommandEmpty>{shouldSearchLeads ? 'Ningún lead coincide.' : 'Sin resultados.'}</CommandEmpty>
          )}
          {items.map((item, i) => (
            <Fragment key={item.key}>
            {item.kind !== items[i - 1]?.kind && <div role="presentation" className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-[0.13em] text-pewter">{HEADINGS[item.kind]}</div>}
            <CommandItem
              active={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => choose(item)}
            >
              {item.kind === 'page' && <ArrowRight size={15} className={i === active ? 'text-gold-deep' : 'text-zinc-400'} />}
              {item.kind === 'client' && <ClientLogo id={item.id} size={26}
                fallback={<span className="grid w-[26px] shrink-0 place-items-center"><Building2 size={15} className={i === active ? 'text-gold-deep' : 'text-zinc-400'} /></span>} />}
              {item.kind === 'lead' && <User size={15} className={i === active ? 'text-gold-deep' : 'text-zinc-400'} />}
              <span className="flex-1 min-w-0">
                <span className="block truncate capitalize">{item.label}</span>
                {item.kind === 'lead' && item.sub && <span className="block text-xs text-zinc-400 truncate normal-case">{item.sub}</span>}
              </span>
              {item.kind === 'client' && item.id === currentClient && (
                <span className="text-[10px] font-semibold text-gold-deep bg-accent/25 px-1.5 py-0.5 rounded-full shrink-0">actual</span>
              )}
              {item.kind === 'lead' && !scoped && (
                <span className="text-[10px] font-semibold inline-flex items-center gap-1 text-pewter bg-pewter/10 px-1.5 py-0.5 rounded-full shrink-0 capitalize"><ClientLogo id={item.clientId} size={16} />{clientLabel(item.clientId)}</span>
              )}
              {i === active && <CornerDownLeft size={13} className="text-zinc-300 shrink-0" />}
            </CommandItem>
            </Fragment>
          ))}
        </CommandList></div>
      </Command>
    </CommandDialog>
  )
}
