import { useLayoutEffect, useState } from 'react'
import { Dialog } from 'radix-ui'
import { ArrowLeft } from 'lucide-react'

// El teclado de iOS desplaza y reduce el área visible sin cambiar 100dvh.
// El portal evita que los transforms de la página limiten la pantalla del chat.
export default function MobileChat({ profile, back, customer, children }) {
  const [panel, setPanel] = useState(null)
  useLayoutEffect(() => {
    const viewport = window.visualViewport
    if (!viewport || !panel) return
    const adjust = () => {
      panel.style.top = viewport.offsetTop + 'px'
      panel.style.height = viewport.height + 'px'
    }
    adjust()
    viewport.addEventListener('resize', adjust)
    viewport.addEventListener('scroll', adjust)
    return () => {
      viewport.removeEventListener('resize', adjust)
      viewport.removeEventListener('scroll', adjust)
    }
  }, [panel])

  return (
    <Dialog.Root open onOpenChange={open => { if (!open) back() }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 md:z-50 bg-black/30" />
        <Dialog.Content data-whatsapp ref={setPanel} aria-describedby={undefined}
          onInteractOutside={event => event.preventDefault()}
          className="wa-mobile-chat fixed inset-x-0 top-0 z-40 md:z-50 h-dvh overflow-hidden bg-(--wa-panel) text-(--text)">
          <Dialog.Title className="sr-only">{profile ? 'Ficha del cliente' : 'Conversación'}</Dialog.Title>
          <div hidden={profile} className="h-full">{children}</div>
          {profile && <div className="flex h-full flex-col">
            <header className="flex shrink-0 items-center gap-2 bg-(--wa-bar) p-2">
              <button type="button" autoFocus className="focus-ring grid size-11 place-items-center" onClick={back} aria-label="Volver al chat"><ArrowLeft /></button>
              <h2 className="font-semibold">Ficha del cliente</h2>
            </header>
            <div className="min-h-0 flex-1 overflow-auto overscroll-contain">{customer}</div>
          </div>}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
