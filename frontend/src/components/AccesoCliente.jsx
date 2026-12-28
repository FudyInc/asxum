import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Plug, X } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '../lib/api'
import { avisoCobertura, conversaciones } from '../lib/conectar'
import { useClientLabel } from '../lib/clientLabels'
import { Button, Input, SectionTitle, Skeleton } from './ui'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from './ui/dialog'

// crypto.randomUUID solo existe en https o localhost.
const nuevoId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')

/* Solo administrador: crear la cuenta con la que entra un negocio y sumarle conversaciones. */
export default function AccesoCliente({ client, onAbrirConexiones, onClose }) {
  const nombre = useClientLabel()(client)
  const qc = useQueryClient()
  const clave = ['accesos', client]
  const { data, error, isLoading } = useQuery({ queryKey: clave, queryFn: () => api.accesos(client), retry: false })
  const refrescar = () => { qc.invalidateQueries({ queryKey: clave }); qc.invalidateQueries({ queryKey: ['conectar', client] }) }
  return (
    <Dialog open onOpenChange={(abierto) => { if (!abierto) onClose() }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Acceso y conversaciones de {nombre}</DialogTitle>
          <DialogDescription>Entra solo a su negocio. Conecta sus canales y usa las conversaciones que tú le asignes.</DialogDescription>
        </DialogHeader>
        {isLoading && <Skeleton className="h-40 w-full" />}
        {error && <p role="alert" className="text-sm text-rose-600">{error.message}</p>}
        {data?.administrado && <p className="text-sm text-zinc-600">Este negocio tiene un plan fijo y lo administras tú: no usa saldo ni acceso de cliente.</p>}
        {data && !data.administrado && (
          <div className="space-y-6">
            <Accesos client={client} usuarios={data.usuarios} onCambio={refrescar} />
            {data.saldo.prepago && <Saldo client={client} saldo={data.saldo} cobertura={data.cobertura} onCambio={refrescar} />}
            <Fabrica client={client} plantilla={data.plantilla} plantillas={data.plantillas || []} onCambio={refrescar} />
            <AnunciosMeta client={client} meta={data.meta} onCambio={refrescar} />
            <Button variant="soft" onClick={onAbrirConexiones}><Plug size={14} /> Ver sus conexiones</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

function Accesos({ client, usuarios, onCambio }) {
  const [usuario, setUsuario] = useState('')
  const [quitando, setQuitando] = useState(null)
  const crear = useMutation({ mutationFn: ({ u, confirmar }) => api.crearAcceso(client, u, confirmar), onSuccess: (d) => { if (d.creado) { setUsuario(''); onCambio() } } })
  const quitar = useMutation({ mutationFn: (u) => api.quitarAcceso(client, u), onSuccess: () => { setQuitando(null); onCambio() }, onError: (e) => toast.error(e.message) })
  const copiar = async () => {
    const texto = `Entra a ${window.location.origin}\nUsuario: ${crear.data.usuario}\nContraseña: ${crear.data.clave}`
    try { await navigator.clipboard.writeText(texto); toast.success('Datos de acceso copiados') }
    catch { toast.error('No se pudo copiar: selecciónalos a mano') }
  }
  return (
    <div className="space-y-3">
      <SectionTitle className="text-sm">Acceso</SectionTitle>
      {usuarios.map((u) => (
        <div key={u} className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <b className="min-w-0 break-all">{u}</b>
          <span className="flex gap-1">
            <Button variant="ghost" size="sm" onClick={() => crear.mutate({ u })} disabled={crear.isPending}>Nueva contraseña</Button>
            {quitando === u
              ? <Button variant="destructive" size="sm" onClick={() => quitar.mutate(u)} disabled={quitar.isPending}>Sí, quitar</Button>
              : <Button variant="ghost" size="sm" onClick={() => setQuitando(u)} aria-label={`Quitar acceso de ${u}`}><X size={13} /> Quitar</Button>}
          </span>
        </div>
      ))}
      {crear.data?.creado && (
        <div role="status" className="rounded-xl border border-champagne bg-champagne/15 p-4 text-sm text-zinc-700">
          <p>Usuario: <b>{crear.data.usuario}</b></p>
          <p className="break-all">Contraseña: <code className="font-semibold">{crear.data.clave}</code></p>
          <p className="mt-1 text-xs text-zinc-500">Cópiala ahora: no se vuelve a mostrar.</p>
          <Button variant="soft" size="sm" className="mt-3" onClick={copiar}><Copy size={13} /> Copiar datos de acceso</Button>
        </div>
      )}
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); crear.mutate({ u: usuario }) }}>
        <Input value={usuario} onChange={(e) => setUsuario(e.target.value)} aria-label="Nombre de usuario" placeholder="Nombre de usuario" autoComplete="off" className="min-w-0 flex-1" />
        <Button type="submit" variant={usuarios.length ? 'soft' : 'accent'} disabled={!usuario.trim() || crear.isPending}>Crear acceso</Button>
      </form>
      {crear.data?.aviso && (
        <div role="alert" className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p>{crear.data.aviso}</p>
          <Button variant="soft" size="sm" className="mt-3" onClick={() => crear.mutate({ u: crear.variables.u, confirmar: true })} disabled={crear.isPending}>Crear igual</Button>
        </div>
      )}
      {quitando && <p className="text-xs text-zinc-500">Solo cierra su entrada al panel: el agente sigue contestando mientras tenga saldo.</p>}
      {crear.isError && <p role="alert" className="text-sm text-rose-600">{crear.error.message}</p>}
    </div>
  )
}

/* Para un negocio que revende lo de una fábrica conocida: sus productos y el cálculo de piezas. */
function Fabrica({ client, plantilla, plantillas, onCambio }) {
  const guardar = useMutation({
    mutationFn: (v) => api.asignarPlantilla(client, v),
    onSuccess: (d) => { onCambio(); toast.success(d.plantilla ? 'Productos de fábrica cargados' : 'Productos de fábrica quitados') },
  })
  return (
    <div className="space-y-3 border-t border-zinc-200 pt-5">
      <SectionTitle className="text-sm">Productos de fábrica</SectionTitle>
      <p className="text-xs text-zinc-500">Su agente conoce estos productos y calcula las piezas. No incluye precios, pagos, horarios ni despacho: esos los pone el negocio.</p>
      <select value={guardar.isPending ? guardar.variables : plantilla || ''} disabled={guardar.isPending} onChange={(e) => guardar.mutate(e.target.value)} aria-label="Productos de fábrica" className="w-full rounded-xl border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-800">
        <option value="">Ninguno</option>
        {plantillas.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
      </select>
      {guardar.isError && <p role="alert" className="text-sm text-rose-600">{guardar.error.message}</p>}
    </div>
  )
}

/* El negocio comparte su cuenta con ASXUM en Meta y aquí basta su número. */
function AnunciosMeta({ client, meta, onCambio }) {
  const [cuenta, setCuenta] = useState('')
  const conectar = useMutation({
    mutationFn: () => api.compartirMeta(client, cuenta),
    onSuccess: () => { setCuenta(''); onCambio(); toast.success('Anuncios conectados') },
  })
  const quitar = useMutation({ mutationFn: () => api.conectarMetaQuitar(client), onSuccess: () => { conectar.reset(); onCambio() }, onError: (e) => toast.error(e.message) })
  return (
    <div className="space-y-3 border-t border-zinc-200 pt-5">
      <SectionTitle className="text-sm">Anuncios de Meta</SectionTitle>
      {meta.compartida ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-zinc-600">
          <span className="min-w-0 break-words">Conectada: <b>{meta.cuenta_nombre || meta.cuenta}</b></span>
          <Button variant="ghost" size="sm" onClick={() => quitar.mutate()} disabled={quitar.isPending}><X size={13} /> Quitar</Button>
        </div>
      ) : meta.autorizado ? <p className="text-sm text-zinc-600">Este negocio ya conectó su propio Facebook.</p> : (
        <>
          <p className="text-xs text-zinc-500">Primero pide acceso a la cuenta en Meta y espera que el negocio lo apruebe. Después pega aquí su número.</p>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); conectar.mutate() }}>
            <Input value={cuenta} maxLength={40} onChange={(e) => setCuenta(e.target.value)} aria-label="Número de la cuenta publicitaria" placeholder="Número de la cuenta" inputMode="numeric" autoComplete="off" className="min-w-0 flex-1" />
            <Button type="submit" variant="accent" disabled={!cuenta.trim() || conectar.isPending}>{conectar.isPending ? 'Comprobando…' : 'Conectar'}</Button>
          </form>
        </>
      )}
      {conectar.data?.aviso && <p role="alert" className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900">{conectar.data.aviso}</p>}
      {conectar.isError && <p role="alert" className="text-sm text-rose-600">{conectar.error.message}</p>}
    </div>
  )
}

function Saldo({ client, saldo, cobertura, onCambio }) {
  const [cantidad, setCantidad] = useState('')
  const [nota, setNota] = useState('')
  const [idRecarga, setIdRecarga] = useState(() => nuevoId())
  const n = Number(cantidad)
  const valida = Number.isInteger(n) && n !== 0
  const cargar = useMutation({
    mutationFn: (confirmar) => api.cargarSaldo(client, { cantidad: n, nota, clave: idRecarga, confirmar }),
    onSuccess: (d) => {
      if (!d.aplicada) return                       // falta que el administrador confirme
      setCantidad(''); setNota(''); setIdRecarga(nuevoId()); onCambio()
      toast.success(`Quedan ${conversaciones(d.saldo.disponibles)} disponibles`)
    },
  })
  // Cambiar la cantidad es otra recarga: identificador nuevo y se vuelve a comprobar.
  const cambiar = (v) => { setCantidad(v); setIdRecarga(nuevoId()); cargar.reset() }
  const pendiente = cargar.data && !cargar.data.aplicada
  const aviso = avisoCobertura(pendiente ? cargar.data.cobertura : cobertura)
  return (
    <div className="space-y-3 border-t border-zinc-200 pt-5">
      <SectionTitle className="text-sm">Conversaciones</SectionTitle>
      <p className="text-sm text-zinc-600"><b className="text-2xl tabular-nums text-zinc-900">{saldo.disponibles}</b> disponibles · {saldo.usadas} usadas de {saldo.cargadas}</p>
      {aviso && <p role={pendiente ? 'alert' : undefined} className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900">{aviso}</p>}
      <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); cargar.mutate(false) }}>
        <div className="flex gap-2">
          <Input type="number" step="1" value={cantidad} onChange={(e) => cambiar(e.target.value)} aria-label="Conversaciones a sumar" placeholder="Cantidad" className="w-28" />
          <Input value={nota} maxLength={200} onChange={(e) => setNota(e.target.value)} aria-label="Nota interna" placeholder="Nota interna (opcional)" className="min-w-0 flex-1" />
        </div>
        {pendiente
          ? <Button type="button" variant="accent" onClick={() => cargar.mutate(true)} disabled={cargar.isPending}>Sumar igual</Button>
          : <Button type="submit" variant="accent" disabled={!valida || cargar.isPending}>{n < 0 ? 'Descontar' : 'Sumar conversaciones'}</Button>}
      </form>
      {cargar.isError && <p role="alert" className="text-sm text-rose-600">{cargar.error.message}</p>}
      {saldo.movimientos.length > 0 && (
        <ul className="space-y-1 text-xs text-zinc-500" aria-label="Últimos movimientos">
          {saldo.movimientos.slice(0, 5).map((m) => (
            <li key={m.fecha + m.cantidad}>{new Date(m.fecha).toLocaleDateString('es-CL')} · {m.cantidad > 0 ? '+' : ''}{m.cantidad}{m.nota ? ` · ${m.nota}` : ''}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
