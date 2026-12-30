import { useState, type FormEvent } from 'react'
import { Check, LogOut, Pin, PinOff, Trash2, UserRound } from 'lucide-react'
import { api, message, type Entry, type Game, type Preferences, type User } from './api'
import { Dialog, Issue } from './ui'
import { openRecord } from './navigation'
import { languageNames, locales, useI18n, type Locale, type MessageRef } from './i18n'

export function Auth({ onLogin, onClose, reason }: {
  onLogin: (user: User) => Promise<void>; onClose: () => void; reason?: string
}) {
  const { t } = useI18n()
  const [signup, setSignup] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageRef>()
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError(undefined)
    try {
      const account = await api<User>(signup ? '/auth/register' : '/auth/login', 'POST', body)
      await onLogin(account)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return <Dialog title={t(signup ? 'account.createAccount' : 'account.signIn')} onClose={onClose}>
    <p className="muted mb-4">{reason || t('account.syncPrompt')}</p>
    <form className="form" onSubmit={submit}>
      {signup && <label>{t('account.displayName')}<input name="display_name" required autoComplete="nickname" maxLength={50} /></label>}
      <label>{t('account.email')}<input name="email" type="email" required autoComplete="email" maxLength={254} /></label>
      <label>{t('account.password')}<input name="password" type="password" autoComplete={signup ? 'new-password' : 'current-password'}
        minLength={10} maxLength={128} required />
        {signup && <small>{t('account.passwordHint')}</small>}
      </label>
      <Issue>{error && t(error)}</Issue>
      <button className="button primary" disabled={busy}><UserRound size={17} />{t(busy ? 'account.wait' : signup ? 'account.createAccount' : 'account.signIn')}</button>
      <button className="text-button justify-center" type="button" disabled={busy}
        onClick={() => { setError(undefined); setSignup(!signup) }}>{t(signup ? 'account.alreadyRegistered' : 'account.createAccount')}</button>
    </form>
  </Dialog>
}

export function Profile({ user, prefs, locale, onSave, onLogout, onClose }: {
  user: User | null; prefs: Preferences; locale: Locale; onSave: (name: string, preferences: Preferences) => Promise<void>
  onLogout: () => Promise<void>; onClose: () => void
}) {
  const { t } = useI18n()
  const [settings, setSettings] = useState(prefs)
  const [localeEdited, setLocaleEdited] = useState(false)
  const [name, setName] = useState(user?.display_name || '')
  const [error, setError] = useState<MessageRef>()
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<void>) {
    setBusy(true)
    try { await action() } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  const volume = settings.volume ?? 0.5
  return <Dialog title={t(user ? 'account.profile' : 'account.preferences')} onClose={onClose}>
    <form className="form" onSubmit={event => {
      event.preventDefault()
      // This form does not edit the saved game preference. Do not send it
      // again if that edition has since become unavailable.
      // Unrelated changes must not turn a browser-inferred language into an explicit preference.
      void run(() => onSave(name, { theme: settings.theme, sound: settings.sound, volume: settings.volume, locale: localeEdited ? settings.locale : undefined }))
    }}>
      {user ? <>
        <p className="muted">{user.email}</p>
        <label>{t('account.displayName')}<input value={name} onChange={event => setName(event.target.value)} maxLength={50} required /></label>
      </> : <p className="muted">{t('account.guestPreferences')}</p>}
      <label>{t('common.language')}
        <select value={settings.locale ?? locale} onChange={event => { setLocaleEdited(true); setSettings({ ...settings, locale: event.target.value as Locale }) }}>
          {locales.map(code => <option key={code} value={code} lang={code}>{languageNames[code]}</option>)}
        </select>
      </label>
      <label className="check-label">
        <input type="checkbox" checked={settings.theme === 'velvet'}
          onChange={e => setSettings({ ...settings, theme: e.target.checked ? 'velvet' : 'game' })} />
        {t('account.velvetTheme')}
      </label>
      <label className="check-label">
        <input type="checkbox" checked={!!settings.sound} onChange={e => setSettings({ ...settings, sound: e.target.checked })} />
        {t('account.interfaceSounds')}
      </label>
      <label>{t('account.volume', { value: Math.round(volume * 100) })}
        <input type="range" min={0} max={1} step={0.05} disabled={!settings.sound} value={volume}
          onChange={e => setSettings({ ...settings, volume: Number(e.target.value) })} />
      </label>
      <Issue>{error && t(error)}</Issue>
      <button className="button primary" disabled={busy}><Check size={17} />{t(busy ? 'account.saving' : 'account.savePreferences')}</button>
      {user && <button className="text-button justify-center" type="button" disabled={busy} onClick={() => void run(onLogout)}><LogOut size={17} /> {t('account.signOut')}</button>}
    </form>
  </Dialog>
}

export function Library({ entries, games, onClose, onPin, onDelete, user, login, initialTab = 'pins' }: {
  entries: Entry[]; games: Game[]; onClose: () => void; onPin: (entry: Entry) => Promise<void>
  onDelete: (entry: Entry) => Promise<void>; user: User | null; login: () => void; initialTab?: 'pins' | 'saved'
}) {
  const { t, recordKind } = useI18n()
  const [tab, setTab] = useState<'pins' | 'saved' | 'favorites'>(initialTab)
  const [deleting, setDeleting] = useState<Entry>()
  const [error, setError] = useState<MessageRef>()
  const [busy, setBusy] = useState(false)
  const filtered = entries.filter(entry => {
    if (tab === 'pins') return entry.kind === 'pin' || entry.pinned
    if (tab === 'favorites') return entry.kind === 'favorite'
    return ['build', 'plan', 'goal'].includes(entry.kind)
  })
  async function action(run: () => Promise<void>) {
    setBusy(true)
    setError(undefined)
    try { await run(); setDeleting(undefined) } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return <Dialog panel title={t('library.title')} onClose={onClose}>
    <div className="tabs">
      {(['pins', 'saved', 'favorites'] as const).map(kind => <button key={kind} aria-pressed={kind === tab}
        onClick={() => { setDeleting(undefined); setTab(kind) }}>{t(kind === 'pins' ? 'library.pinned' : kind === 'saved' ? 'library.plansBuilds' : 'library.favorites')}</button>)}
    </div>
    {!user && <div className="empty">
      <p>{t('library.guestPrompt')}</p>
      <button className="button primary" onClick={login}>{t('account.signIn')}</button>
    </div>}
    {user && !filtered.length && <div className="empty">
      <p>{t(tab === 'pins' ? 'library.emptyPins' : tab === 'saved' ? 'library.emptySaved' : 'library.emptyFavorites')}</p>
    </div>}
    {filtered.map(entry => {
      const pinned = entry.kind === 'pin' || entry.pinned
      const title = entry.title || entry.entity
      return <div key={entry.id} className="library-item">
        <button className="entry-name" onClick={() => { openRecord(entry); onClose() }}>
          <strong>{title}</strong>
          <small>{games.find(game => game.id === entry.game)?.title ?? entry.game}
            {entry.title && ' · ' + entry.entity} · {entry.kind === 'pin' ? t('common.persona') : recordKind(entry.kind)}</small>
        </button>
        <button className="square" disabled={busy} aria-label={t(pinned ? 'common.unpin' : 'common.pin', { name: title })}
          onClick={() => void action(() => entry.kind === 'pin' ? onDelete(entry) : onPin(entry))}>
          {pinned ? <PinOff size={17} /> : <Pin size={17} />}
        </button>
        {entry.kind !== 'pin' && <button className="square" disabled={busy} aria-label={t('common.delete', { name: title })}
          onClick={() => setDeleting(entry)}><Trash2 size={17} /></button>}
        {deleting?.id === entry.id && <div className="confirmation">
          <span>{t('library.deleteConfirm', { kind: recordKind(entry.kind) })}</span>
          <button disabled={busy} onClick={() => void action(() => onDelete(entry))}>{t('library.delete')}</button>
          <button onClick={() => setDeleting(undefined)}>{t('common.cancel')}</button>
        </div>}
      </div>
    })}
    <Issue>{error && t(error)}</Issue>
  </Dialog>
}
