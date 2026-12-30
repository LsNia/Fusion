import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, getNodesBounds, getViewportForBounds, Handle, Position, ReactFlow, ReactFlowProvider, useReactFlow,
  type Edge, type Node, type NodeProps } from '@xyflow/react'
import { Check, Crosshair, Flag, Maximize, Minus, Plus, RotateCcw, Save, ScanSearch, Search, Waypoints } from 'lucide-react'
import { api, ApiError, editionAssumptions, fetchRecipePage, fusionCapabilities, hasPagedRecipes, message, normalize, type Entity, type PlanMode, type PreferredRecipe, type Recipe, type RecipePage, type TreeProps } from './api'
import { Dialog, Issue, Portrait, RecipePager } from './ui'
import { msg, useI18n, type LocaleTools, type MessageRef } from './i18n'
import '@xyflow/react/dist/style.css'
import './tree.css'

type Branch = { path: string; name: string }
type Choices = Record<string, Recipe>
type Plan = { missing: string[]; operations: number; steps: Recipe[] }
type Tile = Node<{
  entry: Entity; branch: Branch; cycle: boolean; ownedLeaf: boolean; owned: boolean; selected: boolean
  recipe?: Recipe; inspect: (branch: Branch, collapse: boolean) => void; open: (name: string) => void
}, 'persona'>

function PersonaNode({ data }: NodeProps<Tile>) {
  const { t, locale, persona, personaLabel, arcana, recipeKind } = useI18n()
  const { entry, branch, cycle, ownedLeaf, owned, recipe, inspect, open } = data
  const name = persona(entry)
  const canonical = name !== entry.name ? entry.name : undefined
  const hasToggle = !cycle && !ownedLeaf
  const nameBox = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const box = nameBox.current
    if (!box) return
    const labels = Array.from(box.querySelectorAll<HTMLElement>('.vc-name, .vc-canonical'))
    let disposed = false
    const scale = (label: HTMLElement, ratio: number) => {
      const current = Number.parseFloat(getComputedStyle(label).fontSize)
      if (current > 0 && ratio < 1) label.style.fontSize = Math.max(1, Math.floor(current * ratio * 10) / 10) + 'px'
    }
    function fitName() {
      if (disposed || !box || box.clientWidth === 0) return
      for (const label of labels) {
        label.style.fontSize = ''
        // scrollWidth is in logical node pixels, independent of graph zoom.
        // Natural line breaks remain; only an overflowing unbroken word shrinks.
        if (label.clientWidth > 0 && label.scrollWidth > label.clientWidth) {
          scale(label, Math.max(1, label.clientWidth - 2) / label.scrollWidth)
        }
      }
      const body = box.closest('.vc-node-body')
      if (body) {
        const style = getComputedStyle(body)
        const height = body.clientHeight - Number.parseFloat(style.paddingTop) - Number.parseFloat(style.paddingBottom)
        // Bilingual labels also have to fit the existing fixed-height tile.
        if (height > 0 && box.scrollHeight > height) {
          const ratio = Math.max(1, height - 1) / box.scrollHeight
          for (const label of labels) scale(label, ratio)
        }
      }
    }
    fitName()
    if (document.fonts.status !== 'loaded') void document.fonts.ready.then(fitName)
    return () => { disposed = true; for (const label of labels) label.style.fontSize = '' }
  }, [name, canonical, locale, hasToggle])
  const label = t(cycle ? 'common.cycle' : branch.path === 'r' ? 'common.target' : owned ? 'common.owned' : 'common.missing')
  return <article className={['vc-node', data.selected && 'inspected', cycle && 'loop'].filter(Boolean).join(' ')}>
    <Handle type="target" position={Position.Top} />
    <div className="vc-node-head">
      <span className={owned ? 'held' : 'needed'}>{label}</span>
      <span>{t('common.levelArcana', { level: entry.level, arcana: arcana(entry.arcana) })}</span>
    </div>
    <div className="vc-node-body">
      <button className="vc-tile-main nodrag nopan" onClick={() => open(entry.name)} aria-label={t('common.open', { name: personaLabel(entry) })}>
        <Portrait entity={entry} /><strong ref={nameBox}><span className="vc-name">{name}</span>{canonical && <small className="vc-canonical">{canonical}</small>}</strong>
      </button>
      {hasToggle && <button className="vc-toggle nodrag nopan" onClick={() => inspect(branch, Boolean(recipe))}
        aria-label={t(recipe ? 'tree.collapse' : 'tree.expand', { name: personaLabel(entry) })} aria-expanded={!!recipe}>
        {recipe ? <Minus /> : <Plus />}
      </button>}
    </div>
    {cycle ? <div className="vc-cycle" >{t('tree.alreadyBranch')}</div> : ownedLeaf ? <div className="vc-terminal" >{t('tree.inventoryLeaf')}</div> :
      <button className="vc-route-link nodrag nopan" onClick={() => inspect(branch, false)}
        aria-label={t('tree.showRecipes', { name: personaLabel(entry) })}>
        {recipe ? t('fusion.resultHeading', { kind: recipeKind(recipe.kind) }) : t(entry.treasure ? 'catalog.acquisition' : 'tree.viewRecipes')}
        <ScanSearch size={16} />
      </button>}
    <Handle type="source" position={Position.Bottom} />
  </article>
}

const nodeTypes = { persona: PersonaNode }
const canvasMinZoom = .12
const fit = { padding: .14, maxZoom: 1.08, minZoom: .23 }
const noMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
const laneHeight = 212
const revealFade = 160
const inventoryKey = (values: string[]) => JSON.stringify([...new Set(values)].sort())

// A path includes only its own ancestors; the same named input in a sibling
// branch is independent. A supplied/owned ancestor may be used as a leaf.
function branchNames(target: string, choices: Choices, path: string): string[] | undefined {
  const sections = path.split('.')
  if (sections.shift() !== 'r') return
  const names = [target]
  let parent = 'r'
  for (const section of sections) {
    const ingredient = choices[parent]?.ingredients[Number(section)]
    if (!ingredient) return
    names.push(ingredient)
    parent += '.' + section
  }
  return names
}

function circularInputs(recipe: Recipe, lineage: string[], owned: Set<string>) {
  return [...new Set(recipe.ingredients.filter(name => lineage.includes(name) && !owned.has(name)))]
}

// Compare immutable base levels from this edition's own catalogue, never an
// inferred summoning price. Available inputs are independent terminal leaves.
function nonLowerInputs(recipe: Recipe, entities: Map<string, Entity>, owned: Set<string>) {
  const parentLevel = entities.get(recipe.result)?.level
  return recipe.ingredients.filter(name => !owned.has(name) &&
    (parentLevel === undefined || (entities.get(name)?.level ?? Infinity) >= parentLevel))
}

function allowedRecipe(recipe: Recipe, lineage: string[], entities: Map<string, Entity>, owned: Set<string>, mode: PlanMode) {
  return recipe.result === lineage.at(-1) && recipe.ingredients.every(name => entities.has(name)) &&
    !circularInputs(recipe, lineage, owned).length &&
    (mode === 'classic' || !nonLowerInputs(recipe, entities, owned).length)
}

function missingStatSum(recipe: Recipe, entities: Map<string, Entity>, owned: Set<string>) {
  return recipe.ingredients.reduce((sum, name) => {
    if (owned.has(name)) return sum
    const stats = entities.get(name)?.stats
    return sum + (stats?.length === 5 && stats.every(Number.isFinite) ? stats.reduce((total, stat) => total + stat, 0) : Infinity)
  }, 0)
}

function progressionScore(recipe: Recipe, entities: Map<string, Entity>, owned: Set<string>) {
  const levels = recipe.ingredients.filter(name => !owned.has(name)).map(name => entities.get(name)?.level ?? Infinity)
  return [Math.max(0, ...levels), levels.reduce((sum, level) => sum + level, 0), missingStatSum(recipe, entities, owned), levels.length]
}

function orderRecipes(recipes: Recipe[], lineage: string[], entities: Map<string, Entity>, owned: Set<string>, mode: PlanMode) {
  // Classic deliberately retains the general recipe index order. Progression
  // ranks eligible recipes by highest missing level, total levels, actual sum
  // of five base stats, then count; backend order breaks exact ties.
  if (mode === 'classic') return recipes
  return recipes.map((recipe, order) => ({
    recipe, order, allowed: allowedRecipe(recipe, lineage, entities, owned, mode),
    score: progressionScore(recipe, entities, owned),
  })).sort((a, b) => Number(b.allowed) - Number(a.allowed) ||
    a.score[0] - b.score[0] || a.score[1] - b.score[1] || a.score[2] - b.score[2] || a.score[3] - b.score[3] || a.order - b.order
  ).map(item => item.recipe)
}

// Revalidate after inventory/policy changes without deleting unrelated branches.
function pruneChoices(target: string, old: Choices, entities: Map<string, Entity>, owned: Set<string>, mode: PlanMode): Choices {
  const next: Choices = {}
  function visit(name: string, path: string, ancestors: string[]) {
    if (ancestors.includes(name) || (path !== 'r' && owned.has(name))) return
    const lineage = [...ancestors, name]
    const recipe = old[path]
    if (!recipe || !allowedRecipe(recipe, lineage, entities, owned, mode)) return
    next[path] = recipe
    recipe.ingredients.forEach((ingredient, i) => visit(ingredient, path + '.' + i, lineage))
  }
  visit(target, 'r', [])
  return Object.keys(next).length === Object.keys(old).length ? old : next
}

// A node's identity is its path. Identical names in separate branches are independent.
// Give each leaf one lane, then center the parent above its own children.
function layout(target: string, choices: Choices, entities: Map<string, Entity>, owned: Set<string>, mode: PlanMode,
  active: Branch, inspect: Tile['data']['inspect'], open: TreeProps['onSelect'], labels: LocaleTools) {
  const nodes: Tile[] = []
  const edges: Edge[] = []
  let lane = 0
  function visit(name: string, path: string, ancestors: string[]): number {
    const repeated = ancestors.includes(name)
    const ownedLeaf = path !== 'r' && owned.has(name)
    const cycle = repeated && !ownedLeaf
    const lineage = [...ancestors, name]
    const chosen = choices[path]
    const recipe = !ownedLeaf && !repeated && chosen && allowedRecipe(chosen, lineage, entities, owned, mode) ? chosen : undefined
    const children = recipe?.ingredients.map((child, i) => {
      const id = path + '.' + i
      edges.push({ id, source: path, target: id, type: 'smoothstep', selectable: false,
        style: { stroke: owned.has(child) ? 'var(--gold)' : 'var(--quiet)', strokeWidth: 2 } })
      return visit(child, id, lineage)
    })
    const x = children?.length ? (children[0] + children[children.length - 1]) / 2 : 266 * lane++
    nodes.push({
      id: path, type: 'persona', position: { x, y: ancestors.length * laneHeight },
      width: 238, height: 136, ariaLabel: cycle || ownedLeaf ? labels.t(cycle ? 'tree.nodeCycle' : 'tree.nodeOwned', { name: labels.personaLabel(entities.get(name)!) }) : labels.personaLabel(entities.get(name)!),
      // Fixed, unselectable React Flow nodes otherwise disable pointer events on nested controls.
      style: { pointerEvents: 'all' },
      data: { entry: entities.get(name)!, owned: owned.has(name), recipe, inspect, open,
        cycle, ownedLeaf, selected: active.path === path, branch: { path, name } },
    })
    return x
  }
  visit(target, 'r', [])
  return { nodes, edges }
}

function replaceBranch(old: Choices, path: string, recipe?: Recipe) {
  const next = Object.fromEntries(Object.entries(old).filter(([id]) => id !== path && !id.startsWith(path + '.')))
  if (recipe) next[path] = recipe
  return next
}

function Inventory({ entities, values, onApply, onClose }: {
  entities: Entity[]; values: string[]; onApply: (next: string[]) => void; onClose: () => void
}) {
  const { t, personaLabel } = useI18n()
  const [picked, setPicked] = useState(new Set(values))
  const [q, setQ] = useState('')
  return <Dialog title={t('tree.availableIngredients')} onClose={onClose}>
    <p>{t('tree.inventoryHint')}</p>
    <input className="vc-input" type="search" aria-label={t('tree.findIngredients')} placeholder={t('tree.findIngredients')}
      value={q} onChange={event => setQ(event.target.value)} />
    <div className="vc-checklist">
      {entities.filter(e => normalize(e.name + ' ' + (e.name_ja ?? '')).includes(normalize(q))).map(e => (
        <label key={e.name}>
          <input type="checkbox" checked={picked.has(e.name)} onChange={event => {
            const next = new Set(picked)
            if (event.target.checked) next.add(e.name)
            else next.delete(e.name)
            setPicked(next)
          }} />
          {personaLabel(e)}<small>{t('common.level', { level: e.level })}</small>
        </label>
      ))}
    </div>
    <div className="vc-actions">
      <button className="button" onClick={() => setPicked(new Set())}>{t('common.clear')}</button>
      <button className="button vc-primary" onClick={() => onApply([...picked])}>{t('tree.useSelection', { count: picked.size })}</button>
    </div>
  </Dialog>
}

function Workspace({ target, entities, game, editionTitle, initialMode, owned, onSelect, onGoal, isGoal, onSave }: TreeProps) {
  const labels = useI18n()
  const { t, locale, persona, personaLabel, arcana, recipeKind } = labels
  const root = useMemo(() => ({ path: 'r', name: target.name }), [target.name])
  const [active, setActive] = useState(root)
  const [choices, setChoices] = useState<Choices>({})
  const choicesSnapshot = useRef<Choices>({})
  useLayoutEffect(() => { choicesSnapshot.current = choices }, [choices])
  const [mode, setMode] = useState<PlanMode>(initialMode)
  const currentMode = useRef(initialMode)
  const [reveal, setReveal] = useState<{ depth: number; total: number }>()
  const [options, setOptions] = useState<Recipe[]>([])
  const [page, setPage] = useState<RecipePage>()
  const [preferredCount, setPreferredCount] = useState<number>()
  const paged = hasPagedRecipes(game)
  const minimumZoom = (fusionCapabilities(game)?.maxIngredients ?? 6) > 6 ? .08 : canvasMinZoom
  const [busy, setBusy] = useState(true)
  const [failure, setFailure] = useState<{ message: MessageRef; retry: () => void }>()
  const [plan, setPlan] = useState<Plan>()
  const [selection, setSelection] = useState<string[]>()
  const [inventory, setInventory] = useState(false)
  const [query, setQuery] = useState('')
  const list = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLDivElement>(null)
  const requests = useRef(0)
  const revealFrame = useRef<number | undefined>(undefined)
  const available = selection ?? owned
  const availableKey = inventoryKey(available)
  const previousAvailable = useRef(availableKey)
  const possessed = useMemo(() => new Set(available), [available])
  const currentOwned = useRef(possessed)
  const index = useMemo(() => new Map(entities.map(e => [e.name, e])), [entities])
  const flow = useReactFlow<Tile>()
  const cancelFrame = useCallback(() => {
    if (revealFrame.current !== undefined) cancelAnimationFrame(revealFrame.current)
    revealFrame.current = undefined
  }, [])
  const stopReveal = useCallback(() => {
    cancelFrame()
    setReveal(undefined)
  }, [cancelFrame])

  // Animate presentation only. The complete plan remains in choices and has one
  // stable layout throughout the reveal. At most one frame callback is pending.
  function startReveal(total: number) {
    stopReveal()
    if (!total || noMotion()) return
    const duration = Math.min(1100, 170 * total)
    let started: number | undefined
    let shown = 0
    setReveal({ depth: 0, total })
    function advance(now: number) {
      started ??= now
      const elapsed = now - started
      if (noMotion() || elapsed >= duration + revealFade) {
        revealFrame.current = undefined
        setReveal(undefined)
        return
      }
      const depth = Math.min(total, Math.floor(elapsed / duration * total))
      if (depth !== shown) {
        shown = depth
        setReveal({ depth, total })
      }
      revealFrame.current = requestAnimationFrame(advance)
    }
    revealFrame.current = requestAnimationFrame(advance)
  }

  // Fit the completed layout once, including levels that will be revealed later.
  // Never refit on the animation frames; users can pan or zoom during the reveal.
  const fitAll = useCallback((nodes: Tile[], animate = true, minZoom = fit.minZoom) => {
    const rect = canvas.current?.getBoundingClientRect()
    if (!rect?.width || !rect.height || !flow.viewportInitialized) return
    const viewport = getViewportForBounds(getNodesBounds(nodes), rect.width, rect.height, minZoom, fit.maxZoom, fit.padding)
    void flow.setViewport(viewport, { duration: animate && !noMotion() ? 210 : 0 })
  }, [flow])

  const inspect = useCallback(async (branch: Branch, collapse = false) => {
    stopReveal()
    const request = ++requests.current
    setActive(branch)
    setQuery('')
    setBusy(true)
    setFailure(undefined)
    setPlan(undefined)
    setOptions([])
    setPage(undefined)
    setPreferredCount(undefined)
    // Capture the exact current branch, inventory and policy before any asynchronous request.
    const capturedLineage = branchNames(root.name, choicesSnapshot.current, branch.path)
    const capturedMode = currentMode.current
    const capturedOwned = [...currentOwned.current]
    const ownedAtStart = new Set(capturedOwned)
    if (collapse) setChoices(old => branchNames(root.name, old, branch.path)?.at(-1) === branch.name
      ? replaceBranch(old, branch.path) : old)
    try {
      if (paged && (!capturedLineage || capturedLineage.at(-1) !== branch.name)) {
        throw new ApiError(422, 'The suggested route violates the selected recipe policy. Try recalculating it.')
      }
      const [batch, preferred] = await Promise.all([
        fetchRecipePage(game, branch.name),
        paged ? api<PreferredRecipe>('/games/' + game + '/recipes/preferred', 'POST', {
          target: branch.name, owned: capturedOwned, lineage: capturedLineage, mode: capturedMode,
        }) : Promise.resolve(undefined),
      ])
      if (request !== requests.current) return
      if (paged && (!preferred || preferred.basis !== 'base_levels' ||
          !Number.isInteger(preferred.eligible_total) || preferred.eligible_total < 0 || preferred.eligible_total > batch.total ||
          preferred.recipe === undefined || (preferred.recipe === null) !== (preferred.eligible_total === 0) ||
          preferred.recipe && (!Array.isArray(preferred.recipe.ingredients) || !capturedLineage ||
            capturedLineage.slice(0, -1).includes(branch.name) ||
            branch.path !== 'r' && ownedAtStart.has(branch.name) ||
            !allowedRecipe(preferred.recipe, capturedLineage, index, ownedAtStart, capturedMode)))) {
        throw new ApiError(422, 'The suggested route violates the selected recipe policy. Try recalculating it.')
      }
      const recipes = batch.recipes
      setOptions(recipes)
      if (paged) {
        setPage(batch)
        setPreferredCount(preferred!.eligible_total)
      }
      list.current?.scrollTo(0, 0)
      if (!collapse) setChoices(old => {
        if (request !== requests.current) return old
        const lineage = branchNames(root.name, old, branch.path)
        if (!lineage || lineage.at(-1) !== branch.name || lineage.slice(0, -1).includes(branch.name) ||
          (branch.path !== 'r' && currentOwned.current.has(branch.name))) return old
        const policy = currentMode.current
        if (paged && (JSON.stringify(lineage) !== JSON.stringify(capturedLineage) || policy !== capturedMode ||
            inventoryKey([...currentOwned.current]) !== inventoryKey(capturedOwned))) return old
        const allowed = (recipe: Recipe) => allowedRecipe(recipe, lineage, index, currentOwned.current, policy)
        const chosen = old[branch.path]
        if (chosen && allowed(chosen)) return old
        const next = paged ? preferred?.recipe ?? undefined : orderRecipes(recipes, lineage, index, currentOwned.current, policy).find(allowed)
        return chosen || next ? replaceBranch(old, branch.path, next) : old
      })
    } catch (reason) {
      if (request === requests.current) setFailure({ message: message(reason), retry: () => void inspect(branch, collapse) })
    } finally {
      if (request === requests.current) setBusy(false)
    }
  }, [game, root.name, index, paged, stopReveal])
  useEffect(() => {
    void inspect(root)
    return () => {
      requests.current++
      cancelFrame()
    }
  }, [root, inspect, cancelFrame])

  // The locally selected inventory takes precedence over collection marks.
  // An external effective-inventory change invalidates both an in-flight solve and its reveal.
  useLayoutEffect(() => {
    currentOwned.current = possessed
    if (previousAvailable.current !== availableKey) {
      previousAvailable.current = availableKey
      setChoices(old => pruneChoices(root.name, old, index, possessed, currentMode.current))
      void inspect(root)
    }
  }, [availableKey, possessed, root, index, inspect])

  async function changePage(offset: number) {
    if (!paged || !page) return
    const branch = active
    const request = ++requests.current
    setBusy(true)
    setFailure(undefined)
    try {
      const batch = await fetchRecipePage(game, branch.name, offset)
      if (request !== requests.current) return
      // Only presentation changes here; never replace the chosen branch or preferred count.
      setOptions(batch.recipes)
      setPage(batch)
      list.current?.scrollTo(0, 0)
    } catch (reason) {
      if (request === requests.current) setFailure({ message: message(reason), retry: () => void changePage(offset) })
    } finally {
      if (request === requests.current) setBusy(false)
    }
  }

  function changePolicy(next: PlanMode) {
    if (next === currentMode.current) return
    currentMode.current = next
    setMode(next)
    setChoices(old => pruneChoices(root.name, old, index, currentOwned.current, next))
    void inspect(root)
  }

  async function optimize() {
    const policy = currentMode.current
    stopReveal()
    const request = ++requests.current
    setBusy(true)
    setFailure(undefined)
    setPlan(undefined)
    try {
      const result = await api<Plan>('/games/' + game + '/optimize', 'POST', { target: root.name, owned: available, mode: policy })
      if (request !== requests.current) return
      const best = new Map(result.steps.map(step => [step.result, step]))
      const next: Choices = {}
      let deepest = 0
      function visit(name: string, path: string, ancestors: Set<string>) {
        deepest = Math.max(deepest, ancestors.size)
        const step = best.get(name)
        if (!step || ancestors.has(name)) return
        next[path] = step
        step.ingredients.forEach((child, i) => visit(child, path + '.' + i, new Set([...ancestors, name])))
      }
      visit(root.name, 'r', new Set())
      if (pruneChoices(root.name, next, index, new Set(available), policy) !== next) {
        throw new ApiError(422, 'The suggested route violates the selected recipe policy. Try recalculating it.')
      }
      setChoices(next)
      setActive(root)
      setPlan(result)
      startReveal(deepest)
    } catch (reason) {
      if (request === requests.current) {
        const advice = policy === 'progression' && reason instanceof ApiError && reason.status === 422 &&
          reason.message === 'No lower-level fusion route is available.'
          ? [msg('tree.noRouteAdvice')] : undefined
        setFailure({ message: { ...message(reason), following: advice }, retry: () => void optimize() })
      }
    } finally {
      if (request === requests.current) setBusy(false)
    }
  }

  const graph = useMemo(() => layout(target.name, choices, index, possessed, mode, active, inspect, onSelect, labels),
    [target.name, choices, index, possessed, mode, active, inspect, onSelect, labels])
  const shownGraph = useMemo(() => {
    if (!reveal) return graph
    return {
      nodes: graph.nodes
        .filter(node => node.position.y <= reveal.depth * laneHeight)
        .map(node => node.id === 'r' ? node : { ...node, className: 'vc-reveal-node' }),
      edges: graph.edges
        .filter(edge => edge.target.split('.').length - 1 <= reveal.depth)
        .map(edge => ({ ...edge, className: 'vc-reveal-edge' })),
    }
  }, [graph, reveal])
  // The full layout changes with the chosen recipes, not with the reveal depth.
  useLayoutEffect(() => {
    if (reveal) {
      // The optimized layout may relocate the root substantially. Set its
      // complete viewport before the first paint, rather than flying from the
      // previous layout through an empty canvas.
      fitAll(graph.nodes, false)
      return
    }
    const frame = requestAnimationFrame(() => fitAll(graph.nodes))
    return () => cancelAnimationFrame(frame)
  }, [choices, root, fitAll])

  const focus = index.get(active.name)!
  const displayName = (name: string) => index.has(name) ? personaLabel(index.get(name)!) : name
  const ariaLabelConfig = useMemo(() => ({
    'node.a11yDescription.default': t('graph.nodeDescription'),
    'node.a11yDescription.keyboardDisabled': t('graph.nodeDescription'),
    'node.a11yDescription.ariaLiveMessage': ({ direction, x, y }: { direction: string; x: number; y: number }) => t('graph.move', { direction, x, y }),
    'edge.a11yDescription.default': t('graph.edgeDescription'),
    'controls.ariaLabel': t('graph.controlPanel'),
    'controls.zoomIn.ariaLabel': t('graph.zoomIn'),
    'controls.zoomOut.ariaLabel': t('graph.zoomOut'),
    'controls.fitView.ariaLabel': t('graph.fitView'),
    'controls.interactive.ariaLabel': t('graph.interactive'),
    'minimap.ariaLabel': t('graph.minimap'),
    'handle.ariaLabel': t('graph.handle'),
  }), [t])
  const lineage = branchNames(root.name, choices, active.path)
  const branchIsCurrent = lineage?.at(-1) === active.name
  function blockedReason(recipe: Recipe) {
    if (!lineage || !branchIsCurrent) return t('tree.branchChanged')
    if (lineage.slice(0, -1).includes(active.name) || (active.path !== 'r' && possessed.has(active.name))) return t('tree.ownedTerminal')
    if (recipe.result !== active.name || recipe.ingredients.some(name => !index.has(name))) return t('tree.missingCatalogue')
    const repeated = circularInputs(recipe, lineage, possessed)
    const circular = repeated.length ? t('tree.circularReason', { names: repeated.map(displayName).join(', ') }) : ''
    const higher = mode === 'progression' ? nonLowerInputs(recipe, index, possessed) : []
    const levelBlock = higher.length
      ? t(higher.length === 1 ? 'tree.levelReasonOne' : 'tree.levelReasonMany', {
        names: higher.map(name => t('tree.namedLevel', { name: displayName(name), level: index.get(name)!.level })).join(', '),
        target: personaLabel(focus), level: focus.level,
      })
      : ''
    return [circular, levelBlock].filter(Boolean).join(' ')
  }
  const ordered = orderRecipes(options, lineage ?? [], index, possessed, mode)
  const visible = ordered.filter(r => normalize(r.ingredients.map(name => name + ' ' + (index.get(name)?.name_ja ?? '')).join(' ')).includes(normalize(query)))
  const totalCount = paged ? page?.total ?? 0 : options.length
  const usableCount = paged ? preferredCount ?? 0 : options.filter(r => !blockedReason(r)).length
  const visibleUsable = visible.filter(r => !blockedReason(r)).length
  const current = choices[active.path]
  const currentOutsidePage = paged && current && !visible.some(r => r.kind === current.kind && r.ingredients.join('|') === current.ingredients.join('|'))

  function chooseRecipe(recipe: Recipe) {
    if (blockedReason(recipe)) return
    stopReveal()
    setChoices(old => {
      const currentPath = branchNames(root.name, old, active.path)
      if (!currentPath || currentPath.at(-1) !== active.name || currentPath.slice(0, -1).includes(active.name) ||
        (active.path !== 'r' && currentOwned.current.has(active.name)) ||
        !allowedRecipe(recipe, currentPath, index, currentOwned.current, currentMode.current)) return old
      return replaceBranch(old, active.path, recipe)
    })
  }
  return <section className="vc-tree" aria-label={t('tree.routes')} data-revealing={reveal ? 'true' : undefined}
    data-reveal-depth={reveal?.depth} data-reveal-total={reveal?.total}>
    <div className="vc-actions">
      <button className="button" onClick={() => { stopReveal(); setInventory(true) }}><Check size={18} />{t('common.countAvailable', { count: available.length })}</button>
      <button className="button vc-primary" disabled={busy} onClick={optimize}><Waypoints size={18} />{t('tree.optimize')}</button>
      <button className="button" aria-pressed={isGoal} onClick={onGoal}><Flag size={17} />{t(isGoal ? 'tree.removeGoal' : 'tree.setGoal')}</button>
      <button className="button" onClick={() => { stopReveal(); onSave(available, mode) }}><Save size={17} />{t('library.savePlan')}</button>
    </div>
    <div className="vc-policy">
      <label>{t('tree.recipePolicy')}
        <select value={mode} onChange={event => changePolicy(event.target.value as PlanMode)}>
          <option value="progression">{t('tree.progression')}</option>
          <option value="classic">{t('tree.classic')}</option>
        </select>
      </label>
      <p className={mode === 'classic' ? 'vc-policy-warning' : ''}>
        {t(mode === 'progression' ? 'tree.progressionHint' : 'tree.classicHint')}
      </p>
    </div>
    <div className="vc-workspace">
      <div className="vc-canvas" ref={canvas}>
        <ReactFlow<Tile> nodes={shownGraph.nodes} edges={shownGraph.edges} nodeTypes={nodeTypes} fitView fitViewOptions={fit}
          nodesConnectable={false} nodesDraggable={false} deleteKeyCode={null} minZoom={minimumZoom} maxZoom={1.8}
          elementsSelectable={false} zoomOnScroll={false} preventScrolling={false} colorMode="dark" ariaLabelConfig={ariaLabelConfig}>
          <Background gap={20} size={1.4} color="#76747e" />
          <Controls showFitView={false} showInteractive={false} />
        </ReactFlow>
        <div className="vc-canvas-tools">
          <button title={t('tree.fitBranches')} aria-label={t('tree.fitBranches')} onClick={() => fitAll(graph.nodes, true, minimumZoom)}><Maximize size={17} /></button>
          <button onClick={() => {
            void inspect(root)
            const node = flow.getNode('r')
            if (node) void flow.setCenter(node.position.x + 119, 90, { zoom: 1, duration: noMotion() ? 0 : 240 })
          }}><Crosshair size={16} />{t('common.target')}</button>
          <button onClick={() => { setChoices({}); void inspect(root) }}><RotateCcw size={16} />{t('common.reset')}</button>
        </div>
      </div>
      <aside className="vc-inspector" aria-label={t('tree.routeDetails')}>
        <header><Portrait entity={focus} /><div>
          <h2>{persona(focus)}</h2>{persona(focus) !== focus.name && <p className="vc-canonical">{focus.name}</p>}<p>{t('common.arcanaLevel', { arcana: arcana(focus.arcana), level: focus.level })}</p>
        </div></header>
        {locale !== 'en' && <p className="source-language">{t('common.sourceFallback')}</p>}
        {focus.condition && <p className="vc-condition">{focus.condition}</p>}
        <Issue>{failure && t(failure.message)}</Issue>
        {failure && <button className="button" onClick={failure.retry}>{t('common.tryAgain')}</button>}
        {busy ? <p role="status">{t('tree.findingRoutes')}</p> : plan ? <>
          <h3>{t('tree.recommended')}</h3>
          <p role="status">{t(plan.operations === 1 ? 'tree.summaryOne' : 'tree.summaryMany', { missing: plan.missing.length, operations: plan.operations })}</p>
          <p>{t(mode === 'progression' ? 'tree.progressionObjective' : 'tree.classicObjective')} {t('tree.repeatHint')}</p>
          {plan.missing.length > 0 && <p className="vc-condition">{t('tree.supplySeparately', { names: plan.missing.map(displayName).join(', ') })}</p>}
          {!plan.operations && !plan.missing.length && <p>{t('tree.alreadyAvailable')}</p>}
          <div className="vc-recipes">
            {plan.steps.map((r, i) => <div key={i} className="vc-step">
              <strong>{i + 1}. {displayName(r.result)}</strong><br />{r.ingredients.map(displayName).join(' + ')}
              {r.condition && <p>{r.condition}</p>}
            </div>)}
          </div>
          <button className="button" onClick={() => void inspect(root)}>{t('tree.exploreAlternatives')}</button>
        </> : !failure && <>
          <h3>{paged ? t('tree.recipeUsable', { usable: usableCount, total: totalCount }) : visibleUsable === visible.length ? t('tree.recipeCount', { count: visible.length }) : t('tree.recipeUsable', { usable: visibleUsable, total: visible.length })}</h3>
          {(paged ? totalCount > 0 : options.length > 5) && <label className="vc-filter"><Search size={17} />
            <input aria-label={t('fusion.filterRecipes')} type="search" placeholder={t('tree.filterPlaceholder')}
              value={query} onChange={event => setQuery(event.target.value)} /></label>}
          {paged && page && <RecipePager page={page} onChange={offset => void changePage(offset)} />}
          {currentOutsidePage && <div className="vc-selected-recipe">
            <p>{t('tree.selectedOutsidePage')}</p>
            <strong>{current.ingredients.map(displayName).join(' + ')}</strong>
          </div>}
          {!totalCount && <p>{t(focus.treasure ? 'tree.obtainTreasure' : 'tree.noBaseRecipe')} {focus.area} {focus.floor}</p>}
          {!!totalCount && !visible.length && <p>{t(paged ? 'fusion.noPageMatches' : 'tree.noMatchingCombination')}</p>}
          {!!totalCount && usableCount === 0 && (mode === 'classic'
            ? <p className="vc-condition">{t('tree.noCycleFree')}</p>
            : <p className="vc-condition">{t('tree.noLowerBranch')} {t(focus.special ? 'tree.specialBlocked' : 'tree.ordinaryBlocked')} {t('tree.otherPolicy')}</p>)}
          {usableCount > 0 && visible.length > 0 && visibleUsable === 0 && <p>{t(paged ? 'tree.pageBlocked' : 'tree.filterBlocked')}</p>}
          <div className="vc-recipes" ref={list}>
            {visible.map(r => {
              const reason = blockedReason(r)
              const statSum = missingStatSum(r, index, possessed)
              return <button key={JSON.stringify(r.ingredients)}
                aria-pressed={!!current && current.ingredients.join('|') === r.ingredients.join('|')}
                disabled={!!reason} onClick={() => chooseRecipe(r)}>
                <strong>{r.ingredients.map(displayName).join(' + ')}</strong>
                <span>{t('common.availability', { kind: recipeKind(r.kind), available: r.ingredients.filter(n => possessed.has(n)).length, total: r.ingredients.length })}</span>
                {mode === 'progression' && <small>{t('tree.baseLevels', { levels: r.ingredients.map(name => index.get(name)?.level ?? '?').join(' + ') })} · {t('tree.missingStats', { sum: Number.isFinite(statSum) ? statSum : '—' })}</small>}
                {r.condition && r.condition !== focus.condition && <small>{r.condition}</small>}
                {reason && <small className="vc-blocked">{reason}</small>}
              </button>
            })}
          </div>
        </>}
        <button className="button" onClick={() => onSelect(focus.name)}>{t('tree.openEntry')}</button>
      </aside>
    </div>
    <p className="vc-note">{editionTitle} · {t('tree.baseLevelRecipes')} {editionAssumptions(game) && t('common.editionAssumptions')} {t('tree.planHint')}</p>
    {inventory && <Inventory entities={entities} values={available} onClose={() => setInventory(false)}
      onApply={values => {
        setInventory(false)
        setSelection(values)
        currentOwned.current = new Set(values)
        previousAvailable.current = inventoryKey(values)
        setChoices(old => pruneChoices(root.name, old, index, currentOwned.current, currentMode.current))
        void inspect(root)
      }} />}
  </section>
}

export default function Tree(props: TreeProps) {
  return <ReactFlowProvider key={props.game + '/' + props.target.name}><Workspace {...props} /></ReactFlowProvider>
}
