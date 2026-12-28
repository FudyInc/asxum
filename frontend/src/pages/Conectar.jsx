import { useEffect, useRef, useState } from 'react'
import AvisoDatos from '../components/AvisoDatos'
import { Reportes } from '../components/Reportes'
import { useNavigate, useLocation } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { Plug, Power } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '../lib/api'
import { CLAVE_META, conversaciones, retornoMeta } from '../lib/conectar'
import { useClientLabel } from '../lib/clientLabels'
import { rise, surface } from '../lib/motion'
import { useApp } from '../App'
import AgentTester from '../components/AgentTester'
import CuestionarioAgente from '../components/onboarding/CuestionarioAgente'
import EntradaUnica from '../components/onboarding/EntradaUnica'
import Aprendiz from '../components/conectar/Aprendiz'
import { AvisoPrivacidad, PermisoConversaciones, usePrivacidad } from '../components/Privacidad'
import CambiarContrasena from '../components/conectar/CambiarContrasena'
import { CanalCorreo, CanalesMeta, CanalWhatsapp } from '../components/conectar/Canales'
import { Button, Card, pageState, SectionTitle, Skeleton } from '../components/ui'
import { WorkspaceHero, WorkspaceSectionHeading } from '../components/WorkspaceHero'

/* «Conecta tu agente»: lo que un negocio hace solo para quedar atendiendo. Es la portada del
   rol cliente; un administrador la abre para el negocio que tenga elegido. */

export default function Conectar() {
  const { client, setClient, role } = useApp()
  const clientLabel = useClientLabel()
  const qc = useQueryClient()
  useRetornoMeta(setClient, qc)
  const privacidad = usePrivacidad(client, role !== 'cliente')   // las propuestas llevan mensajes de clientes
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['conectar', client], queryFn: () => api.conectar(client), enabled: !!client,
  })
  const refrescar = () => qc.invalidateQueries({ queryKey: ['conectar', client] })
  if (!client) return <Card className="p-8 text-center text-sm text-zinc-500">Elige un negocio en el encabezado.</Card>
  const gate = pageState({ isLoading, error, onRetry: refetch, skeleton: <Skeleton className="h-64 w-full" /> })
  if (gate) return gate
  const { saldo, administrado } = data

  return (
    <motion.div className="workspace-page" initial="hidden" animate="show" variants={rise}>
      <motion.div variants={surface}>
        <WorkspaceHero eyebrow={clientLabel(client)} title="Conecta tu agente" icon={Plug}
          description="Vincula tus canales, cuéntale de tu negocio y enciéndelo cuando estés conforme con sus respuestas."
          aside={saldo.prepago ? {
            label: 'Conversaciones disponibles', value: saldo.disponibles,
            detail: `Una conversación es un contacto durante 24 horas, con hasta ${saldo.respuestas_por_conversacion} respuestas.`,
          } : undefined} />
      </motion.div>

      {client !== 'losetaschile' && (role === 'cliente' || privacidad.visible
        ? <Aprendiz key={client} client={client} activo={data.response_mode === 'aprendiz'} />
        : data.response_mode === 'aprendiz' && <AvisoPrivacidad consulta={privacidad} />)}
      {administrado && <Card className="p-5 text-sm text-zinc-600">Este negocio lo administra el equipo de ASXUM: aquí solo se ve su estado.</Card>}

      <section className="workspace-section">
        <WorkspaceSectionHeading eyebrow="Paso 1" title="Conecta tus canales" description="WhatsApp es el único necesario. Los demás los puedes sumar después." />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
          {administrado ? <CanalWhatsapp client={client} bloqueado onCambio={refrescar} /> : (
            <AvisoDatos key={client} client={client}>
              <CanalWhatsapp client={client} onCambio={refrescar} />
            </AvisoDatos>
          )}
          <CanalCorreo key={`correo-${client}`} client={client} correo={data.correo} bloqueado={administrado} onCambio={refrescar} />
          <CanalesMeta key={`meta-${client}`} client={client} meta={data.meta} instagram={data.instagram} bloqueado={administrado} onCambio={refrescar} />
        </div>
      </section>

      {!administrado && (
        <>
          <section className="workspace-section">
            <WorkspaceSectionHeading eyebrow="Paso 2" title="Cuéntale de tu negocio"
              description={data.negocio.listo ? 'Tu agente ya tiene información. Puedes sumar o corregir cuando quieras.' : 'Sin esto, tu agente no sabe qué vendes ni cuánto cuesta.'} />
            <EntradaUnica key={client} client={client} onApplied={refrescar} />
          </section>
          <section className="workspace-section">
            <WorkspaceSectionHeading eyebrow="Paso 3" title="Dale su personalidad" description="Unas pocas preguntas para que atienda como lo harías tú." />
            <CuestionarioAgente client={client} onGuardado={refrescar} />
          </section>
          <section className="workspace-section">
            <WorkspaceSectionHeading eyebrow="Paso 4" title="Pruébalo y enciéndelo" description="Escríbele como si fueras un cliente antes de dejarlo atender." />
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
              {saldo.prepago && saldo.disponibles === 0
                ? <Card className="p-6"><SectionTitle>Probar tu agente</SectionTitle><p className="mt-1 text-sm text-zinc-500">Se activa cuando tengas conversaciones disponibles. Pídelas a ASXUM.</p></Card>
                : <AgentTester key={client} fixedClient={client} title="Probar tu agente"
                    hint={saldo.prepago ? 'Nada de esto le llega a un cliente. Las pruebas usan tus conversaciones, como un contacto más.' : undefined} />}
              <Encendido key={client + data.response_mode} client={client} data={data} onCambio={refrescar} />
            </div>
          </section>
        </>
      )}
      {role === 'admin' && !administrado && <Reportes key={client} client={client} />}
      {role === 'cliente' && <>
        <CambiarContrasena />
        <PermisoConversaciones key={client} client={client} />
      </>}
    </motion.div>
  )
}

function Encendido({ client, data, onCambio }) {
  const qc = useQueryClient()
  const [modo, setModo] = useState(data.encendido ? data.response_mode : 'aprendiz')
  const cambiar = useMutation({
    mutationFn: (activo) => api.conectarEncender(client, activo, modo),
    onSuccess: (d) => {
      onCambio()
      qc.invalidateQueries({ queryKey: ['whatsapp-readiness', client] })
      toast.success(d.response_mode === 'aprendiz' ? 'Aprendiz activado' : d.encendido ? 'Tu agente ya está atendiendo' : 'Agente apagado. Ahora respondes tú.')
    },
    onError: (e) => toast.error(e.message),
  })
  const { encendido, faltan } = data
  return (
    <Card className="p-6 flex flex-col gap-4">
      <SectionTitle>{data.response_mode === 'aprendiz' ? 'Aprendiz está activo' : encendido ? 'Tu agente está atendiendo' : 'Tu agente está apagado'}</SectionTitle>
      {encendido ? (
        <p className="text-sm text-zinc-600">
          {data.response_mode === 'aprendiz' ? 'Prepara respuestas para que las apruebes.' : 'Responde los mensajes nuevos.'} {data.saldo.prepago && (data.saldo.disponibles > 0
            ? `Te quedan ${conversaciones(data.saldo.disponibles)}. Al llegar a cero deja de responder y contestas tú.`
            : 'Ya no te quedan conversaciones. Los mensajes nuevos esperan tu respuesta.')}
        </p>
      ) : faltan.length ? (
        <div className="text-sm text-zinc-600">
          <p>Para encenderlo falta:</p>
          <ul className="mt-2 list-disc space-y-1 pl-5">{faltan.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      ) : <p className="text-sm text-zinc-600">Todo listo. Los chats con movimiento reciente quedan en pausa para que no se meta en una conversación que ya llevas tú.</p>}
      <fieldset className="space-y-2 text-sm" disabled={cambiar.isPending}>
        <legend className="font-medium">Cómo responde el agente</legend>
        <label className="flex gap-2 py-2"><input type="radio" name="modo" checked={modo === 'aprendiz'} onChange={() => setModo('aprendiz')} />
          Aprendiz (recomendado). Tú apruebas cada respuesta.</label>
        <label className="flex gap-2 py-2"><input type="radio" name="modo" checked={modo === 'automatic'} onChange={() => setModo('automatic')} />
          Automático. El agente responde por su cuenta.</label>
      </fieldset>
      {data.response_mode === 'aprendiz' && <p className="text-sm text-zinc-600">Al apagar el agente o cambiar de modo, las propuestas pendientes se descartan.</p>}
      {(!encendido || modo !== data.response_mode) && (
        <Button variant="accent" disabled={cambiar.isPending || faltan.length > 0} onClick={() => cambiar.mutate(true)}>
          {modo === 'aprendiz' ? 'Activar Aprendiz' : 'Activar automático'}
        </Button>
      )}
      {encendido && <Button variant="soft" disabled={cambiar.isPending} onClick={() => cambiar.mutate(false)}>
        <Power size={15} /> Apagar agente
      </Button>}
    </Card>
  )
}

/* Vuelta desde Facebook: el código sirve una vez, así que se saca de la dirección antes de usarlo. */
function useRetornoMeta(setClient, qc) {
  const { search } = useLocation()
  const nav = useNavigate()
  const usado = useRef(false)
  useEffect(() => {
    const vuelta = retornoMeta(search)
    if (!vuelta || usado.current) return
    usado.current = true
    const negocio = sessionStorage.getItem(CLAVE_META)
    sessionStorage.removeItem(CLAVE_META)
    nav('/conectar', { replace: true })
    if (vuelta.cancelado) { toast('No se conectó Facebook: cancelaste el permiso.'); return }
    if (!negocio) { toast.error('La conexión venció. Presiona «Conectar con Facebook» otra vez.'); return }
    setClient(negocio)
    api.conectarMetaTerminar(negocio, vuelta)
      .then(() => { toast.success('Facebook conectado. Elige tu cuenta y tus formularios.'); qc.invalidateQueries({ queryKey: ['conectar', negocio] }); qc.invalidateQueries({ queryKey: ['conectar-meta', negocio] }) })
      .catch((e) => toast.error(e.message))
  }, [search]) // eslint-disable-line react-hooks/exhaustive-deps
}
