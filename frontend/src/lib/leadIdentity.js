const text = (value) => typeof value === 'string' ? value.replace(/\s+/g, ' ').trim() : ''
const named = (value) => /\p{L}/u.test(value) ? value : ''

/* Solo reordena un celular chileno completo; cualquier otro número se muestra tal cual. */
export function formatPhone(value) {
  const raw = text(value)
  const m = /^56(9)(\d{4})(\d{4})$/.exec(raw.replace(/[\s()+-]/g, ''))
  return m ? `+56 ${m[1]} ${m[2]} ${m[3]}` : raw
}

export function leadIdentity(lead = {}) {
  const name = named(text(lead.name))
  const company = named(text(lead.company))
  const phone = formatPhone(lead.phone)
  return {
    // Sin nombre ni empresa, lo que distingue a un contacto de otro es cómo ubicarlo.
    title: name || company || phone || text(lead.email) || 'Sin nombre registrado',
    unnamed: !name && !company,
    company: name && company && name.toLocaleLowerCase() !== company.toLocaleLowerCase() ? company : '',
    phone,
    email: text(lead.email),
  }
}
