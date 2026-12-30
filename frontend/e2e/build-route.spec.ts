import {expect,test,type APIRequestContext,type Page} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {en,type Messages} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

// Independent production QA: actual same-edition skill-route certificates and browser workflows.
type Edition='p5r'|'p5'|'p3r'|'p4g'|'p4'
type Mode='classic'|'progression'
type Entity={name:string;level:number;skills:Record<string,number>;special:boolean;treasure:boolean;inherits:string}
type Skill={name:string;transferable:boolean;unique:string;element:string}
type Catalog={entities:Entity[];skills:Skill[]}
type Snapshot=Catalog&{rules:{inheritance:Record<string,string[]>}}
type Recipe={result:string;ingredients:string[];kind:'normal'|'special'|'treasure';condition:string}
type CapacityEvidence={basis:'occupied_known'|'distinct_non_native_known'|'distinct_eligible_known';input_occupied_count:number;counted_skills:number;result_innate_count:number;conservative:boolean}
type Node={id:number;persona:string;origin:'owned'|'acquire'|'fusion';level:number;initial_skills:string[];skills:string[];native:{skill:string;learned_at:number}[];transfers:{skill:string;from_id:number}[];ingredients:number[];recipe:Recipe|null;capacity:number;capacity_evidence:CapacityEvidence|null}
type Goal={target:string;wanted:string[];owned?:string[];mode?:Mode}
type Witness={status:'found'|'incomplete'|'unsupported'|'not_found';reason:null|string;target:string;wanted:string[];achieved:string[];unmet:{skill:string;reason:string}[];mode:Mode;final_id:number|null;nodes:Node[];operations:number;missing:string[];selection:'manual_eligibility'|'randomized_eligibility';basis:string;scope:string;assumptions:string[];limitations:string[];sources:{url:string;label:string}[]}
const headers={'X-Velvet':'1'}
const base=(game:Edition)=>'/api/games/'+game
const games:Edition[]=['p5r','p5','p3r','p4g','p4']
const sorted=(list:string[])=>[...list].sort()
const distinct=(list:string[])=>new Set(list).size===list.length
const world='Izanagi-no-Okami'
const worldIngredients=['Izanagi','Sandman','Nata Taishi','Girimehkala','Norn','Okuninushi','Orthrus','Kartikeya','Mithra','Tzitzimitl','Cu Chulainn','Legion']
const knownReasons=['search_limit','scope_limited','skill_unavailable','no_native_donor','native_capacity','no_route_in_model']

test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))
async function data(request:APIRequestContext,game:Edition):Promise<Catalog>{const r=await request.get(base(game)+'/catalog');expect(r.status()).toBe(200);return r.json()}
async function plan(request:APIRequestContext,game:Edition,goal:Goal):Promise<Witness>{
  const r=await request.post(base(game)+'/optimize-build',{headers,data:goal,timeout:25000});expect(r.status(),JSON.stringify({game,goal})).toBe(200);expect(r.headers()['cache-control']).toContain('no-store');return r.json()
}
async function eligible(request:APIRequestContext,game:Edition,target:string):Promise<string[]>{const r=await request.get(base(game)+'/allowed-skills',{params:{target}});expect(r.status()).toBe(200);return r.json()}
async function direct(request:APIRequestContext,game:Edition,body:Record<string,unknown>,result?:string):Promise<Recipe>{
  const r=await request.post(base(game)+'/fuse',{headers,data:body});expect(r.status(),JSON.stringify({game,body})).toBe(200);const row:Recipe=await r.json();if(result)expect(row.result).toBe(result);return row
}

// Independently encoded documented conservative capacity arithmetic. Input
// skill counts are recomputed from actual topological occurrences, not trusted
// from the optimizer's stated capacity or its internal search state.
function threshold(game:Edition,count:number){
  if(count<(game==='p5'||game==='p5r'?3:1))return 0
  if(game==='p3r'&&count>=32)return 6 // deliberately conservative above 41
  if((game==='p5r'||game==='p5')&&count>=32)return 6
  if(count>=24)return 5
  if(count>=12)return 4
  if(count>=9)return 3
  if(count>=6)return 2
  return 1
}
function verifyStatus(game:Edition,goal:Goal,w:Witness){
  expect(['found','incomplete','unsupported','not_found']).toContain(w.status)
  expect(w.target).toBe(goal.target);expect(w.wanted).toEqual(goal.wanted);expect(w.mode).toBe(goal.mode??'progression')
  expect(w.selection).toBe(game==='p4'?'randomized_eligibility':'manual_eligibility')
  expect(w.basis).toBe('base_recipes_actual_levels');expect(w.scope).toBe('ordinary_native_donor');expect(w.assumptions).toEqual(expect.arrayContaining(['species_marks_only','native_training','known_retained_skills_only']));expect(w.limitations).toEqual(expect.arrayContaining(['other_acquisition_not_modeled','fusion_bonus_levels_not_modeled','save_conditions_not_verified','level_variants_not_enumerated']));if(game==='p4')expect(w.limitations).toContain('randomized_selection_not_simulated');expect(w.sources.length).toBeGreaterThan(0);for(const source of w.sources){expect(['http:','https:']).toContain(new URL(source.url).protocol);expect(source.label.trim().length).toBeGreaterThan(0)}
  expect(distinct(w.achieved)).toBe(true);expect(distinct(w.unmet.map(x=>x.skill))).toBe(true)
  expect(w.achieved).toEqual(goal.wanted.filter(x=>w.achieved.includes(x)))
  expect(w.unmet.map(x=>x.skill)).toEqual(goal.wanted.filter(x=>!w.achieved.includes(x)))
  for(const u of w.unmet)expect([...knownReasons,'not_searched']).toContain(u.reason)
  if(w.status==='found'){expect(w.reason).toBeNull();expect(w.achieved).toEqual(goal.wanted);expect(w.final_id).not.toBeNull()}
  else{expect(knownReasons).toContain(w.reason);expect(w.unmet.length).toBeGreaterThan(0)}
  if(w.final_id===null){expect(w.achieved).toEqual([]);expect(w.nodes).toEqual([]);expect(w.operations).toBe(0);expect(w.missing).toEqual([])}
  expect(w.nodes.length).toBeLessThanOrEqual(128)
}

async function replay(request:APIRequestContext,game:Edition,goal:Goal,w:Witness,catalog?:Catalog){
  verifyStatus(game,goal,w);if(w.final_id===null)return
  const cat=catalog??await data(request,game);const raw=JSON.parse(readFileSync(new URL(`../../backend/data/${game}.json`,import.meta.url),'utf8')) as Snapshot;const entities=new Map(raw.entities.map(x=>[x.name,x])),skills=new Map(raw.skills.map(x=>[x.name,x]));const publicEntities=new Map(cat.entities.map(x=>[x.name,x]));const owned=new Set(goal.owned??[])
  const seen=new Map<number,Node>(),consumed=new Set<number>(),allow=new Map<string,Set<string>>()
  const getAllowed=async(persona:string)=>{if(!allow.has(persona))allow.set(persona,new Set(await eligible(request,game,persona)));return allow.get(persona)!}
  for(const n of w.nodes){
    const e=entities.get(n.persona);expect(e,n.persona+' edition entity').toBeTruthy();if(!e)throw Error('Unknown persona')
    expect(Number.isInteger(n.id)).toBe(true);expect(n.id).toBeGreaterThan(0);expect(seen.has(n.id),'duplicated occurrence').toBe(false)
    expect(publicEntities.get(n.persona)?.level).toBe(e.level);expect(publicEntities.get(n.persona)?.skills).toEqual(e.skills);expect(Number.isInteger(n.level)).toBe(true);expect(n.level).toBeGreaterThanOrEqual(e.level);expect(n.level).toBeLessThanOrEqual(99);expect([e.level,...Object.values(e.skills)]).toContain(n.level)
    const innate=Object.keys(e.skills).filter(s=>e.skills[s]<=e.level)
    expect(sorted(n.initial_skills)).toEqual(sorted(innate));expect(distinct(n.skills)).toBe(true);expect(n.skills.length).toBeLessThanOrEqual(8)
    expect(distinct(n.native.map(x=>x.skill))).toBe(true);expect(distinct(n.transfers.map(x=>x.skill))).toBe(true)
    for(const nn of n.native){expect(Object.hasOwn(e.skills,nn.skill)).toBe(true);expect(nn.learned_at).toBe(e.skills[nn.skill]);expect(nn.learned_at).toBeLessThanOrEqual(n.level);expect(n.skills).toContain(nn.skill)};expect(sorted(n.native.map(x=>x.skill))).toEqual(sorted(n.skills.filter(x=>Object.hasOwn(e.skills,x))))
    // Skills reported as known retained must have an explicit native or immediate
    // donor witness; allowed-skills alone is never a proof of possession.
    const possessed=new Set([...n.initial_skills,...n.native.map(x=>x.skill),...n.transfers.map(x=>x.skill)])
    expect(n.skills.filter(s=>!possessed.has(s))).toEqual([])
    if(n.origin==='owned'||n.origin==='acquire'){
      expect(n.ingredients).toEqual([]);expect(n.transfers).toEqual([]);expect(n.recipe).toBeNull();expect(n.capacity).toBe(0);expect(n.capacity_evidence).toBeNull()
      if(n.origin==='owned')expect(owned.has(n.persona),n.persona+' is actually in requested inventory').toBe(true)
      else expect(e.special,n.persona+' special cannot be acquired as missing leaf').toBe(false)
    }else{
      expect(n.origin).toBe('fusion');expect(n.recipe).not.toBeNull();expect(distinct(n.ingredients)).toBe(true)
      const recipe=n.recipe!;expect(recipe.result).toBe(n.persona)
      const inputs=n.ingredients.map(id=>{const child=seen.get(id);expect(child,'ingredient must be an earlier occurrence').toBeTruthy();expect(consumed.has(id),'ingredient occurrence reused').toBe(false);consumed.add(id);if(!child)throw Error('Missing input');return child})
      expect(inputs.map(x=>x.persona)).toEqual(recipe.ingredients);expect(distinct(recipe.ingredients)).toBe(true)
      if(w.mode==='progression')for(const input of inputs)if(input.origin!=='owned')expect(entities.get(input.persona)!.level,n.persona+' unowned input '+input.persona).toBeLessThan(e.level)
      // Actual effective current levels, not the reverse index's base recipe:
      // treasure shifts and PS2/Golden trio leader can change after training.
      const body:Record<string,unknown>={ingredients:recipe.ingredients}
      if(recipe.kind==='treasure'){
        expect(game==='p5'||game==='p5r').toBe(true)
        const nonTreasure=inputs.filter(x=>!entities.get(x.persona)!.treasure);expect(nonTreasure).toHaveLength(1);body.level=nonTreasure[0].level
      }else if((game==='p4'||game==='p4g')&&recipe.kind==='normal'&&inputs.length===3)body.current_levels=inputs.map(x=>x.level)
      const actual=await direct(request,game,body,n.persona);expect(actual.kind).toBe(recipe.kind);expect(actual.condition).toBe(recipe.condition);expect(sorted(actual.ingredients)).toEqual(sorted(recipe.ingredients))
      const mask=await getAllowed(n.persona),available=new Set(inputs.flatMap(x=>x.skills))
      const sourceMask=new Set(raw.rules.inheritance[e.inherits]);const valid=[...available].filter(s=>!(game==='p4'&&n.persona===world)&&!Object.hasOwn(e.skills,s)&&sourceMask.has(skills.get(s)?.element??'')&&skills.get(s)?.transferable&&!skills.get(s)?.unique);for(const candidate of valid)expect(mask.has(candidate),'raw source mask/API agreement').toBe(true)
      for(const transfer of n.transfers){
        const source=inputs.find(x=>x.id===transfer.from_id);expect(source,'transfer source is immediate ingredient occurrence').toBeTruthy();expect(source?.skills).toContain(transfer.skill)
        expect(valid).toContain(transfer.skill);expect(mask.has(transfer.skill)).toBe(true);expect(skills.get(transfer.skill)?.transferable).toBe(true);expect(skills.get(transfer.skill)?.unique).toBe('');expect(Object.hasOwn(e.skills,transfer.skill)).toBe(false)
      }
      if(game==='p4'&&n.persona===world)expect(n.transfers).toEqual([])
      const occ=inputs.reduce((s,x)=>s+x.skills.length,0)
      const ev=n.capacity_evidence;expect(ev).not.toBeNull();if(!ev)throw Error('Missing capacity proof')
      const basis:CapacityEvidence['basis']=(game==='p5r'||game==='p5')?'occupied_known':'distinct_eligible_known'
      expect(ev.basis).toBe(basis);expect(ev.input_occupied_count).toBe(occ);expect(ev.result_innate_count).toBe(innate.length)
      const count=basis==='occupied_known'?occ:valid.length
      expect(ev.counted_skills).toBe(count);expect(ev.conservative).toBe(game==='p3r'||game==='p4g'||game==='p4')
      const cap=game==='p4'&&n.persona===world?0:Math.min(threshold(game,count),8-innate.length,valid.length)
      expect(n.capacity,n.persona+' independent capacity').toBe(cap);expect(n.transfers.length).toBeLessThanOrEqual(cap)
      expect(n.initial_skills.length+n.transfers.length).toBeLessThanOrEqual(8)
    }
    seen.set(n.id,n)
  }
  const final=seen.get(w.final_id);expect(final).toBeTruthy();if(!final)throw Error('Missing final node')
  expect(final.persona).toBe(goal.target);expect(consumed.has(final.id)).toBe(false);expect(seen.size-consumed.size).toBe(1)
  expect(w.achieved).toEqual(goal.wanted.filter(x=>final.skills.includes(x)))
  expect(w.operations).toBe(w.nodes.filter(n=>n.origin==='fusion').length)
  expect(sorted(w.missing)).toEqual(sorted(w.nodes.filter(n=>n.origin==='acquire').map(n=>n.persona)))
  // Repeated species in sibling branches is legal. An occurrence cannot be its
  // own dependency; progression additionally checks stricter missing levels.
  const visited=new Set<number>();function walk(n:Node,path:Set<string>){expect(visited.has(n.id)).toBe(false);if(n.origin!=='owned')expect(path.has(n.persona),'ancestor species loop').toBe(false);visited.add(n.id);const next=new Set([...path,n.persona]);for(const x of n.ingredients)walk(seen.get(x)!,next)}walk(final,new Set());expect(visited.size).toBe(w.nodes.length)
}

const depthTwo:Record<Edition,{target:string;skill:string}>={p5r:{target:'Incubus',skill:'Eiha'},p5:{target:'Kelpie',skill:'Agi'},p3r:{target:'Silky',skill:'Rakunda'},p4g:{target:'Sandman',skill:'Rakukaja'},p4:{target:'Sandman',skill:'Rakukaja'}}
const multi:Record<Edition,{target:string;wanted:string[];owned:string[]}>={p5r:{target:'Onmoraki',wanted:['Endure','Tarunda','Agi'],owned:['Agathion','Orpheus F']},p5:{target:'Makami',wanted:['Baisudi','Bufu','Mafrei'],owned:['Apsaras','Jack Frost']},p3r:{target:'Nigi Mitama',wanted:['Bash','Bufu','Magaru'],owned:['Ara Mitama','Valkyrie']},p4g:{target:'Orobas',wanted:['Cleave','Dia','Dodge Ice'],owned:['Angel','Izanagi','Pixie']},p4:{target:'Orobas',wanted:['Cleave','Dia','Dodge Ice'],owned:['Angel','Izanagi','Pixie']}}

test('all five editions prove a real strict two-layer skill donor chain (not mere eligibility)',async({request})=>{
  test.setTimeout(120000)
  for(const game of games){const {target,skill}=depthTwo[game],goal:Goal={target,wanted:[skill],owned:[],mode:'progression'};const w=await plan(request,game,goal);expect(w.status,game+' actual depth-two chain').toBe('found');await replay(request,game,goal,w);expect(w.operations).toBeGreaterThanOrEqual(2);expect(w.nodes.filter(n=>n.transfers.some(t=>t.skill===skill)).length).toBeGreaterThanOrEqual(2)}
})

test('two inherited skills fit independently derived actual slot capacity in every edition',async({request})=>{
  test.setTimeout(120000)
  for(const game of games){const goal:Goal={...multi[game],mode:'progression'};const w=await plan(request,game,goal);expect(w.status,game+' two-slot route').toBe('found');await replay(request,game,goal,w);const root=w.nodes.find(n=>n.id===w.final_id)!;expect(root.transfers.map(t=>t.skill)).toEqual(expect.arrayContaining(goal.wanted.slice(0,2)));expect(root.native.map(t=>t.skill)).toContain(goal.wanted[2]);expect(root.capacity).toBeGreaterThanOrEqual(2)}
})

test('owned species never certifies a nonnative skill; learned native levels are explicit',async({request})=>{
  test.setTimeout(120000)
  for(const game of games){const skill=game==='p4'||game==='p4g'?'Ice Boost':'Mabufu',nativeGoal:Goal={target:'Jack Frost',wanted:[skill],owned:['Jack Frost']};const cat=await data(request,game);const native=await plan(request,game,nativeGoal);expect(native.status).toBe('found');await replay(request,game,nativeGoal,native,cat);expect(native.operations).toBe(0);const final=native.nodes.find(n=>n.id===native.final_id)!;expect(final.origin).toBe('owned');expect(final.level).toBeGreaterThanOrEqual(cat.entities.find(e=>e.name==='Jack Frost')!.skills[skill]);expect(final.native).toEqual(expect.arrayContaining([{skill,learned_at:cat.entities.find(e=>e.name==='Jack Frost')!.skills[skill]}]));
    const inheritedGoal:Goal={target:'Jack Frost',wanted:['Dia'],owned:['Jack Frost']};const inherited=await plan(request,game,inheritedGoal);expect(inherited.status).toBe('found');await replay(request,game,inheritedGoal,inherited,cat);expect(inherited.operations).toBeGreaterThan(0);expect(inherited.nodes.find(n=>n.id===inherited.final_id)?.transfers.some(t=>t.skill==='Dia')).toBe(true)
  }
})

test('incompatible and unique skills never produce a false success; request validation is strict',async({request})=>{
  test.setTimeout(120000)
  for(const game of games){for(const skill of ['Agi',game==='p4'||game==='p4g'?'Die for Me!':'Die For Me!']){const goal:Goal={target:'Jack Frost',wanted:[skill],owned:['Jack Frost'],mode:'classic'};const w=await plan(request,game,goal);expect(w.status).not.toBe('found');await replay(request,game,goal,w);expect(w.achieved).not.toContain(skill)}}
  for(const malformed of [{target:'Jack Frost',wanted:[]},{target:'Jack Frost',wanted:['Dia','Dia']},{target:'Jack Frost',wanted:Array(9).fill('Dia')},{target:'Jack Frost',wanted:['not-a-skill']},{target:'Raoul',wanted:['Dia']},{target:'Jack Frost',wanted:['Dia'],owned:['Raoul']},{target:'Jack Frost',wanted:['Dia'],owned:['Pixie','Pixie']},{target:'Jack Frost',wanted:['Dia'],mode:'invalid'},{target:'Jack Frost',wanted:['Dia'],unknown:true},{target:'Jack Frost',wanted:[null]}]){
    const r=await request.post(base('p4')+'/optimize-build',{headers,data:malformed});expect(r.status(),JSON.stringify(malformed)).toBe(422)
  }
})

test('PS2 World fixed twelve route uses native-only target skills, not its Golden donor eligibility',async({request})=>{
  test.setTimeout(90000)
  const goal:Goal={target:world,wanted:['Agidyne','Megidolaon'],owned:worldIngredients,mode:'progression'}
  const w=await plan(request,'p4',goal);expect(w.status).toBe('found');await replay(request,'p4',goal,w);const final=w.nodes.find(n=>n.id===w.final_id)!;expect(final.recipe?.kind).toBe('special');expect(sorted(final.recipe!.ingredients)).toEqual(sorted(worldIngredients));expect(final.transfers).toEqual([]);expect(final.level).toBeGreaterThanOrEqual(92);expect(w.selection).toBe('randomized_eligibility')
  const unsupported:Goal={target:world,wanted:['Salvation'],owned:[...worldIngredients,world],mode:'classic'};const n=await plan(request,'p4',unsupported);expect(n.status).not.toBe('found');await replay(request,'p4',unsupported,n);expect(n.achieved).toEqual([])
  expect(await eligible(request,'p4g',world)).toContain('Salvation')
})

test('trained donor level changes really alter treasure/trio result; planner cannot certify base recipe substitution',async({request})=>{
  test.setTimeout(120000)
  const fixtures=[{game:'p5r' as const,target:'Ars\u00e8ne',wanted:['Dekaja'],owned:['Obariyon','Regent'],base:{ingredients:['Obariyon','Regent'],level:8},trained:{ingredients:['Obariyon','Regent'],level:12},other:'Orpheus F'},
    {game:'p5' as const,target:'Bicorn',wanted:['Mabufu'],owned:['Koropokguru',"Queen's Necklace"],base:{ingredients:['Koropokguru',"Queen's Necklace"],level:9},trained:{ingredients:['Koropokguru',"Queen's Necklace"],level:14},other:'Ippon-Datara'},
    ...(['p4','p4g'] as const).map(game=>({game,target:'Orobas',wanted:['Tarukaja'],owned:['Angel','Izanagi','Pixie'],base:{ingredients:['Angel','Izanagi','Pixie'],current_levels:[4,1,2]},trained:{ingredients:['Angel','Izanagi','Pixie'],current_levels:[4,5,2]},other:'Senri'}))]
  for(const f of fixtures){await direct(request,f.game,f.base,f.target);await direct(request,f.game,f.trained,f.other);const goal:Goal={target:f.target,wanted:f.wanted,owned:f.owned,mode:'classic'};const w=await plan(request,f.game,goal);await replay(request,f.game,goal,w);/* Any returned witness must replay at its actual levels, including alternate routes. */}
})

test('dense eight-skill Golden/PS2 search is bounded and any presented success is independently replayable',async({request})=>{
  test.setTimeout(120000)
  for(const game of ['p4g','p4'] as Edition[]){const cat=await data(request,game);const target='Thor',entity=cat.entities.find(x=>x.name===target)!;const allowed=await eligible(request,game,target);const successful:Goal={target,wanted:['Ziodyne','Arms Master','Absorb Fire','Absorb Ice','Absorb Physical','Absorb Wind'],owned:[],mode:'classic'};const positive=await plan(request,game,successful);expect(positive.status).toBe('found');await replay(request,game,successful,positive,cat);expect(positive.operations).toBeGreaterThanOrEqual(2);const nonnative=allowed.filter(x=>!Object.hasOwn(entity.skills,x));const wanted=[...Object.keys(entity.skills).slice(0,3),...nonnative.slice(0,5)];expect(wanted).toHaveLength(8);const goal:Goal={target,wanted,owned:[],mode:'classic'};const start=Date.now();const w=await plan(request,game,goal);expect(Date.now()-start).toBeLessThan(20000);await replay(request,game,goal,w,cat);expect(['found','incomplete']).toContain(w.status);if(w.status==='incomplete')expect(['search_limit','scope_limited','no_route_in_model']).toContain(w.reason);const impossible:Goal={...goal,wanted:nonnative.slice(0,8)};const capped=await plan(request,game,impossible);await replay(request,game,impossible,capped,cat);expect(capped.status).toBe('not_found');expect(capped.reason).toBe('native_capacity')}
})

test('guide-backed learned donor and fixed special routes replay with explicit training',async({request})=>{
  test.setTimeout(120000)
  for(const game of ['p5r','p5'] as Edition[]){
    const goal:Goal={target:'Neko Shogun',wanted:['Dekaja'],owned:['Kodama','Sudama','Anzu'],mode:'progression'}
    const w=await plan(request,game,goal);expect(w.status).toBe('found');await replay(request,game,goal,w);const root=w.nodes.find(n=>n.id===w.final_id)!;expect(root.recipe?.kind).toBe('special');expect(sorted(root.recipe!.ingredients)).toEqual(sorted(goal.owned!));expect(root.transfers.map(t=>t.skill)).toContain('Dekaja');expect(w.nodes.some(n=>n.persona==='Anzu'&&n.level>=28&&n.native.some(s=>s.skill==='Dekaja'&&s.learned_at===28))).toBe(true)
  }
  const reloadGoal:Goal={target:'Titania',wanted:['Matarukaja'],owned:[],mode:'progression'},reload=await plan(request,'p3r',reloadGoal);expect(reload.status).toBe('found');await replay(request,'p3r',reloadGoal,reload)
  for(const game of ['p4g','p4'] as Edition[]){
    const goal:Goal={target:'Black Frost',wanted:['Auto-Sukukaja'],owned:['Anzu','Jack Frost','Pyro Jack','King Frost','Pixie','Ghoul'],mode:'progression'}
    const w=await plan(request,game,goal);expect(w.status).toBe('found');await replay(request,game,goal,w);const root=w.nodes.find(n=>n.id===w.final_id)!;expect(root.recipe?.kind).toBe('special');expect(root.transfers.map(t=>t.skill)).toContain('Auto-Sukukaja');expect(w.operations).toBeGreaterThanOrEqual(2)
    // The independently documented plan uses Anzu's Lv20 skill, passed via Jack Frost.
    // Alternate valid donor chains may be selected later, but no direct target ingredient
    // is a native Auto-Sukukaja donor, so at least two transfers remain necessary.
    expect(w.nodes.filter(n=>n.transfers.some(t=>t.skill==='Auto-Sukukaja')).length).toBeGreaterThanOrEqual(2)
  }
})

type Locale='en'|'ru'|'ja'|'ko'
const dictionaries:Record<Locale,Messages>={en,ru,ja,ko}
const autonym={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const region=(page:Page)=>page.locator('.build-route')
const result=(page:Page)=>page.locator('[data-build-route-status]')
const action=(page:Page,locale:Locale='en')=>region(page).getByRole('button',{name:dictionaries[locale]['buildRoute.action'],exact:true})
const esc=(x:string)=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
async function choose(page:Page,skill:string,locale:Locale='en'){
  const search=page.getByRole('searchbox',{name:dictionaries[locale]['build.searchSkills']});await search.fill(skill)
  const item=page.locator('.choose-skill').and(page.getByRole('button',{name:new RegExp('^'+esc(skill)+'(?:\\s|$)')}))
  await expect(item).toBeVisible();if(await item.getAttribute('aria-pressed')!=='true')await item.click()
}
async function setWanted(page:Page,wanted:string[]){
  const removes=page.locator('.planner > section:first-child .loadout .square')
  while(await removes.count())await removes.first().click()
  for(const s of wanted)await choose(page,s)
  await expect(action(page)).toBeEnabled()
}
async function openBuild(page:Page,game:Edition,target:string,wanted:string[]){
  await page.goto('/#/'+game+'/build/'+encodeURIComponent(target));await expect(region(page)).toBeVisible();await expect(page.locator('.choose-skill').first()).toBeVisible();await setWanted(page,wanted)
}
async function solveUI(page:Page,game:Edition,goal:Goal,locale:Locale='en'){
  const pending=page.waitForResponse(r=>r.url().endsWith(base(game)+'/optimize-build')&&r.request().method()==='POST')
  await action(page,locale).click();const response=await pending;expect(response.status()).toBe(200)
  const body=response.request().postDataJSON();expect(body).toMatchObject({target:goal.target,wanted:goal.wanted,owned:goal.owned??[],mode:goal.mode??'progression'})
  const w:Witness=await response.json();await expect(result(page)).toHaveAttribute('data-build-route-status',w.status)
  const visibleNodes=result(page).locator('[data-build-route-node]');await expect(visibleNodes).toHaveCount(w.nodes.length)
  expect(await visibleNodes.evaluateAll(rows=>rows.map(x=>Number(x.getAttribute('data-build-route-node'))))).toEqual(w.nodes.map(n=>n.id))
  await replay(page.request,game,goal,w);return w
}
async function changeLocale(page:Page,from:Locale,to:Locale){
  await button(page,dictionaries[from]['common.language']).click()
  await page.getByRole('dialog',{name:dictionaries[from]['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+autonym[to]+'(?:\\s+'+to.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',to)
}
async function assertNoOverflow(page:Page){expect(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth)).toBeLessThanOrEqual(1)}

test('Build Planner renders a real donor occurrence route, inventory species-only, and all four locale labels on phone',async({page},info)=>{
  test.setTimeout(120000)
  await page.setViewportSize({width:1440,height:900});await openBuild(page,'p5r','Incubus',['Eiha'])
  const goal:Goal={target:'Incubus',wanted:['Eiha'],owned:[],mode:'progression'}
  const first=await solveUI(page,'p5r',goal);expect(first.status).toBe('found');expect(first.operations).toBeGreaterThanOrEqual(2)
  await expect(result(page)).toContainText('Eiha');await expect(result(page)).toContainText(en['buildRoute.eligible']);await expect(result(page)).toContainText(en['buildRoute.transfers'])
  await result(page).getByText(en['buildRoute.scope'],{exact:true}).click();await expect(result(page)).toContainText(en['buildRoute.assumptionSpecies']);await expect(result(page).getByRole('link').first()).toBeVisible()
  await page.screenshot({path:info.outputPath('skill-route-royal-desktop.png'),fullPage:true})
  // Marking the target species available cannot create Eiha out of thin air.
  await region(page).getByRole('button',{name:/^Available \(\d+\)$/}).click();const modal=page.getByRole('dialog',{name:'Available ingredients'});await modal.getByRole('searchbox',{name:'Find ingredients'}).fill('Incubus');await modal.getByRole('checkbox',{name:/^Incubus\b/}).check();await modal.getByRole('button',{name:'Use selection (1)',exact:true}).click();await expect(result(page)).toHaveCount(0)
  const second=await solveUI(page,'p5r',{...goal,owned:['Incubus']});expect(second.status).toBe('found');expect(second.operations).toBeGreaterThan(0)
  await page.setViewportSize({width:390,height:844});await assertNoOverflow(page)
  let previous:Locale='en';for(const locale of ['ru','ja','ko'] as Locale[]){await changeLocale(page,previous,locale);previous=locale;await expect(result(page)).toHaveAttribute('data-build-route-status','found');await expect(result(page)).toContainText(dictionaries[locale]['buildRoute.found']);await expect(result(page)).toContainText('Eiha');await assertNoOverflow(page);await page.screenshot({path:info.outputPath('skill-route-'+locale+'-phone.png'),fullPage:true})}
  await expect(result(page)).toContainText(ko['buildRoute.personaOnlyHint']);await result(page).getByRole('button',{name:ko['buildRoute.personaOnlyTree'],exact:true}).click();await expect(page).toHaveURL(/#\/p5r\/tree\/Incubus/)
})

test('PS2 incomplete under strict policy is not impossible; deliberate classic shows random-eligibility and verified route',async({page},info)=>{
  test.setTimeout(90000);await page.setViewportSize({width:390,height:844});await openBuild(page,'p4','Pixie',['Dia'])
  const goal:Goal={target:'Pixie',wanted:['Dia'],owned:[],mode:'progression'}
  const w=await solveUI(page,'p4',goal);expect(w.status).toBe('incomplete');await expect(result(page)).toContainText(en['buildRoute.incomplete']);await expect(result(page)).toContainText(en['buildRoute.unmet']);await expect(result(page).locator('[data-build-route-node]')).toHaveCount(0);await assertNoOverflow(page)
  await page.screenshot({path:info.outputPath('skill-route-incomplete-phone.png'),fullPage:true})
  // Switch languages while retaining exact incomplete result, then back to EN.
  let previous:Locale='en';for(const locale of ['ru','ja','ko','en'] as Locale[]){await changeLocale(page,previous,locale);previous=locale;await expect(result(page)).toContainText(dictionaries[locale]['buildRoute.incomplete']);await expect(result(page)).toContainText('Dia');await assertNoOverflow(page)}
  await region(page).getByRole('combobox',{name:en['buildRoute.policy']}).selectOption('classic');await expect(result(page)).toHaveCount(0)
  const classic=await solveUI(page,'p4',{...goal,mode:'classic'});expect(classic.status).toBe('found');await expect(result(page)).toContainText(en['buildRoute.randomized']);await expect(result(page)).toContainText(en['buildRoute.basis']);await assertNoOverflow(page)
  await page.screenshot({path:info.outputPath('skill-route-ps2-classic-phone.png'),fullPage:true})
})

test('dense eight-skill loadout UI shows actual found certificate or explicit bounded search, never false complete',async({page},info)=>{
  test.setTimeout(90000);await page.setViewportSize({width:390,height:844})
  const wanted=['Ziodyne','Deathbound','High Counter','Absorb Elec','Absorb Fire','Absorb Ice','Absorb Physical','Absorb Wind'];const six=['Ziodyne','Arms Master','Absorb Fire','Absorb Ice','Absorb Physical','Absorb Wind'];await openBuild(page,'p4g','Thor',six)
  await region(page).getByRole('combobox',{name:en['buildRoute.policy']}).selectOption('classic')
  const sixRoute=await solveUI(page,'p4g',{target:'Thor',wanted:six,owned:[],mode:'classic'});expect(sixRoute.status).toBe('found');expect(sixRoute.achieved).toEqual(six);await assertNoOverflow(page);await page.screenshot({path:info.outputPath('skill-route-thor-six-found-phone.png'),fullPage:true});const list=result(page).locator('.build-route-steps');const end=result(page).locator('[data-build-route-node]').last();await end.scrollIntoViewIfNeeded();const finalHeader=end.locator('header');await finalHeader.scrollIntoViewIfNeeded();await expect(finalHeader).toBeInViewport();expect(await list.evaluate(el=>el.scrollHeight>el.clientHeight&&el.scrollTop>0)).toBe(true);await page.screenshot({path:info.outputPath('skill-route-thor-final-step-phone.png'),fullPage:false});await setWanted(page,wanted);await expect(result(page)).toHaveCount(0);const w=await solveUI(page,'p4g',{target:'Thor',wanted,owned:[],mode:'classic'});expect(['found','incomplete']).toContain(w.status)
  if(w.status==='incomplete'){await expect(result(page)).toContainText(en['buildRoute.incomplete']);await expect(result(page)).toContainText(en['buildRoute.unmet']);for(const skill of wanted)await expect(result(page)).toContainText(skill)}
  else expect(w.achieved).toEqual(wanted)
  await assertNoOverflow(page);await page.screenshot({path:info.outputPath('skill-route-thor-eight-phone.png'),fullPage:true})
})

// Delay the real server response; successful certificates are never invented.
async function holdRealRoute(page:Page,game:Edition){
  let arrived!:()=>void,release!:()=>void;const seen=new Promise<void>(r=>arrived=r),gate=new Promise<void>(r=>release=r)
  const pattern='**'+base(game)+'/optimize-build';await page.route(pattern,async route=>{try{const real=await route.fetch();arrived();await gate;await route.fulfill({response:real})}catch{arrived()}})
  return {seen,release,clear:async()=>{release();await page.unroute(pattern)}}
}

test('late real results cannot survive cancelled or edited loadout, restored key, mode or target',async({page})=>{
  test.setTimeout(120000);await openBuild(page,'p5r','Incubus',['Eiha'])
  let held=await holdRealRoute(page,'p5r');await action(page).click();await held.seen;await expect(region(page).getByRole('button',{name:'Cancel',exact:true})).toBeVisible();await button(page,'Cancel').click();await held.clear();await expect(region(page)).toContainText(en['buildRoute.cancelled']);await expect(result(page)).toHaveCount(0);await expect(action(page)).toBeEnabled()
  held=await holdRealRoute(page,'p5r');await action(page).click();await held.seen;await page.locator('.planner > section:first-child .loadout .square').first().click();await expect(result(page)).toHaveCount(0);await expect(action(page)).toBeDisabled();await choose(page,'Eiha');await held.clear();await expect(action(page)).toBeEnabled();await expect(result(page)).toHaveCount(0)
  held=await holdRealRoute(page,'p5r');await action(page).click();await held.seen;const policy=region(page).getByRole('combobox',{name:en['buildRoute.policy']});await policy.selectOption('classic');await policy.selectOption('progression');await held.clear();await expect(action(page)).toBeEnabled();await expect(result(page)).toHaveCount(0)
  held=await holdRealRoute(page,'p5r');await action(page).click();await held.seen;await page.goto('/#/p5/build/Kelpie');await expect(region(page)).toBeVisible();await held.clear();await expect(result(page)).toHaveCount(0);await expect(page.locator('.app')).toHaveAttribute('data-game','p5')
  await setWanted(page,['Agi']);const fresh=await solveUI(page,'p5',{target:'Kelpie',wanted:['Agi'],owned:[],mode:'progression'});expect(fresh.status).toBe('found')
})

test('a malformed certificate fails closed, retry gets actual witness; saved build persists only skills',async({page})=>{
  test.setTimeout(120000);await openBuild(page,'p5r','Incubus',['Eiha'])
  const pattern='**'+base('p5r')+'/optimize-build';await page.route(pattern,async route=>{const real=await route.fetch();const body=await real.json();expect(body.status).toBe('found');body.final_id=99999;await route.fulfill({response:real,json:body})})
  await action(page).click();await expect(region(page).getByRole('button',{name:'Retry',exact:true})).toBeVisible();await expect(result(page)).toHaveCount(0);await page.unroute(pattern)
  const pending=page.waitForResponse(r=>r.url().endsWith(base('p5r')+'/optimize-build')&&r.request().method()==='POST');await region(page).getByRole('button',{name:'Retry',exact:true}).click();const r=await pending;const w:Witness=await r.json();expect(w.status).toBe('found');await replay(page.request,'p5r',{target:'Incubus',wanted:['Eiha'],owned:[],mode:'progression'},w);await expect(result(page)).toHaveAttribute('data-build-route-status','found')
  await button(page,'Sign in').click();let modal=page.getByRole('dialog');await modal.getByRole('button',{name:'Create account',exact:true}).click();const id=randomUUID();await modal.getByLabel('Display name').fill('Route QA');await modal.getByLabel('Email').fill(id+'@example.com');await modal.getByLabel('Password').fill('Test-only-'+id);const register=page.waitForResponse(x=>x.url().endsWith('/api/auth/register')&&x.request().method()==='POST');await modal.locator('button.primary').click();expect((await register).status()).toBe(201)
  await expect(page.locator('.choose-skill').first()).toBeVisible();await setWanted(page,['Eiha']);await expect(button(page,'Save build')).toBeEnabled();await page.getByLabel('Build name').fill('Skill route QA saved');await button(page,'Save build').click();await expect(button(page,'Update build')).toBeVisible()
  const records=await(await page.request.get('/api/records')).json();const saved=records.find((x:{title:string})=>x.title==='Skill route QA saved');expect(saved.payload).toEqual({skills:['Eiha']});expect(saved.game).toBe('p5r');expect(saved.entity).toBe('Incubus')
  await page.reload();await expect(button(page,'Update build')).toBeVisible();await expect(page.locator('.planner > section:first-child .loadout')).toContainText('Eiha');await expect(result(page)).toHaveCount(0)
  const reopened=await solveUI(page,'p5r',{target:'Incubus',wanted:['Eiha'],owned:[],mode:'progression'});expect(reopened.status).toBe('found')
})
