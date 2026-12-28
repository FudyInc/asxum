import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Button, Card, SectionTitle } from './ui'

const fecha = valor => new Date(valor).toLocaleString('es-CL', { dateStyle: 'long', timeStyle: 'short' })

export function usePrivacidad(client, enabled = true) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['privacidad', client], queryFn: () => api.privacidad(client),
    enabled: !!client && enabled, retry: false, staleTime: 5000, refetchInterval: 30000,
  })
  const visible = q.isSuccess && q.data.visible
  const anterior = useRef(null)
  useEffect(() => {
    if (visible) anterior.current = client
    if (!client || !enabled || q.isLoading || visible) return
    qc.removeQueries({ predicate: ({ queryKey: [tipo, negocio] }) =>
      negocio === client && /^(whatsapp-(attention|web-(chats|messages|media))|conversation)$/.test(tipo) })
    if (anterior.current === client) {
      qc.resetQueries({ predicate: ({ queryKey: [tipo, negocio] }) =>
        negocio === client && /^(leads?|board|pending-outreach|knowledge|knowledge-versions)$/.test(tipo) })
      anterior.current = null
    }
  }, [client, enabled, q.isLoading, visible, qc])
  return { ...q, visible }
}

export function AvisoPrivacidad({ consulta }) {
  const { data, isError, refetch } = consulta
  const meta = useQuery({
    queryKey: ['whatsapp-status', data?.client], queryFn: () => api.whatsappStatus(data.client),
    enabled: !!data?.client && !data.visible && data.conectado === null, staleTime: 300000, retry: false,
  })
  const conectado = data?.conectado ?? meta.data?.cloud_api_ready
  if (isError) return <Card className="p-5">No pudimos comprobar el permiso. <Button onClick={() => refetch()}>Reintentar</Button></Card>
  if (!data) return <Card className="p-5">Consultando el permiso…</Card>
  return <Card className="p-6 space-y-3">
    <SectionTitle>Las conversaciones son del negocio</SectionTitle>
    <p className="text-sm">Si necesita ayuda, el negocio puede autorizar la revisión en Conectar por {data.dias} días. El acceso es restringido y queda registrado.</p>
    <ul className="flex flex-wrap gap-4 text-sm font-medium">
      <li>WhatsApp {conectado == null ? 'sin verificar' : conectado ? 'conectado' : 'sin conexión'}</li>
      <li>Conversaciones usadas · {data.usadas}</li>
      <li>Casos que esperan a una persona · {data.pendientes}</li>
    </ul>
  </Card>
}

export function PermisoConversaciones({ client }) {
  const qc = useQueryClient()
  const consulta = usePrivacidad(client)
  const { data } = consulta
  const cambio = useMutation({
    mutationFn: permitir => api.permisoConversaciones(client, permitir),
    onSuccess: res => qc.setQueryData(['privacidad', client], res),
  })
  if (consulta.isError || !data) return <AvisoPrivacidad consulta={consulta} />
  if (data.propio) return null
  return <Card className="p-6 space-y-3 text-sm">
    <SectionTitle>Privacidad de tus conversaciones</SectionTitle>
    <p>Para ayudarte a revisar cómo responde tu agente, el equipo de ASXUM puede leer los mensajes y archivos de tus clientes y responder desde el panel. Acceso restringido y registrado.</p>
    <p>{data.activo ? 'El permiso vence' : 'Si das permiso ahora, vence'} el {fecha(data.vence || data.hasta)}. Puedes retirarlo cuando quieras.</p>
    {data.inicial && !data.activo && <p>Cambia tu contraseña inicial para poder dar permiso.</p>}
    <Button className="max-w-full whitespace-normal h-auto" variant="soft"
      disabled={cambio.isPending || (data.inicial && !data.activo)} onClick={() => cambio.mutate(!data.activo)}>
      {data.activo ? 'Retirar permiso ahora' : `Permitir que ASXUM revise mis conversaciones por ${data.dias} días`}
    </Button>
    {cambio.isError && <p role="alert">{cambio.error.message}</p>}
    <details>
      <summary className="cursor-pointer font-medium">Registro de accesos y permisos</summary>
      <p className="my-2 text-zinc-500">Las revisiones seguidas de una misma persona se agrupan. Se muestran los movimientos más recientes.</p>
      <ul className="max-h-64 overflow-auto divide-y">{data.registro?.map((r, i) =>
        <li key={i} className="py-2 break-words">{fecha(r.fecha)} · {r.quien} · {r.accion} {r.cuenta}</li>)}</ul>
      {!data.registro?.length && <p>Todavía no hay movimientos.</p>}
    </details>
  </Card>
}
