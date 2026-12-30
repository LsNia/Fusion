import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { BookOpen, Check, ChevronDown, ChevronRight, GitFork, Globe, Layers, LibraryBig, Pin, Settings, Sparkles, Swords, UserRound, X } from 'lucide-react'
import { api, ApiError, isSpellCardEdition, isStrikersEdition, isTarotEdition, isSmt4Edition, isSmt5Edition, message, resolveEditionMetadata, type Catalog, type EditionMetadata, type Entry, type Game, type Mark, type PlanMode, type Preferences, type Save, type User } from './api'
import { Auth, Library, Profile } from './Account'
import { Compendium } from './Compendium'
import { DataSources, SourceDisclosure } from './Provenance'
import { Dialog, EditionArt, Issue, Marks, PersonaChoice } from './ui'
import { isCurrentRoute, navigate, openRecord, pagesForEdition, useRoute } from './navigation'
import { tap } from './sound'
import { BuildPlanner, Calculator } from './Tools'
import { SummoningPlanner } from './Summoning'
import { SpellCardFusion } from './SpellCardFusion'
import { StrikersFusion } from './StrikersFusion'
import { Smt3Build, Smt3Fusion, Smt3TreeSwitch } from './Smt3Advanced'
import { Smt4FusionView, Smt4TreeView, Smt4BuildView } from './Smt4Workbench'
import { Smt5FusionView, Smt5TreeView, Smt5BuildView } from './Smt5Workbench'
import { VisitWarning } from './VisitWarning'
import { NoDataDemo } from './NoDataDemo'
import { LocaleProvider, guestLocaleKey, isLocale, languageNames, localeTools, locales, msg, persistGuestLocale, readGuestLocale, type Locale, type MessageRef } from './i18n'

const Tree = lazy(() => import('./Tree'))
const navigation = {
  compendium: { label: 'nav.compendium', Icon: BookOpen },
  fusion: { label: 'nav.fusion', Icon: Layers },
  summon: { label: 'nav.summon', Icon: Sparkles },
  'card-fusion': { label: 'nav.cardFusion', Icon: Layers },
  tree: { label: 'nav.tree', Icon: GitFork },
  build: { label: 'nav.build', Icon: Swords },
  collection: { label: 'nav.collection', Icon: LibraryBig },
} as const
type Modal = 'games' | 'profile' | 'login' | 'library' | 'saved' | 'save-plan' | 'language' | 'sources'
type Session = { user: User; records: Entry[] }

function useCatalog(game: string) {
  const [games, setGames] = useState<Game[]>([])
  const [data, setData] = useState<{ game: string; catalog: Catalog; metadata: EditionMetadata }>()
  const [failure, setFailure] = useState<MessageRef>()
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let current = true
    setFailure(undefined)
    api<Game[]>('/games').then(list => {
      if (!current) return
      setGames(list)
      if (!list.some(item => item.id === game)) setFailure(msg('error.unknownVersion'))
    }).catch(e => { if (current) setFailure(message(e)) })
    return () => { current = false }
  }, [game, retry])
  const version = games.find(item => item.id === game)
  useEffect(() => {
    let current = true
    if (version?.available) {
      api<Catalog>('/games/' + game + '/catalog').then(catalog => {
        if (!current) return
        if (!catalog.entities.length) return setFailure(msg('error.emptyCatalog'))
        catalog.entities.sort((a, b) => a.name.localeCompare(b.name, 'en'))
        const metadata = resolveEditionMetadata(game, catalog)
        if (!metadata) return setFailure(msg('error.editionMetadata'))
        setData({ game, catalog, metadata })
      }).catch(e => { if (current) setFailure(message(e)) })
    }
    return () => { current = false }
  }, [game, version?.available, retry])
  return { games, version, catalog: data?.game === game ? data.catalog : undefined,
    metadata: data?.game === game ? data.metadata : undefined, failure, retry: () => setRetry(i => i + 1) }
}

export default function App() {
  const route = useRoute()
  const { games, version, catalog, metadata, failure, retry } = useCatalog(route.game)
  const [modal, setModal] = useState<Modal>()
  const [session, setSession] = useState<Session>()
  const [guest, setGuest] = useState<Preferences>({})
  const [guestLocale, setGuestLocale] = useState(readGuestLocale)
  const [languageBusy, setLanguageBusy] = useState(false)
  const [languageError, setLanguageError] = useState<MessageRef>()
  const [notice, setNotice] = useState<MessageRef>()
  const [reason, setReason] = useState<MessageRef>()
  const [snapshot, setSnapshot] = useState<{ owned: string[]; mode: PlanMode }>({ owned: [], mode: 'progression' })
  const [planError, setPlanError] = useState<MessageRef>()
  const [savingPlan, setSavingPlan] = useState(false)
  const [loadingAccount, setLoadingAccount] = useState(true)
  const pending = useRef(new Set<string>())
  const navigationEpoch = useRef(0)
  const currentSession = useRef<Session | undefined>(undefined)
  const sessionEpoch = useRef(0)
  const [sessionVersion, setSessionVersion] = useState(0)
  const [accountError, setAccountError] = useState<MessageRef>()
  const reconciliation = useRef(0)
  const checking = useRef(false)
  const revision = useRef(0)
  const mutations = useRef(0)
  const channel = useRef<BroadcastChannel | undefined>(undefined)

  const user = session?.user ?? null
  const prefs = user?.preferences ?? { ...guest, locale: guestLocale }
  const accountLocale = user?.preferences.locale
  const locale = isLocale(accountLocale) ? accountLocale : guestLocale
  const { t, personaLabel } = useMemo(() => localeTools(locale, route.game), [locale, route.game])
  const allRecords = session?.records
  const records = useMemo(() => (allRecords ?? []).filter(e => e.game === route.game), [allRecords, route.game])
  const lookup = useMemo(() => Marks(records), [records])
  const owned = useMemo(() => records.filter(e => e.kind === 'owned').map(e => e.entity), [records])
  const selected = catalog?.entities.find(e => e.name === (route.name || metadata?.default_persona))
  const saved = records.find(e => String(e.id) === route.record && e.entity === selected?.name &&
    (route.page === 'build' && e.kind === 'build' || route.page === 'tree' && e.kind === 'plan'))
  const pinned = allRecords?.filter(e => e.kind === 'pin' || e.pinned).length || 0

  function installSession(next?: Session, discard = false) {
    if (discard || currentSession.current?.user.id !== next?.user.id) {
      // Unmount private drafts and dialogs; old async actions cannot update the new view.
      setSessionVersion(++sessionEpoch.current)
      pending.current.clear()
      setModal(undefined)
      setLanguageBusy(false)
      setLanguageError(undefined)
      setSnapshot({ owned: [], mode: 'progression' })
      setSavingPlan(false)
      setPlanError(undefined)
    }
    currentSession.current = next
    setSession(next)
  }

  async function reconcile(discard = false): Promise<User | undefined> {
    const ticket = ++reconciliation.current
    const latest = () => ticket === reconciliation.current
    checking.current = true
    if (discard) installSession(undefined, true)
    if (!currentSession.current) setLoadingAccount(true)
    setAccountError(undefined)
    try {
      // /me discovers the cookie identity; subsequent reads must belong to that identity.
      // A between-request switch makes /records fail; discover again, never mix the results.
      for (let attempt = 0; attempt < 2; attempt++) {
        const before = revision.current
        const account = await api<User>('/me')
        if (!latest()) return
        if (currentSession.current && currentSession.current.user.id !== account.id) {
          installSession(undefined, true)
          setLoadingAccount(true)
        }
        try {
          const records = await api<Entry[]>('/records', 'GET', undefined, account.id)
          if (!latest()) return
          // A focus check must not overwrite a newer local mutation with an older snapshot.
          if (currentSession.current?.user.id !== account.id || (before === revision.current && !mutations.current)) {
            installSession({ user: account, records })
          }
          return account
        } catch (error) {
          if (!latest()) return
          if (!(error instanceof ApiError) || ![401, 412].includes(error.status)) throw error
          installSession(undefined, true)
          setLoadingAccount(true)
          if (attempt === 1) throw error
        }
      }
    } catch (error) {
      if (!latest()) return
      if (error instanceof ApiError && error.status === 401) {
        if (currentSession.current) {
          installSession(undefined, true)
          setNotice(msg('account.sessionExpired'))
        }
      } else {
        setAccountError(message(error))
      }
    } finally {
      if (latest()) {
        checking.current = false
        setLoadingAccount(false)
      }
    }
  }

  useEffect(() => {
    const recheck = () => { if (!checking.current) void reconcile() }
    const visible = () => { if (document.visibilityState === 'visible') recheck() }
    if (typeof BroadcastChannel !== 'undefined') {
      channel.current = new BroadcastChannel('velvet-session')
      channel.current.onmessage = event => {
        if (event.data === 'changed') void reconcile(true)
        else if (event.data === 'preferences') void reconcile()
      }
    }
    window.addEventListener('focus', recheck)
    document.addEventListener('visibilitychange', visible)
    void reconcile()
    return () => {
      reconciliation.current++
      channel.current?.close()
      channel.current = undefined
      window.removeEventListener('focus', recheck)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [])

  // These callbacks close over the displayed user and epoch, not the current cookie.
  // A stale event may never be resubmitted with a different user's identity.
  const isCurrent = () => !!user && sessionVersion === sessionEpoch.current && currentSession.current?.user.id === user.id
  function assertCurrent() {
    if (!isCurrent()) throw new ApiError(412, 'The signed-in account has changed. Check your session before continuing.')
  }
  async function protectedCall<T>(path: string, method: string, body?: unknown): Promise<T> {
    assertCurrent()
    const expected = user!.id
    mutations.current++
    revision.current++
    try {
      const result = await api<T>(path, method, body, expected)
      if (path === '/auth/logout') {
        channel.current?.postMessage('changed')
        if (!isCurrent()) void reconcile(true)
      }
      assertCurrent()
      return result
    } catch (error) {
      if (isCurrent() && error instanceof ApiError && [401, 412].includes(error.status)) {
        setNotice(message(error))
        void reconcile(true)
      }
      throw error
    } finally {
      mutations.current--
      revision.current++
    }
  }
  function changeSession(update: (previous: Session) => Session) {
    assertCurrent()
    installSession(update(currentSession.current!))
    revision.current++
  }
  useEffect(() => {
    if (!notice) return
    const timeout = window.setTimeout(() => setNotice(undefined), 4000)
    return () => window.clearTimeout(timeout)
  }, [notice])
  useEffect(() => {
    document.title = [route.name, t(navigation[route.page].label), 'Velvet Compendium'].filter(Boolean).join(' · ')
  }, [route.name, route.page, t])

  useEffect(() => {
    const moved = () => {
      navigationEpoch.current++
      // Plan drafts belong to the displayed edition and target, not a later page.
      setModal(previous => previous === 'save-plan' || previous === 'sources' ? undefined : previous)
      setSnapshot({ owned: [], mode: 'progression' })
      setSavingPlan(false)
      setPlanError(undefined)
    }
    window.addEventListener('hashchange', moved)
    return () => window.removeEventListener('hashchange', moved)
  }, [])

  function routeGuard() {
    const hash = location.hash
    const epoch = navigationEpoch.current
    return () => hash === location.hash && epoch === navigationEpoch.current && isCurrentRoute(route)
  }

  useEffect(() => {
    const changed = (event: StorageEvent) => {
      if (event.key === guestLocaleKey || event.key === null) setGuestLocale(readGuestLocale())
    }
    window.addEventListener('storage', changed)
    return () => window.removeEventListener('storage', changed)
  }, [])

  function applyGuestLocale(next: Locale) {
    setGuestLocale(next)
    persistGuestLocale(next)
  }
  function close() { setModal(undefined) }
  function login(explanation?: MessageRef) { setReason(explanation); setModal('login') }
  async function chooseLanguage(next: Locale) {
    if (languageBusy) return
    const epoch = sessionEpoch.current
    setLanguageBusy(true)
    setLanguageError(undefined)
    try {
      if (user) {
        const updated = await protectedCall<User>('/me', 'PATCH', { preferences: { locale: next } })
        changeSession(old => ({ ...old, user: updated }))
        channel.current?.postMessage('preferences')
      } else {
        if (sessionVersion !== sessionEpoch.current || currentSession.current) throw new ApiError(412, 'The signed-in account has changed.')
        applyGuestLocale(next)
      }
      if (epoch === sessionEpoch.current) {
        setNotice(msg('account.languageSaved'))
        setModal(previous => previous === 'language' ? undefined : previous)
      }
    } catch (error) {
      if (epoch === sessionEpoch.current) setLanguageError(message(error))
    } finally {
      if (epoch === sessionEpoch.current) setLanguageBusy(false)
    }
  }
  async function signedIn(account: User) {
    channel.current?.postMessage('changed')
    const actual = await reconcile(true)
    if (actual?.id === account.id && currentSession.current?.user.id === account.id) {
      setNotice(msg('account.signedIn', { name: actual.display_name }))
    }
  }
  async function signOut() {
    await protectedCall<void>('/auth/logout', 'POST')
    assertCurrent()
    navigate('compendium')
    void reconcile(true)
    setNotice(msg('account.signedOut'))
  }
  async function saveProfile(display_name: string, preferences: Preferences) {
    if (user) {
      const next = await protectedCall<User>('/me', 'PATCH', { display_name, preferences })
      changeSession(old => ({ ...old, user: next }))
      if (next.preferences.locale !== user.preferences.locale) channel.current?.postMessage('preferences')
    } else {
      if (sessionVersion !== sessionEpoch.current || currentSession.current) throw new ApiError(412, 'The signed-in account has changed.')
      setGuest(preferences)
      if (preferences.locale) applyGuestLocale(preferences.locale)
    }
    close()
    setNotice(msg('account.preferencesSaved'))
    tap(preferences)
  }
  function changeRecords(update: (records: Entry[]) => Entry[]) {
    changeSession(old => ({ ...old, records: update(old.records) }))
  }
  async function remove(entry: Entry) {
    const stillHere = routeGuard()
    await protectedCall<void>('/records/' + entry.id, 'DELETE')
    changeRecords(list => list.filter(e => e.id !== entry.id))
    if (saved?.id === entry.id && stillHere()) navigate(route.page, entry.entity, entry.game)
  }
  async function store(data: Partial<Entry>, updating?: Entry) {
    const result = await protectedCall<Entry>(updating ? '/records/' + updating.id : '/records', updating ? 'PATCH' : 'POST', data)
    changeRecords(list => [result, ...list.filter(e => e.id !== result.id)])
    return result
  }
  async function toggle(kind: Mark, name: string) {
    if (!user) return login(msg('account.signInMarks'))
    const key = [sessionVersion, route.game, kind, name].join('/')
    if (pending.current.has(key)) return
    pending.current.add(key)
    try {
      const old = lookup(kind, name)
      if (old) await remove(old)
      else await store({ kind, entity: name, game: route.game })
      const label = { owned: 'library.listCollection', favorite: 'library.listFavorites', goal: isSpellCardEdition(route.game) ? 'p1.goalList' : isTarotEdition(route.game) ? 'p2.goalList' : 'library.listGoals', pin: 'library.listPins' } as const
      if (isCurrent()) setNotice(msg(old ? 'library.markRemoved' : 'library.markAdded', { name, list: msg(label[kind]) }))
    } catch (e) { if (isCurrent()) setNotice(message(e)) } finally { pending.current.delete(key) }
  }
  const save: Save = async (kind, payload, title) => {
    if (!user) return login(msg(kind === 'plan' ? 'account.signInSavedPlan' : 'account.signInBuild'))
    const stillHere = routeGuard()
    if (!stillHere()) throw new ApiError(409, 'The page changed. Open the intended entry again before saving.')
    const result = await store(saved ? { title, payload } : { kind, title, payload, game: route.game, entity: selected?.name }, saved)
    assertCurrent()
    if (stillHere()) {
      openRecord(result)
      close()
    }
    setNotice(msg(kind === 'plan' ? 'library.fusionPlanSaved' : 'library.buildSaved'))
  }
  function view() {
    if (failure) return <div className="empty" role="alert">
      <p>{t(failure)}</p><button className="button" onClick={retry}>{t('common.tryAgain')}</button>
      <button className="text-button" onClick={() => setModal('games')}>{t('nav.chooseGame')}</button>
    </div>
    if (games.length && !games.some(item => item.available)) return <NoDataDemo />
    if (version && !version.available) return <section className={'unavailable ' + (version.id.startsWith('smt') ? 'smt' : 'persona')}>
      <BookOpen size={42} />
      <h1 className="display">{version.title}</h1>
      <p>{t('nav.unavailableEdition')}</p>
      <button className="button paper" onClick={() => setModal('games')}>{t('nav.chooseGame')}</button>
    </section>
    if (!version || !catalog || !metadata || loadingAccount) return <div className="empty" role="status">{t('nav.opening')}</div>
    if (version.id === "smt3" && metadata.smt3_advanced !== "stateful_v1" && route.page === "build") return <div className="empty" role="status"><p>{t("smt3.buildUnsupported")}</p><button className="button primary" onClick={()=>navigate("tree",selected?.name??"")}>{t("catalog.fusionTree")}</button></div>
    if (isStrikersEdition(version.id) && !['compendium', 'fusion', 'collection'].includes(route.page)) return <div className="empty" role="status">
      <p>{t('p5s.unsupportedMechanic')}</p>
      <button className="button primary" onClick={() => navigate('fusion', selected?.name ?? '')}>{t('p5s.fusionTitle')}</button>
      <button className="text-button" onClick={() => navigate('compendium')}>{t('nav.openCompendium')}</button>
    </div>
    if (isSpellCardEdition(version.id) && !['compendium', 'card-fusion', 'collection'].includes(route.page)) return <div className="empty" role="status">
      <p>{t(route.page === 'summon' ? 'error.spellNotTarot' : 'p1.unsupportedMechanic')}</p>
      <button className="button primary" onClick={() => navigate('card-fusion', selected?.name ?? '')}>{t('p1.cardFusionTitle')}</button>
      <button className="text-button" onClick={() => navigate('compendium')}>{t('nav.openCompendium')}</button>
    </div>
    if (!isSpellCardEdition(version.id) && route.page === 'card-fusion' && !isTarotEdition(version.id)) return <div className="empty" role="status">
      <p>{t('error.fusionNotSpellCards')}</p>
      <button className="button" onClick={() => navigate('fusion', selected?.name ?? '')}>{t('nav.fusion')}</button>
    </div>
    if (isTarotEdition(version.id) && !['compendium', 'summon', 'collection'].includes(route.page)) return <div className="empty" role="status">
      <p>{t(route.page === 'card-fusion' ? 'error.tarotNotSpellCards' : 'p2.unsupportedMechanic')}</p>
      <button className="button primary" onClick={() => navigate('summon', selected?.name ?? '')}>{t('p2.summonTitle')}</button>
      <button className="text-button" onClick={() => navigate('compendium')}>{t('nav.openCompendium')}</button>
    </div>
    if (!isTarotEdition(version.id) && route.page === 'summon') return <div className="empty" role="status">
      <p>{t('error.fusionNotTarot')}</p>
      <button className="button" onClick={() => navigate('fusion', selected?.name ?? '')}>{t('nav.fusion')}</button>
    </div>
    if (!selected || (route.record && !saved)) return <div className="empty">
      <p>{t('nav.entryUnavailable')}</p>
      <button className="button" onClick={() => navigate('compendium')}>{t('nav.openCompendium')}</button>
    </div>
    const data = { game: version, catalog, metadata, selected, lookup, toggle }
    const key = [version.id, selected.name, route.record].join('/')
    if (isSmt5Edition(version.id)) {
      if (route.page==='fusion') return <Smt5FusionView key={key} {...data}/>
      if (route.page==='tree') return <Smt5TreeView key={key} {...data} owned={owned} saved={saved} save={save} library={()=>setModal('saved')}/>
      if (route.page==='build') return <Smt5BuildView key={key} {...data} saved={saved} save={save} library={()=>setModal('saved')}/>
    }
    if (isSmt4Edition(version.id)) {
      if (route.page==='fusion') return <Smt4FusionView key={key} {...data}/>
      if (route.page==='tree') return <Smt4TreeView key={key} {...data} owned={owned} saved={saved} save={save} library={()=>setModal('saved')}/>
      if (route.page==='build') return <Smt4BuildView key={key} {...data} saved={saved} save={save} library={()=>setModal('saved')}/>
    }
    switch (route.page) {
      case 'compendium': return <Compendium key={version.id} {...data} detail={!!route.name} />
      case 'collection': return <Compendium key={version.id + '-collection'} {...data} collection />
      case 'card-fusion': return <SpellCardFusion key={version.id} {...data} />
      case 'summon': return <SummoningPlanner key={version.id} {...data} />
      case 'fusion': return isStrikersEdition(version.id) ? <StrikersFusion key={version.id} {...data} owned={owned} /> : version.id==='smt3' ? <Smt3Fusion key={version.id} {...data} owned={owned}><Calculator key={key} {...data}/></Smt3Fusion> : <Calculator key={key} {...data} />
      case 'build': return version.id==='smt3' ? <Smt3Build key={key} {...data} save={save} saved={saved} library={()=>setModal('saved')}/> : <BuildPlanner key={key} {...data} save={save} saved={saved} records={records} library={() => setModal('saved')} />
      case 'tree': return <Smt3TreeSwitch key={version.id} {...data} owned={saved?.payload.owned ?? owned}><div className="tree-page">
        <div className="tool-head">
          <h1 className="display">{t('catalog.fusionTree')}</h1>
          <PersonaChoice entities={catalog.entities} name={selected.name} onChange={name => navigate('tree', name)} label={t('tree.targetPersona')} />
          <button className="button" onClick={() => setModal('saved')}>{t('library.savedPlans')}</button>
        </div>
        {saved && <div className="snapshot">{t('library.planSnapshot', { title: saved.title })} <button className="text-button" onClick={() => navigate('tree', selected.name)}>{t('library.useCurrentCollection')}</button></div>}
        <Suspense fallback={<p role="status">{t('tree.loading')}</p>}>
          <Tree key={key} game={route.game} editionTitle={version.title} initialMode={saved?.payload.mode ?? 'progression'} target={selected} entities={catalog.entities} owned={saved?.payload.owned ?? owned}
            onSelect={name => navigate('compendium', name)} isGoal={!!lookup('goal', selected.name)}
            onGoal={() => void toggle('goal', selected.name)}
            onSave={(list, mode) => {
              if (!user) return login(msg('account.signInPlan'))
              setSnapshot({ owned: list, mode }); setPlanError(undefined); setModal('save-plan')
            }} />
        </Suspense>
      </div></Smt3TreeSwitch>
    }
  }
  return <LocaleProvider locale={locale} game={route.game}><div className="app" lang={locale} data-theme={prefs.theme ?? 'game'} data-game={route.game}
    onClick={event => { if ((event.target as Element).closest('button')) tap(prefs) }}>
    <a className="skip" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>{t('nav.skip')}</a>
    <header className="masthead">
      <div className="frame header-inner">
        <button className="brand" onClick={() => navigate('compendium')} aria-label="Velvet Compendium">
          <img width="44" height="40" alt="" src="/mark.svg" /><span>Velvet <small>Compendium</small></span>
        </button>
        <button className="game" aria-label={t('nav.chooseGame')} onClick={() => setModal('games')}>
          <span>{version?.title ?? t('nav.chooseGame')}</span><ChevronDown size={16} />
        </button>
        <nav aria-label={t('nav.main')}>
          {pagesForEdition(route.game,metadata?.smt3_advanced==="stateful_v1").map(page => {
            const { label, Icon } = navigation[page]
            return <button key={page} className="nav-item" disabled={version && !version.available}
              aria-current={page === route.page ? 'page' : undefined}
              onClick={() => navigate(page, page === 'collection' || page === 'compendium' ? '' : selected?.name)}>
              <Icon size={18} /><span>{t(label)}</span>
            </button>
          })}
        </nav>
        <div className="account-controls">
          <button className="language-control" title={t('common.language')} aria-label={t('common.language')} disabled={loadingAccount}
            onClick={() => { setLanguageError(undefined); setModal('language') }}><Globe size={17} /><span>{locale.toUpperCase()}</span></button>
          <button className="square" title={t('account.preferences')} aria-label={t('account.preferences')} disabled={loadingAccount} onClick={() => setModal('profile')}><Settings size={19} /></button>
          <button disabled={loadingAccount} className="account" aria-label={t(user ? 'account.profile' : accountError ? 'account.checkSession' : 'account.signIn')}
            onClick={() => user ? setModal('profile') : accountError ? void reconcile() : login()}>
            <UserRound size={17} /><span>{user?.display_name || t(accountError ? 'account.checkSession' : 'account.signIn')}</span>
          </button>
        </div>
      </div>
    </header>
    <main id="main" className="frame" tabIndex={-1} key={sessionVersion}>
      {accountError && <Issue>{t(accountError)} <button className="text-button" onClick={() => void reconcile()}>{t('account.retrySession')}</button></Issue>}
      {version?.available && catalog && !loadingAccount && <SourceDisclosure catalog={catalog} game={version.id} onOpen={() => setModal('sources')} />}
      <EditionArt game={route.game}>{view()}</EditionArt>
    </main>
    <button className="pin-dock" aria-label={t('library.pinnedItems')} onClick={() => setModal('library')}><Pin size={17} /> <span>{t('library.pinned')}</span> <b>{pinned}</b></button>
    {notice && <div className="notice" role="status">{t(notice)}<button className="square" onClick={() => setNotice(undefined)} aria-label={t('nav.dismiss')}><X size={15} /></button></div>}
    {modal === 'games' && <Dialog title={t('nav.chooseGame')} onClose={close}>
      {[...new Set(games.map(game => game.series))].map(series => <section key={series} className="series">
        <h3>{series}</h3>
        {games.filter(item => item.series === series).map(item =>
          <button key={item.id} aria-current={route.game === item.id ? 'true' : undefined}
            onClick={() => {
              if (item.id !== route.game) navigate('compendium', '', item.id)
              close()
            }}>
            <strong>{item.title}</strong>
            <small>{t(item.available ? 'common.available' : 'nav.awaitingData')}</small>
            {route.game === item.id ? <Check size={17} /> : <ChevronRight size={17} />}
          </button>)}
      </section>)}
    </Dialog>}
    {modal === 'sources' && version?.available && catalog && <DataSources game={version} catalog={catalog}
      sourceIds={route.page !== 'collection' && selected
        ? [selected.source_id, selected.name_ja_source_id, ...(selected.condition_source_ids ?? []), metadata?.source_id] : [metadata?.source_id]} onClose={close} />}
    {modal === 'language' && <Dialog title={t('common.languageChoose')} onClose={close}>
      <p className="muted mb-4">{t('common.languageHint')}</p>
      <div className="language-options">{locales.map(code => <button key={code} type="button" className="language-option" lang={code}
        aria-pressed={locale === code} disabled={languageBusy} onClick={() => void chooseLanguage(code)}>
        <strong>{languageNames[code]}</strong><span>{code.toUpperCase()}</span>{locale === code && <Check size={18} />}
      </button>)}</div>
      <Issue>{languageError && t(languageError)}</Issue>
    </Dialog>}
    {modal === 'login' && <Auth reason={reason && t(reason)} onLogin={signedIn} onClose={close} />}
    {modal === 'profile' && <Profile user={user} prefs={prefs} locale={locale} onSave={saveProfile} onLogout={signOut} onClose={close} />}
    {(modal === 'library' || modal === 'saved') && <Library entries={allRecords ?? []} games={games} onClose={close}
      initialTab={modal === 'saved' ? 'saved' : 'pins'} onPin={async entry => { await store({ pinned: !entry.pinned }, entry) }}
      onDelete={remove} user={user} login={login} />}
    {modal === 'save-plan' && selected && <Dialog title={t('library.saveFusionPlan')} onClose={close}>
      <form className="form" onSubmit={async event => {
        event.preventDefault()
        const title = String(new FormData(event.currentTarget).get('title')).trim()
        const stillHere = routeGuard()
        setSavingPlan(true)
        try { await save('plan', snapshot, title) } catch (e) {
          if (isCurrent() && stillHere()) setPlanError(message(e))
        } finally {
          if (isCurrent() && stillHere()) setSavingPlan(false)
        }
      }}>
        <label>{t('library.planName')}<input name="title" defaultValue={saved?.title || t('tree.defaultPlanName', { name: selected.name })} maxLength={100} required pattern=".*\S.*" /></label>
        <p className="muted">{t('library.recalculate', { name: personaLabel(selected), count: snapshot.owned.length, policy: t(snapshot.mode === 'progression' ? 'tree.progressionShort' : 'tree.classicShort') })}</p>
        <Issue>{planError && t(planError)}</Issue><button className="button primary" disabled={savingPlan}>{t(saved ? 'library.updatePlan' : 'library.savePlan')}</button>
      </form>
    </Dialog>}
    <VisitWarning localeReady={!loadingAccount} />
  </div></LocaleProvider>
}
