import { useId, useLayoutEffect, useRef, useState } from 'react'
import { TriangleAlert } from 'lucide-react'
import { useI18n } from './i18n'
import './visitWarning.css'

const optOutKey = 'velvet-visit-warning-optout'
const visitKey = 'velvet-visit-warning-state'
type VisitState = 'pending' | 'dismissed'
type NavigationKind = 'navigate' | 'reload' | 'back_forward'

function optedOut() {
  try { return window.localStorage.getItem(optOutKey) === '1' } catch { return false }
}
function readVisit() {
  try { return window.sessionStorage.getItem(visitKey) } catch { return null }
}
function writeVisit(state: VisitState) {
  try { window.sessionStorage.setItem(visitKey, state) } catch { /* Still usable without storage. */ }
}
function navigationKind(): NavigationKind | undefined {
  try {
    const entry = window.performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined
    if (entry?.type === 'navigate' || entry?.type === 'reload' || entry?.type === 'back_forward') return entry.type
  } catch { /* Older browsers may only expose the legacy timing API. */ }
  try {
    const type = window.performance.navigation?.type
    return type === 0 ? 'navigate' : type === 1 ? 'reload' : type === 2 ? 'back_forward' : undefined
  } catch { return undefined }
}
function firstVisit() {
  if (optedOut()) return 0
  const kind = navigationKind()
  // An unacknowledged warning remains pending on reload. Once accepted,
  // refreshing the same document entry must not show it again.
  if (kind === 'reload') return readVisit() === 'pending' ? 1 : 0
  if (kind === 'navigate' || kind === 'back_forward') return 1
  // Best effort only when neither browser navigation timing API is available.
  return readVisit() === 'dismissed' ? 0 : 1
}

export function VisitWarning({ localeReady }: { localeReady: boolean }) {
  // Mounted once under the app shell, outside all edition/route/account keys.
  // A generation key resets the unchecked box on genuine cached-page reentry.
  const [visit, setVisit] = useState(firstVisit)
  const memoryOptOut = useRef(false)
  const [ready, setReady] = useState(localeReady)
  useLayoutEffect(() => {
    if (ready) return
    if (localeReady) { setReady(true); return }
    // Let the first account reconciliation choose the interface language
    // before showing the notice. A stalled request must not suppress it.
    const timeout = window.setTimeout(() => setReady(true), 3000)
    return () => window.clearTimeout(timeout)
  }, [ready, localeReady])
  useLayoutEffect(() => {
    const dismiss = () => { writeVisit('dismissed'); setVisit(0) }
    function pageShown(event: PageTransitionEvent) {
      if (!event.persisted) return
      // A back/forward cache return restores this document without remounting.
      // Same-document hash/SPA transitions never dispatch this persisted event.
      if (memoryOptOut.current || optedOut()) return dismiss()
      writeVisit('pending')
      setVisit(current => current + 1)
    }
    function storageChanged(event: StorageEvent) {
      if (event.key === optOutKey && event.newValue === '1' && optedOut()) dismiss()
    }
    window.addEventListener('pageshow', pageShown)
    window.addEventListener('storage', storageChanged)
    // Cover a concurrent tab's committed opt-out during initial mounting too.
    if (optedOut()) dismiss()
    return () => {
      window.removeEventListener('pageshow', pageShown)
      window.removeEventListener('storage', storageChanged)
    }
  }, [])
  useLayoutEffect(() => { writeVisit(visit ? 'pending' : 'dismissed') }, [visit])

  function acknowledge(neverAgain: boolean) {
    // Only the explicit OK action can persist the opt-out. Merely checking the
    // box, changing route or leaving the document does not save it.
    if (neverAgain) {
      try { window.localStorage.setItem(optOutKey, '1') } catch { memoryOptOut.current = true }
    }
    writeVisit('dismissed')
    setVisit(0)
  }
  return visit && ready ? <WarningDialog key={visit} onAcknowledge={acknowledge} /> : null
}

function WarningDialog({ onAcknowledge }: { onAcknowledge: (neverAgain: boolean) => void }) {
  const { t } = useI18n()
  const titleId = useId(), descriptionId = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const checkbox = useRef<HTMLInputElement>(null), okay = useRef<HTMLButtonElement>(null)
  useLayoutEffect(() => {
    const node = dialog.current!
    node.showModal()
    okay.current?.focus()
    return () => { if (node.open) node.close() }
  }, [])
  return <dialog ref={dialog} className="visit-warning" aria-modal="true" aria-labelledby={titleId}
    aria-describedby={descriptionId} onCancel={event => event.preventDefault()}
    onKeyDown={event => {
      if (event.key !== 'Tab') return
      // Native modal makes the rest of the document inert; explicitly loop
      // these two controls so keyboard focus doesn't drift outside the notice.
      event.preventDefault()
      if (document.activeElement === checkbox.current) okay.current?.focus()
      else checkbox.current?.focus()
    }}>
    <section className="dialog-content">
      <header className="visit-warning-heading">
        <TriangleAlert size={27} aria-hidden="true" />
        <h2 id={titleId} className="display">{t('visitWarning.title')}</h2>
      </header>
      <p id={descriptionId}>{t('visitWarning.body')}</p>
      <footer className="visit-warning-actions">
        <label><input ref={checkbox} type="checkbox" defaultChecked={false} />{t('visitWarning.optOut')}</label>
        <button ref={okay} type="button" className="button primary" onClick={() => onAcknowledge(checkbox.current?.checked === true)}>{t('visitWarning.ok')}</button>
      </footer>
    </section>
  </dialog>
}
