import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '../../lib/api'
import { Button, Card, SectionTitle } from '../ui'
import { chatLabel } from '../whatsapp/presentation'

function Propuesta({ p, guardar, ocupado }) {
  const [editar, setEditar] = useState(false)
  const [texto, setTexto] = useState(p.propuesta)
  const bloqueada = ocupado || p.estado === 'enviando'
  return (
    <article className="min-w-0 space-y-3 border-t border-zinc-200 pt-4 text-sm [overflow-wrap:anywhere]">
      <header className="flex flex-wrap justify-between gap-2 text-xs text-zinc-500">
        <strong>{chatLabel({ id: p.chat, name: p.nombre || p.chat })}</strong>
        <time dateTime={p.fecha}>{new Date(p.fecha).toLocaleString('es-CL')}</time>
      </header>
      <p className="whitespace-pre-wrap">{p.pregunta}</p>
      {editar ? (
        <label className="block">Tu respuesta
          <textarea className="mt-1 w-full rounded-xl border p-3 text-base" rows={5}
            value={texto} onChange={e => setTexto(e.target.value)} disabled={bloqueada} />
        </label>
      ) : <p className="whitespace-pre-wrap rounded-xl bg-zinc-100 p-3"><strong>Propuesta</strong>{'\n'}{p.propuesta}</p>}
      {p.error && <p role="alert" className="text-red-700">{p.error}</p>}
      {p.estado === 'enviando' ? <p>Enviando…</p> : (
        <div className="flex flex-wrap gap-2">
          <Button variant="accent" className="min-h-11" disabled={bloqueada || !texto.trim()}
            onClick={() => guardar({ ruta: p.id + '/enviar', correccion: editar ? texto : undefined })}>
            {editar ? 'Corregir y enviar' : 'Enviar'}
          </Button>
          <Button variant="soft" className="min-h-11" disabled={bloqueada}
            onClick={() => { setTexto(p.propuesta); setEditar(!editar) }}>{editar ? 'Cancelar' : 'Corregir'}</Button>
          <Button variant="soft" className="min-h-11" disabled={bloqueada}
            onClick={() => guardar({ ruta: p.id + '/descartar' })}>Descartar</Button>
        </div>
      )}
    </article>
  )
}

export default function Aprendiz({ client, activo }) {
  const qc = useQueryClient()
  const queryKey = ['aprendiz', client]
  const { data, error } = useQuery({
    queryKey, queryFn: () => api.aprendiz(client), refetchInterval: activo ? 10000 : false,
  })
  const guardar = useMutation({
    mutationFn: ({ ruta, correccion }) => api.aprendizAccion(client, ruta, correccion),
    onSuccess: d => toast.success(d.enviada ? 'Respuesta enviada' : d.borrado ? 'Ejemplo borrado' : 'Propuesta descartada'),
    onError: e => toast.error(e.message),
    onSettled: () => qc.invalidateQueries({ queryKey }),
  })
  if (!activo && !data?.total && !data?.ejemplos.length && !error) return null
  return (
    <Card className="min-w-0 space-y-4 p-4 sm:p-6">
      <SectionTitle>Respuestas por aprobar</SectionTitle>
      {error && <p role="alert">{error.message}</p>}
      {!error && !data && <p>Buscando respuestas…</p>}
      {data && <>
        <p className="text-sm text-zinc-600">
          {data.total ? `${data.sin_cambios} de las últimas ${data.total} respuestas se enviaron sin cambios. ` : ''}
          {activo && 'Tú decides cuándo pasar a automático. Cada propuesta cuenta como una respuesta de tu plan.'}
        </p>
        {activo && !data.pendientes.length && <p className="text-sm">No hay respuestas pendientes.</p>}
        {activo && data.pendientes.map(p => <Propuesta key={p.id} p={p} guardar={guardar.mutate} ocupado={guardar.isPending} />)}
        <details className="text-sm">
          <summary className="cursor-pointer py-2 font-medium">Ejemplos de tu negocio ({data.ejemplos.length})</summary>
          <p>El agente usa tus correcciones como guía. Evita incluir datos personales.</p>
          {data.ejemplos.map(e => (
            <div key={e.id} className="mt-3 space-y-2 border-t pt-3 [overflow-wrap:anywhere]">
              <p><strong>Pregunta</strong> {e.pregunta}</p>
              <p><strong>Propuesta</strong> {e.propuesta}</p>
              <p><strong>Corrección</strong> {e.correccion}</p>
              <Button variant="soft" disabled={guardar.isPending}
                onClick={() => guardar.mutate({ ruta: 'ejemplos/' + e.id + '/borrar' })}>Borrar ejemplo</Button>
            </div>
          ))}
        </details>
      </>}
    </Card>
  )
}
