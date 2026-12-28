import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '../lib/api'
import { Button, Card, SectionTitle } from './ui'
import { Dialog, DialogContent, DialogTitle } from './ui/dialog'

function Caso({ caso }) {
  return <dl className="space-y-2 whitespace-pre-wrap text-sm [overflow-wrap:anywhere]">
    <div><dt className="font-semibold">Pregunta anterior</dt><dd>{caso.pregunta || 'Sin pregunta visible'}</dd></div>
    <div><dt className="font-semibold">Respuesta del agente</dt><dd>{caso.respuesta_mala}</dd></div>
    <div><dt className="font-semibold">Qué debió decir</dt><dd>{caso.respuesta_esperada || 'Sin comentario'}</dd></div>
  </dl>
}

export function Reportar({ client, chat, mensaje, largo }) {
  const [abierto, abrir] = useState(false)
  const [comentario, escribir] = useState('')
  const [visto, revisar] = useState(null)
  const [enviado, guardar] = useState(false)
  const enviar = useMutation({
    mutationFn: () => api.reportar(client, { chat, mensaje, comentario, visto, confirmar: !!visto }),
    onSuccess: data => {
      if (!data.guardado) return revisar(data)
      abrir(false)
      guardar(true)
    },
  })
  function cambiar(valor) {
    if (!valor && enviar.isPending) return
    abrir(valor)
    if (!valor) { revisar(null); escribir(''); enviar.reset() }
  }
  if (enviado) return <p className="mb-4 text-xs" role="status">Respuesta reportada</p>
  return <>
    <button className="mb-4 text-xs underline underline-offset-2" onClick={() => cambiar(true)}>
      Esta respuesta estuvo mal
    </button>
    {/* Diálogo de Radix, igual que el chat a pantalla completa del teléfono: uno nativo
        quedaba sin responder al toque y cerraba la conversación. */}
    <Dialog open={abierto} onOpenChange={cambiar}>
      <DialogContent hideClose aria-describedby={undefined} className="max-h-[85dvh] w-[min(92vw,30rem)] space-y-4">
        <DialogTitle>{visto ? 'Esto se compartirá con ASXUM' : 'Reportar respuesta a ASXUM'}</DialogTitle>
        {visto ? <>
          <Caso caso={visto} />
          <p className="text-sm">Confirma solo si no quedan datos privados.</p>
        </> : <label className="block text-sm">¿Qué debió decir? (opcional)
          <textarea className="mt-2 block w-full rounded-lg border p-2" rows={4} maxLength={largo}
            disabled={enviar.isPending} value={comentario} onChange={e => escribir(e.target.value)} />
        </label>}
        {enviar.isError && <p role="alert">{enviar.error.message}</p>}
        <div className="flex flex-wrap gap-2">
          <Button variant="soft" disabled={enviar.isPending} onClick={() => cambiar(false)}>Cancelar</Button>
          {visto && <Button variant="soft" disabled={enviar.isPending} onClick={() => { revisar(null); enviar.reset() }}>Editar</Button>}
          <Button variant="accent" disabled={enviar.isPending} onClick={() => enviar.mutate()}>
            {visto ? 'Confirmar y enviar' : 'Revisar antes de enviar'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  </>
}

export function Reportes({ client }) {
  const qc = useQueryClient()
  const queryKey = ['reportes', client]
  const { data, error } = useQuery({ queryKey, queryFn: () => api.reportes(client) })
  const resolver = useMutation({
    mutationFn: id => api.resolverReporte(client, id),
    onSuccess: () => qc.invalidateQueries({ queryKey }),
    onError: e => toast.error(e.message),
  })
  async function copiar(caso) {
    try {
      await navigator.clipboard.writeText(JSON.stringify(caso, null, 2))
      toast.success('Caso de prueba copiado')
    } catch {
      toast.error('El navegador no permitió copiar el caso.')
    }
  }
  return <Card className="space-y-3 p-5">
    <SectionTitle>Respuestas reportadas por este negocio</SectionTitle>
    {error && <p role="alert">{error.message}</p>}
    {data?.length === 0 && <p>Sin reportes.</p>}
    {data?.map(r => <details key={r.id} className="space-y-3 border-t pt-3">
      <summary className="cursor-pointer">{r.resuelto ? 'Resuelto' : 'Pendiente'} · {new Date(r.fecha).toLocaleString('es-CL')}</summary>
      <Caso caso={r.caso} />
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => copiar(r.caso)}>Copiar caso de prueba en JSON</Button>
        {!r.resuelto && <Button disabled={resolver.isPending} onClick={() => resolver.mutate(r.id)}>Marcar como resuelto</Button>}
      </div>
    </details>)}
  </Card>
}
