import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Check, ChevronDown, Search } from 'lucide-react'
import { useI18n } from './i18n'
import type { Entity } from './api'

export type ChoiceOption = { value: string; title: string; detail?: string; level?: string; search?: string; disabled?: boolean }
const fold = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLocaleLowerCase().trim()
const matches = (entry: ChoiceOption, query: string) =>
  fold(query).split(/\s+/).every(word => fold([entry.title, entry.detail, entry.level, entry.search, entry.value].filter(Boolean).join(' ')).includes(word))
// Prefer exact canonical/localized names over partial matches (Pixie before High Pixie).
const rankedOptions = (options: ChoiceOption[], query: string) => {
  const q=fold(query)
  if(!q)return options
  const rank=(o:ChoiceOption) => {
    const names=[o.value,o.title,o.title.split(' (')[0]].map(fold)
    return names.includes(q)?0:names.some(n=>n.startsWith(q))?1:2
  }
  return options.filter(o=>matches(o,query)).sort((a,b)=>rank(a)-rank(b))
}

export function Smt3Select({ label, value, options, onChange, icon, searchable=false, showLabel=false }: {
  label: string; value: string; options: ChoiceOption[]; onChange: (value: string) => void; icon?: ReactNode; searchable?: boolean; showLabel?: boolean
}) {
  const { t } = useI18n()
  const id = useId()
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const search = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState('')
  const [above, setAbove] = useState(false)
  const [height, setHeight] = useState(272)
  const selected = options.find(o => o.value === value)
  const filtered = rankedOptions(options, query)
  const enabled = filtered.filter(o => !o.disabled)
  const current = enabled.find(o => o.value === active) ?? enabled[0]
  const optionId = (v: string) => id+'-option-'+options.findIndex(o=>o.value===v)
  const hasSearch = searchable || options.length > 10

  function close(focus=false) {
    setOpen(false)
    if (focus) trigger.current?.focus()
  }
  function toggle() {
    if (open) { close(); return }
    setQuery('')
    setActive(selected && !selected.disabled ? selected.value : options.find(o=>!o.disabled)?.value ?? '')
    setOpen(true)
  }
  function choose(o: ChoiceOption) {
    if (o.disabled) return
    close(true)
    if (o.value !== value) onChange(o.value)
  }
  function keys(e: KeyboardEvent<HTMLElement>) {
    if (e.nativeEvent.isComposing) return
    if (e.key==='Escape' && open) { e.preventDefault(); e.stopPropagation(); close(true); return }
    if (e.key==='Tab' && open) { close(); return }
    if (!open && ['ArrowDown','ArrowUp','Enter',' '].includes(e.key)) { e.preventDefault(); toggle(); return }
    if (!open) return
    if (['ArrowDown','ArrowUp','Home','End'].includes(e.key)) {
      if ((e.key==='Home'||e.key==='End') && e.target===search.current && query) return
      e.preventDefault(); if (!enabled.length) return
      const old=enabled.findIndex(o=>o.value===current?.value)
      const next=e.key==='Home'?0:e.key==='End'?enabled.length-1:e.key==='ArrowDown'?Math.min(enabled.length-1,old+1):Math.max(0,old-1)
      setActive(enabled[next].value)
    } else if (e.key==='Enter' || (e.key===' ' && e.target!==search.current)) {
      e.preventDefault(); if (current) choose(current)
    }
  }

  useLayoutEffect(()=>{
    if (!open) return
    const layout=()=>{
      const rect=trigger.current?.getBoundingClientRect()
      if (!rect) return
      const below=window.innerHeight-rect.bottom-12, up=rect.top-12
      const placeAbove=below<270 && up>below
      setAbove(placeAbove)
      setHeight(Math.max(100,Math.min(300,(placeAbove?up:below)-(hasSearch?53:0))))
    }
    layout()
    const update=(e:Event)=>{if(e.type==='scroll'&&e.target instanceof Node&&root.current?.contains(e.target)) return;layout()}
    window.addEventListener('resize',update)
    window.addEventListener('scroll',update,true)
    if(hasSearch) search.current?.focus({preventScroll:true})
    return ()=>{window.removeEventListener('resize',update);window.removeEventListener('scroll',update,true)}
  },[open,hasSearch])
  useEffect(()=>{
    if (!open) return
    const outside=(e:PointerEvent)=>{if(e.target instanceof Node&&!root.current?.contains(e.target))close()}
    document.addEventListener('pointerdown',outside)
    return ()=>document.removeEventListener('pointerdown',outside)
  },[open])
  useEffect(()=>{
    if(open && current && list.current) {
      const row=document.getElementById(optionId(current.value))
      if(row) {
        const panel=list.current.getBoundingClientRect(), item=row.getBoundingClientRect()
        if(item.top<panel.top) list.current.scrollTop-=panel.top-item.top
        else if(item.bottom>panel.bottom) list.current.scrollTop+=item.bottom-panel.bottom
      }
    }
    // Only the active option should scroll; typing and pointer hover must not move the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[open,current?.value])
  return <div ref={root} className={'choice smt3-choice'+(showLabel?' smt3-demon-choice':'')+(open?' is-open':'')}
    onBlur={e=>{if(e.relatedTarget && !e.currentTarget.contains(e.relatedTarget))close()}}>
    {showLabel&&<span className="smt3-choice-caption" id={id+'-caption'}>{label}</span>}
    <button ref={trigger} type="button" className="smt3-choice-trigger" role="combobox" aria-label={label} aria-haspopup="listbox"
      aria-expanded={open} aria-controls={open?id+'-list':undefined} aria-describedby={id+'-selection'}
      aria-activedescendant={open&&!hasSearch&&current?optionId(current.value):undefined} onClick={toggle} onKeyDown={keys}>
      {icon&&<span className="smt3-choice-icon">{icon}</span>}
      <span className="smt3-choice-value" id={id+'-selection'}><strong>{selected?.title??t('common.selectPersona')}</strong>
        {selected?.detail&&<small>{selected.detail}</small>}</span>
      {selected?.level&&<span className="smt3-choice-level">{selected.level}</span>}
      <ChevronDown size={18} className="smt3-choice-chevron" aria-hidden="true"/>
    </button>
    {open&&<div className={'smt3-choice-popover'+(above?' above':'')}>
      {hasSearch&&<div className="smt3-choice-search"><Search size={16} aria-hidden="true"/>
        <input ref={search} type="search" aria-label={label+' · '+t('smt3.searchChoice')} role="combobox" aria-expanded="true"
          aria-haspopup="listbox" aria-controls={id+'-list'} aria-autocomplete="list" aria-activedescendant={current?optionId(current.value):undefined}
          placeholder={t('smt3.searchChoice')} value={query} onChange={e=>{setQuery(e.target.value);setActive(rankedOptions(options,e.target.value).find(o=>!o.disabled)?.value??'')}} onKeyDown={keys}/>
        <span aria-live="polite" className="smt3-choice-count">{filtered.length}/{options.length}</span></div>}
      <div ref={list} id={id+'-list'} role="listbox" aria-label={label} className="smt3-choice-options" style={{maxHeight:height}}>
        {filtered.map(o=><div key={o.value} id={optionId(o.value)} role="option" aria-selected={value===o.value}
          aria-disabled={o.disabled||undefined} data-choice-value={o.value}
          className={'smt3-choice-option'+(current?.value===o.value?' active':'')+(value===o.value?' selected':'')}
          onMouseDown={e=>{e.preventDefault()}} onClick={()=>choose(o)}>
          <span className="smt3-choice-value"><strong>{o.title}</strong>{o.detail&&<small>{o.detail}</small>}</span>
          {o.level&&<span className="smt3-choice-level">{o.level}</span>}
          <span className="smt3-choice-tick">{value===o.value&&<Check size={16} aria-hidden="true"/>}</span>
        </div>)}
        {!filtered.length&&<p className="smt3-choice-empty" role="status">{t('smt3.noChoiceMatches')}</p>}
      </div>
    </div>}
  </div>
}

export function Smt3UnlockPicker({entities, value, onChange}:{entities:Entity[];value:string[];onChange:(v:string[])=>void}){
  const {t,personaLabel,arcana}=useI18n()
  const [query,setQuery]=useState('')
  const selected=new Set(value)
  const filtered=entities.filter(e=>matches({value:e.name,title:personaLabel(e),detail:arcana(e.arcana),search:e.name_ja},query))
  return <div className="smt3-unlock-picker">
    <div className="smt3-choice-search"><Search size={16} aria-hidden="true"/><input type="search"
      aria-label={t('smt3.searchChoice')} placeholder={t('smt3.searchChoice')} value={query} onChange={e=>setQuery(e.target.value)}/>
      <span className="smt3-choice-count">{value.length}/{entities.length}</span></div>
    <div className="smt3-unlock-options" role="group" aria-label={t('smt3.unlockNames')}>
      {filtered.map(e=><label key={e.name} className="smt3-unlock-option"><input type="checkbox" checked={selected.has(e.name)}
        onChange={v=>onChange(v.target.checked?[...value,e.name]:value.filter(n=>n!==e.name))}/>
        <span><strong>{personaLabel(e)}</strong><small>{arcana(e.arcana)}</small></span><span className="smt3-choice-level">{t('common.level',{level:e.level})}</span></label>)}
      {!filtered.length&&<p className="smt3-choice-empty" role="status">{t('smt3.noChoiceMatches')}</p>}
    </div>
  </div>
}
