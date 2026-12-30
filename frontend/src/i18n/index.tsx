import { createContext, useContext, useLayoutEffect, useMemo, type ReactNode } from 'react'
import { localeTools, type Locale, type LocaleTools } from './messages'

export * from './messages'
const LocaleContext = createContext<LocaleTools>(localeTools('en'))

export function LocaleProvider({ locale, game, children }: { locale: Locale; game?: string; children: ReactNode }) {
  const tools = useMemo(() => localeTools(locale, game), [locale, game])
  useLayoutEffect(() => { document.documentElement.lang = locale }, [locale])
  return <LocaleContext.Provider value={tools}>{children}</LocaleContext.Provider>
}
export function useI18n() { return useContext(LocaleContext) }
