import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '../../lib/api'
import { alternarOpcion, mismasRespuestas } from '../../lib/cuestionario'
import { cn } from '../../lib/util'
import { Badge, Button, Card, Input, pageState, SectionTitle, Skeleton, Spinner } from '../ui'
import { Toggle } from '../ui/neu/toggle'

/* Cómo quiere el negocio que atienda su agente. Las preguntas y lo que significa cada opción
   vienen del servidor (config.CUESTIONARIO_AGENTE); aquí solo se dibujan. */

export default function CuestionarioAgente({ client, onGuardado = () => {} }) {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ['cuestionario', client], queryFn: () => api.cuestionario(client) })
  const gate = pageState({ isLoading, error, onRetry: refetch, skeleton: <Skeleton className="h-64 w-full" /> })
  if (gate) return gate
  if (data.administrado) return null
  return <Formulario key={client} client={client} data={data} onGuardado={onGuardado} />
}

function Formulario({ client, data, onGuardado }) {
  const qc = useQueryClient()
  const [r, setR] = useState(data.respuestas)
  const guardar = useMutation({
    mutationFn: () => api.guardarCuestionario(client, r),
    onSuccess: (d) => {
      qc.setQueryData(['cuestionario', client], d)
      qc.invalidateQueries({ queryKey: ['agent-profile', client] })
      setR(d.respuestas); onGuardado(); toast.success('Listo: tu agente atenderá así')
    },
  })
  const sinCambios = data.respondido && mismasRespuestas(r, data.respuestas)
  const cambiar = (clave, valor) => { setR((a) => ({ ...a, [clave]: valor })); guardar.reset() }
  return (
    <Card className="p-6">
      <form onSubmit={(e) => { e.preventDefault(); guardar.mutate() }}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SectionTitle>Cómo quieres que atienda</SectionTitle>
          <Badge color={data.respondido ? '#16a34a' : '#b45309'}>{data.respondido ? 'Respondido' : 'Por responder'}</Badge>
        </div>
        <p className="mt-1 text-sm text-zinc-500">
          {data.respondido ? 'Puedes cambiarlo cuando quieras.' : 'Dejamos opciones de partida marcadas. Ajusta las que quieras y guarda.'}
        </p>
        <div className="mt-6 grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
          {data.preguntas.map((p) => <Pregunta key={p.clave} p={p} valor={r[p.clave]} onCambio={(v) => cambiar(p.clave, v)} />)}
        </div>
        {guardar.isError && <p role="alert" className="mt-5 text-sm text-rose-600">{guardar.error.message}</p>}
        <Button type="submit" variant="accent" className="mt-6" disabled={guardar.isPending || sinCambios}>
          {guardar.isPending ? <><Spinner /> Guardando…</> : <><Check size={14} /> {sinCambios ? 'Guardado' : 'Guardar'}</>}
        </Button>
      </form>
    </Card>
  )
}

function Pregunta({ p, valor, onCambio }) {
  const id = `cuestionario-${p.clave}`
  const ayuda = p.ayuda && <p id={`${id}-ayuda`} className="mt-0.5 text-xs text-zinc-500">{p.ayuda}</p>
  if (!p.opciones.length) {
    return (
      <div>
        <label htmlFor={id} className="text-sm font-semibold text-zinc-800">{p.texto}</label>
        {ayuda}
        <Input id={id} value={valor} maxLength={p.max} onChange={(e) => onCambio(e.target.value)} aria-describedby={p.ayuda ? `${id}-ayuda` : undefined}
          {...(p.tipo === 'telefono' ? { type: 'tel', inputMode: 'tel', placeholder: '56 9 1234 5678' } : {})} className="mt-2 w-full" />
      </div>
    )
  }
  const varias = p.tipo === 'varias'
  return (
    <fieldset className="min-w-0" aria-describedby={p.ayuda ? `${id}-ayuda` : undefined}>
      <legend className="text-sm font-semibold text-zinc-800">{p.texto}</legend>
      {ayuda}
      <div className="mt-2 flex flex-wrap gap-2">
        {p.opciones.map((o) => {
          const activa = varias ? valor.includes(o.valor) : valor === o.valor
          return (
            <Toggle key={o.valor} type="button" pressed={activa} onPressedChange={() => onCambio(varias ? alternarOpcion(valor, o.valor) : o.valor)}
              className={cn('h-auto flex-col items-start gap-0 px-3.5 py-2 text-left whitespace-normal [--neu-radius:14px]',
                'data-[state=on]:bg-champagne/30 data-[state=on]:text-gold-deep')}>
              <span className="text-xs font-semibold">{o.etiqueta}</span>
              {o.detalle && <span className="text-xs font-normal text-zinc-500">{o.detalle}</span>}
            </Toggle>
          )
        })}
      </div>
    </fieldset>
  )
}
