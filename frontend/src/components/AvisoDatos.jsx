import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useApp } from '../App'
import { api } from '../lib/api'
import { Button, Card, SectionTitle } from './ui'

export default function AvisoDatos({ client, children }) {
  const qc = useQueryClient()
  const { role } = useApp()
  const [leido, marcar] = useState(null)
  const queryKey = ['aviso-datos', client]
  const { data, error, refetch } = useQuery({ queryKey, queryFn: () => api.avisoDatos(client) })
  const aceptar = useMutation({
    mutationFn: () => api.aceptarAviso(client, leido),
    onSuccess: aviso => qc.setQueryData(queryKey, aviso),
    onError: () => refetch(),
  })
  if (data?.fecha) return children || null
  if (error) return <Card className="p-5"><p role="alert">{error.message}</p><Button onClick={() => refetch()}>Reintentar</Button></Card>
  if (!data) return <p role="status">Cargando aviso de WhatsApp…</p>
  return <>
    <Card className="space-y-4 p-5 text-sm">
      <SectionTitle>Antes de vincular WhatsApp</SectionTitle>
      <p className="whitespace-pre-line leading-relaxed">{data.texto}</p>
      {role !== 'cliente' ? <p className="font-medium">Lo acepta el negocio desde su propia cuenta. Hasta entonces no se puede vincular WhatsApp.</p> : <>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={leido === data.version} onChange={e => marcar(e.target.checked ? data.version : null)} />
        Lo leí y estoy de acuerdo
      </label>
      {aceptar.isError && <p role="alert">{aceptar.error.message}</p>}
      <Button variant="accent" disabled={leido !== data.version || aceptar.isPending} onClick={() => aceptar.mutate()}>
        Guardar aceptación
      </Button>
      </>}
    </Card>
    {role !== 'cliente' && children}
  </>
}
