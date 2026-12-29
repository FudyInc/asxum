import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { TrendingUp } from 'lucide-react'
import { api } from '../lib/api'
import { errorText } from '../lib/util'
import { Button, Card, CountUp, Skeleton, pageState, Eyebrow, Badge } from '../components/ui'
import { Segmented } from '../components/Segmented'
import { WorkspaceHero, WorkspaceSectionHeading } from '../components/WorkspaceHero'
import { useApp } from '../App'
import { NoClient } from './Dashboard'
import { rise, fade, surface, stagger } from '../lib/motion'
import { useClientLabel } from '../lib/clientLabels'

const SCENARIOS = [
  { value: 'conservador', label: 'Conservador' },
  { value: 'base', label: 'Base' },
  { value: 'optimista', label: 'Optimista' },
]
const FACTOR = { conservador: 0.8, base: 1, optimista: 1.25 }

export default function Forecast() {
  const clientLabel = useClientLabel()
  const { client } = useApp()
  const [scen, setScen] = useState('base')
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['forecast', client], queryFn: () => api.forecast(client), enabled: !!client,
  })
  if (!client) return <NoClient />

  const gate = pageState({
    isLoading, error: error && { message: errorText(error) }, onRetry: refetch,
    skeleton: (
      <div className="space-y-4">
        <p className="text-sm text-zinc-500">Calculando la proyección…</p>
        <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-4 gap-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24 w-full" />)}</div>
      </div>
    ),
  })
  const f = data?.forecast
  const ready = !!(f?.projection && f.assumptions && f.inputs)
  // La cuenta parte de los contactos abiertos: sin ninguno, todo da cero y no proyecta nada.
  const empty = ready && !f.inputs.open
  const p = f?.projection, a = f?.assumptions, i = f?.inputs
  const k = FACTOR[scen]
  const stats = ready && !empty ? [
    { l: 'Respuestas nuevas', v: Math.round(p.expected_replies * k), prefix: '~' },
    { l: 'Reuniones', v: Math.round(p.expected_meetings * k), prefix: '~' },
    { l: 'Ventas nuevas', v: Math.round(p.expected_wins * k), prefix: '~' },
    { l: 'Monto de referencia', v: Math.round(p.expected_pipeline_clp * k), prefix: '$' },
  ] : []
  const n = (v) => v.toLocaleString('es-CL')
  const pct = (v) => (typeof v === 'number'
    ? (v * 100).toLocaleString('es-CL', { maximumFractionDigits: 1 }) + '%' : '—')
  return (
    <motion.div className="workspace-page" initial="hidden" animate="show" variants={rise}>
      <motion.div variants={fade}>
        <WorkspaceHero eyebrow="Forecast" title={`Ventas esperadas de ${clientLabel(client)}`}
          description="Cuántas ventas podrían salir de los contactos que siguen abiertos, según la etapa en que va cada uno."
          icon={TrendingUp}
          aside={ready ? { label: 'Ventas ya ganadas', value: i.won.toLocaleString('es-CL'), detail: `${i.open.toLocaleString('es-CL')} contactos siguen abiertos` } : undefined} />
      </motion.div>

      <section className="workspace-section">
        <WorkspaceSectionHeading title="Resultado estimado"
          description="Cambia el escenario para comparar un resultado más prudente o más optimista." />
      {gate}
      {!gate && !ready && (
        <Card className="p-5 text-sm text-zinc-600 flex items-center justify-between gap-4" role="alert">
          <span>El servidor respondió sin la proyección. Vuelve a intentarlo en unos minutos.</span>
          <Button variant="soft" onClick={() => refetch()}>Reintentar</Button>
        </Card>
      )}
      {empty && (
        <Card className="flex items-center justify-between gap-4 max-sm:flex-col max-sm:items-start p-5 text-sm text-zinc-600">
          <span>{i.not_contacted ? `Hay ${i.not_contacted.toLocaleString('es-CL')} contactos sin escribirles. Contacta a los primeros y vuelve aquí.`
            : 'No hay contactos abiertos, así que no hay nada que proyectar.'}</span>
          <Button asChild variant="soft"><Link to="/pipeline">Ir a Pipeline</Link></Button>
        </Card>
      )}
      {ready && !empty && <>
      <motion.div className="flex items-center justify-between gap-3 flex-wrap" variants={fade}>
        <Segmented options={SCENARIOS} value={scen} onChange={setScen} />
        <div className="flex items-center gap-2 flex-wrap">
          {data?.mode && (
            <Badge color={data.mode === 'live' ? '#16a34a' : '#64748b'}>
              {data.mode === 'live' ? 'Estimado con IA' : 'Tasas de referencia, sin IA'}
            </Badge>
          )}
          <span className="text-xs text-zinc-600">
            {scen === 'base'
              ? 'Resultado sin ajustes'
              : `Resultado base multiplicado por ${k.toLocaleString('es-CL')}`}
          </span>
        </div>
      </motion.div>
      <motion.div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-4 gap-4" variants={stagger()} initial="hidden" animate="show">
        {stats.map((s) => (
          <motion.div key={s.l} variants={surface}>
            <Card interactive className="p-5">
              <Eyebrow>{s.l}</Eyebrow>
              <div className="text-[28px] leading-none font-display font-extrabold tracking-tight text-brand mt-2.5 tabular-nums">{s.prefix}<CountUp value={s.v} /></div>
            </Card>
          </motion.div>
        ))}
      </motion.div>
      </>}
      </section>
      {ready && !empty && <section className="workspace-section">
        <WorkspaceSectionHeading title="Cómo se calculó"
          description="Los datos y porcentajes detrás de la proyección." />
      <motion.div variants={surface}>
        <Card className="p-5 text-sm text-zinc-600">
        <p>Hoy hay {n(i.waiting)} contactos por responder, {n(i.replied)} que ya respondieron y {n(i.meeting)} en reunión. A cada uno se le aplican solo los pasos que le faltan.</p>
        <p className="mt-2">De los que faltan por responder contesta el {pct(a.reply_rate)}; de quienes responden, el {pct(a.meeting_rate)} llega a reunión, y el {pct(a.win_rate)} de esas reuniones termina en venta.</p>
        <p className="mt-2">Estos porcentajes y la venta promedio de ${n(a.avg_deal_value_clp || 0)} son supuestos generales, no el historial de este negocio. Las {n(i.won)} ventas ganadas y los {n(i.lost)} contactos perdidos o descartados no entran en la proyección.</p>
        </Card>
      </motion.div>
      </section>}
    </motion.div>
  )
}
