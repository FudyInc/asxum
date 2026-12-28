import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'

// El evento puede llegar antes de que se complete el inicio de sesión.
let invitation
window.addEventListener('beforeinstallprompt', event => {
  if (!window.matchMedia('(width < 48rem)').matches) return
  event.preventDefault()
  invitation = event
})

export default function InstallApp() {
  const [installed, setInstalled] = useState(() =>
    window.navigator.standalone || window.matchMedia('(display-mode: standalone)').matches)
  const [guide, setGuide] = useState(false)
  useEffect(() => {
    const done = () => { invitation = null; setInstalled(true) }
    window.addEventListener('appinstalled', done)
    return () => window.removeEventListener('appinstalled', done)
  }, [])
  if (installed) return null

  async function install() {
    if (!invitation) return setGuide(!guide)
    const prompt = invitation
    invitation = null
    try { await prompt.prompt() } catch { setGuide(true) }
  }
  return (
    <div className="md:hidden">
      <button type="button" className="focus-ring flex w-full items-center gap-3 px-3 text-sm"
        aria-expanded={guide} onClick={install}>
        <Download size={18} />Instalar ASXUM
      </button>
      {guide && <div className="space-y-2 px-3 pb-3 text-sm text-zinc-600">
        <p><strong>iPhone</strong> · En Safari, toca Compartir y elige Agregar a inicio.</p>
        <p><strong>Android</strong> · En Chrome, abre el menú y busca Instalar aplicación o Agregar a la pantalla principal.</p>
        <p>El panel requiere internet.</p>
      </div>}
    </div>
  )
}
