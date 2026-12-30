import { useState } from 'react'
import { useQuery, useQueries } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Plus, Rocket, CheckCircle2, ChevronDown } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, Cell, LabelList } from 'recharts'
import { api } from '../lib/api'
import { STAGES, repliedRecently } from '../lib/util'
import { Card, CountUp, Skeleton, Button, pageState, Eyebrow, SectionTitle } from '../components/ui'
import { Progress } from '../components/ui/neu/progress'
import DashboardToday from '../components/DashboardToday'
import { Segmented } from '../components/Segmented'
import { WorkspaceSectionHeading } from '../components/WorkspaceHero'
import { useApp } from '../App'
import { rise, fade, surface, stagger } from '../lib/motion'
import { useClientLabel } from '../lib/clientLabels'
import ClientLogo from '../components/ClientLogo'

const OPEN = ['new', 'qualified', 'contacted', 'nurturing', 'replied', 'meeting']
const CLOSED = ['won', 'lost', 'disqualified']
const CHART_GROUPS = [
  { value: 'todas', label: 'Todas' },
  { value: 'activas', label: 'Activas' },
  { value: 'cerradas', label: 'Cerradas' },
]

export default function Dashboard() {
  const { client, clients, setClient, role } = useApp()
  const [salesOpen, setSalesOpen] = useState(false)
  if (!client) return <NoClient />

  return (
    <motion.div className="workspace-page" initial="hidden" animate="show" variants={rise}>
      <section className="workspace-section">
        <DashboardToday client={client} role={role} />
      </section>
      <section>
        <Card className="p-2">
          <h2>
            <Button variant="ghost" shape="control" type="button" className="w-full justify-between whitespace-normal px-4 text-left font-display text-lg font-bold text-brand hover:text-brand"
              aria-expanded={salesOpen} aria-controls="ventas-y-leads" onClick={() => setSalesOpen(!salesOpen)}>
              Ventas y leads
              <ChevronDown aria-hidden="true" size={18} className={salesOpen ? 'rotate-180' : ''} />
            </Button>
          </h2>
        </Card>
        <div id="ventas-y-leads" hidden={!salesOpen}>
          {salesOpen && <div className="workspace-page mt-6">
            <NeedsAttention clients={clients} setClient={setClient} />
            <SalesMetrics client={client} />
          </div>}
        </div>
      </section>
    </motion.div>
  )
}

function SalesMetrics({ client }) {
  const [chartG, setChartG] = useState('todas')
  const kpisQ = useQuery({ queryKey: ['kpis', client], queryFn: () => api.kpis(client), enabled: !!client })
  const boardQ = useQuery({ queryKey: ['board', client], queryFn: () => api.board(client), enabled: !!client })
  const kpis = kpisQ.data, board = boardQ.data

  const gate = pageState({
    isLoading: kpisQ.isLoading || boardQ.isLoading,
    skeleton: <Skeleton className="h-36 w-full" />,
    error: kpisQ.error || boardQ.error,
    onRetry: () => { kpisQ.refetch(); boardQ.refetch() },
  })
  if (gate) return gate

  const cards = [
    { label: 'Leads totales', value: kpis?.total },
    { label: 'En pipeline', value: kpis?.in_pipeline },
    { label: 'Ganados', value: kpis?.won },
  ]

  const inChart = (st) => chartG === 'todas' ? true : chartG === 'cerradas' ? CLOSED.includes(st) : OPEN.includes(st)
  const used = (board?.stages || []).filter((s) => s.leads.length && inChart(s.stage))
  const chartData = used.map((s) => ({ name: STAGES[s.stage]?.l || s.stage, value: s.leads.length, c: STAGES[s.stage]?.c || '#94a3b8' }))
  const counts = Object.fromEntries((board?.stages || []).map((s) => [s.stage, s.leads.length]))
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  const disq = counts.disqualified || 0, won = counts.won || 0
  const openN = OPEN.reduce((a, s) => a + (counts[s] || 0), 0)
  const pct = total ? Math.round((100 * (total - disq)) / total) : 0

  return (
    <>
      <section className="workspace-section">
        <WorkspaceSectionHeading title="Rendimiento comercial" />
      <motion.div className="grid grid-cols-1 sm:grid-cols-3 gap-5" variants={stagger()} initial="hidden" animate="show">
        {cards.map((c) => (
          <motion.div key={c.label} variants={surface}>
            <Card className="p-5">
              <Eyebrow>{c.label}</Eyebrow>
              <div className="mt-2 font-display text-[32px] font-bold leading-none tracking-tight text-brand tabular-nums">
                {Number.isFinite(c.value) ? <CountUp value={c.value} /> : '—'}
              </div>
            </Card>
          </motion.div>
        ))}
      </motion.div>
      </section>

      <section className="workspace-section">
        <WorkspaceSectionHeading title="Distribución y salud" />
      <motion.div className="grid grid-cols-1 lg:grid-cols-3 gap-5" variants={stagger()} initial="hidden" animate="show">
        <motion.div className="lg:col-span-2" variants={surface}>
          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <SectionTitle>Leads por etapa</SectionTitle>
              <Segmented options={CHART_GROUPS} value={chartG} onChange={setChartG} />
            </div>
            {/* Horizontal: con barras verticales, en el teléfono se perdían nombres de etapas. */}
            {chartData.length === 0 ? <p className="text-sm text-zinc-500">Sin leads en estas etapas</p> : <div style={{ height: chartData.length * 36 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart layout="vertical" data={chartData} margin={{ top: 0, right: 40, left: 0, bottom: 0 }}>
                  <XAxis type="number" hide />
                  <YAxis type="category" dataKey="name" width={104} interval={0} tick={{ fontSize: 12, fill: 'var(--color-zinc-500)' }} axisLine={false} tickLine={false} />
                  <Bar dataKey="value" radius={4} barSize={16} isAnimationActive={false}>
                    {chartData.map((d) => <Cell key={d.name} fill={d.c} />)}
                    <LabelList dataKey="value" position="right" style={{ fontSize: 12, fontWeight: 600, fill: 'var(--color-zinc-700)' }} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>}
          </Card>
        </motion.div>

        <motion.div variants={surface}>
          <Card className="p-5 h-full">
            <SectionTitle>Salud del embudo</SectionTitle>
            <div className="mt-1 text-xs text-zinc-500">Leads que pasaron el filtro</div>
            <div className="mt-5 font-display text-[44px] font-bold leading-none tracking-tight text-gold-deep tabular-nums">
              <CountUp value={pct} />%
            </div>
            <Progress value={pct} aria-label="Salud del embudo" aria-valuenow={pct} className="mt-3 h-2.5" />
            <div className="mt-5 space-y-3 text-sm">
              <Row c="#64748b" l="En proceso" v={openN} />
              <Row c="#16a34a" l="Ganados" v={won} />
              <Row c="#e11d48" l="Descartados" v={disq} />
            </div>
          </Card>
        </motion.div>
      </motion.div>
      </section>
    </>
  )
}

function Row({ c, l, v }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-2.5 h-2.5 rounded-full" style={{ background: c }} />
      <span className="text-zinc-600">{l}</span>
      <span className="ml-auto font-semibold tabular-nums">{v}</span>
    </div>
  )
}

/* Feed cross-cliente: quién respondió en 24h y sigue sin acción humana. Útil
   para un equipo — no hay que ir cliente por cliente para saber qué está
   pendiente. Sin backend nuevo: reusa /api/leads por cliente (ya existente) y
   el mismo cálculo que ya usaba Agentes.jsx (ahora compartido en lib/util). */
function NeedsAttention({ clients, setClient }) {
  const clientLabel = useClientLabel()
  const nav = useNavigate()
  const list = clients || []
  const results = useQueries({
    queries: list.map((c) => ({
      queryKey: ['leads', c, 'needs-attention'],
      queryFn: () => api.leads(c, { group: 'todos', limit: 50 }),
      staleTime: 60_000,
    })),
  })

  const failed = results.filter((r) => r.isError)
  const gate = pageState({
    isLoading: results.some((r) => r.isLoading),
    error: failed[0]?.error,
    onRetry: () => failed.forEach((r) => r.refetch()),
    skeleton: <Skeleton className="h-14 w-full" />,
  })
  const rows = list
    .map((c, i) => ({ client: c, n: repliedRecently(results[i]?.data?.leads, undefined) }))
    .filter((r) => r.n)
    .sort((a, b) => b.n - a.n)

  const jump = (c) => { setClient(c); nav('/leads') }

  if (gate) return gate

  return (
    <Card className="p-5">
      <SectionTitle className="mb-3">Respuestas recientes de leads</SectionTitle>
      {rows.length === 0 ? (
        <div className="text-sm text-zinc-400 flex items-center gap-2">
          <CheckCircle2 size={15} className="text-gold-deep" /> Sin respuestas pendientes de las últimas 24 horas.
        </div>
      ) : (
        <div className="space-y-1.5">
          {rows.map((r) => (
            <button key={r.client} onClick={() => jump(r.client)}
              className="focus-ring neu neu-tile neu-active-sink w-full flex items-center justify-between gap-3 px-3 py-2 text-sm text-left">
              <span className="flex min-w-0 items-center gap-2.5"><ClientLogo id={r.client} /><span className="font-medium capitalize truncate">{clientLabel(r.client)}</span></span>
              <span className="text-xs text-gold-deep font-semibold shrink-0">
                {r.n} {r.n === 1 ? 'lead respondió' : 'leads respondieron'} en 24h
              </span>
            </button>
          ))}
        </div>
      )}
    </Card>
  )
}

export function NoClient() {
  const { openRun } = useApp()
  const steps = [
    ['Define tu cliente', 'Dile a ASXUM qué vende y a quién (su ICP).'],
    ['Busca leads', 'Descubre, califica y deja listos para contactar.'],
    ['Contacta y sigue', 'Primer mensaje + follow-ups que corren solos.'],
  ]
  return (
    <motion.div className="max-w-lg mx-auto py-16 text-center" initial="hidden" animate="show" variants={rise}>
      <div className="w-14 h-14 rounded-2xl bg-champagne/40 text-gold-deep grid place-items-center mx-auto mb-4"><Rocket size={26} /></div>
      <h2 className="text-2xl font-display font-bold tracking-tight text-brand">Empieza con tu primer cliente</h2>
      <p className="text-zinc-500 mt-1.5 mb-6">En un clic, ASXUM descubre, califica y prepara leads B2B listos para contactar.</p>
      <motion.div className="text-left space-y-3 mb-7" variants={stagger()}>
        {steps.map(([t, d], i) => (
          <motion.div key={i} className="flex gap-3" variants={fade}>
            <span className="w-6 h-6 shrink-0 rounded-full bg-brand-surface text-white text-xs font-bold grid place-items-center">{i + 1}</span>
            <div>
              <div className="text-sm font-semibold">{t}</div>
              <div className="text-xs text-zinc-500">{d}</div>
            </div>
          </motion.div>
        ))}
      </motion.div>
      {openRun && <Button variant="accent" className="rounded-full px-6" onClick={openRun}><Plus size={16} /> Buscar leads</Button>}
    </motion.div>
  )
}
