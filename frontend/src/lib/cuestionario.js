// Lógica del cuestionario del agente, aparte de la pantalla para poder probarla.

export const alternarOpcion = (lista, valor) => (lista.includes(valor) ? lista.filter((x) => x !== valor) : [...lista, valor])

/* El orden en que se marcaron las opciones no es un cambio. */
export function mismasRespuestas(a, b) {
  const plano = (r) => JSON.stringify(Object.keys(r).sort().map((k) => [k, Array.isArray(r[k]) ? [...r[k]].sort() : r[k].trim()]))
  return plano(a) === plano(b)
}
