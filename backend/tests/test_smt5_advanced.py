"""Original Switch V edition; authorized snapshot and isolated HTTP tests."""
from copy import deepcopy
import hashlib,json
from pathlib import Path
from collections import Counter
import pytest
from app import catalog,security
from app.db import Base,get_db,make_engine
from app.main import app
from app.seed import seed,check_snapshot
from app.fusion_smt5 import SMT5Fusion
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

DATA=Path(__file__).resolve().parents[1]/'data'/'smt5.json'
PATH='/api/games/smt5/advanced'
ORIGIN='https://compendium.example'
STATE=dict(protagonist_level=30,rank_violation=False,inheritance_violation=False,new_game_plus=False,unlocked=[],dlc_enabled=[],skill_slots=4,essence_arts=0,divine_amalgamation=False,warrior_conception=False)
DONORS=[dict(name='Pixie',level=2,skills=['Dia','Patra']),dict(name='Angel',level=10,skills=['Hama','Humble Blessing'])]

@pytest.fixture(scope='module')
def data():
    if not DATA.is_file():pytest.skip('Authorized original V snapshot not mounted.')
    raw=DATA.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='c6f15242e1bd769cce49640d191b0d3f208c3fe9c87c75500759c5212b313140'
    return json.loads(raw)

@pytest.fixture(scope='module')
def engine(data):
    check_snapshot(data,'smt5')
    return SMT5Fusion(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})

@pytest.fixture
def client(monkeypatch,data):
    db=make_engine('sqlite://');Base.metadata.create_all(db)
    sessions=sessionmaker(bind=db,expire_on_commit=False)
    def get_test_db():
        with sessions() as session:yield session
    monkeypatch.setitem(app.dependency_overrides,get_db,get_test_db)
    monkeypatch.setattr(security,'ALLOWED_ORIGINS',{ORIGIN})
    monkeypatch.setattr(security,'limiter',security.RateLimiter());catalog._published.cache_clear()
    with sessions.begin() as s:seed(s,edition='smt5')
    try:
        with TestClient(app,base_url=ORIGIN,headers={'X-Velvet':'1','Origin':ORIGIN}) as c:yield c
    finally:
        catalog._published.cache_clear();db.dispose()

def call(c,route,body=None):
    r=c.get(PATH+route) if body is None else c.post(PATH+route,json=body)
    assert r.status_code==200,(r.status_code,r.text)
    assert 'no-store' in r.headers['Cache-Control']
    return r.json()

def test_snapshot_identity(data,engine):
    assert (len(data['entities']),len(data['skills']),len(data['specials']))==(229,337,46)
    assert sum(len(x['skills']) for x in data['entities'])==1304
    assert len(engine.essences)==241 and len([n for n in engine.essences if n.startswith('Aogami Type-')])==11
    assert sum('name_ja' in x for x in data['entities'])==212
    assert data['rules']['guide_check']==dict(matched=365,conflicts=5,fixed_matched=31,fixed_conflicts=0)
    assert not {'Demi-fiend','Tao'}&engine.by_name.keys()
    assert all(not x['arcana'] in {'Proto','Panagia','King'} and 'innate' not in x['smt5'] for x in data['entities'])
    assert all('FMT' not in x['effect'] and '$' not in x['effect'] for x in data['skills'])
    p=engine.by_name['Pixie'];assert p['stats']==[2,4,7,8,6] and p['smt5']['hp']==32 and p['smt5']['mp']==82

@pytest.mark.parametrize('section',['entities','skills','specials','rules'])
def test_tampering_fails(data,section):
    d=deepcopy(data)
    if section=='entities':d[section][0]['stats'][0]+=1
    elif section=='skills':d[section][0]['transferable']=not d[section][0]['transferable']
    elif section=='specials':d[section][0]['ingredients'].reverse()
    else:d[section]['metadata']['max_ingredients']=3
    with pytest.raises(ValueError):check_snapshot(d,'smt5')
    with pytest.raises(ValueError):check_snapshot(data,'smt5v')

@pytest.mark.parametrize('ingredients,mode,target',[(['Pixie','Mandrake'],'ordinary','Angel'),(['Pixie','Angel'],'special','High Pixie'),(['Pixie','Jack Frost'],'ordinary','Aeros'),(['Titania','Aquans'],'ordinary','Pixie'),(['Black Ooze','Aquans'],'ordinary','Slime'),(['Cerberus','Aeros'],'ordinary','Cait Sith')])
def test_examples(engine,ingredients,mode,target):
    r=engine.match(ingredients,dict(STATE,protagonist_level=99),mode)
    assert r['status']=='available' and r['result']==target
    assert engine.match(list(reversed(ingredients)),dict(STATE,protagonist_level=99),mode)['result']==target

def test_gate_contexts(data,engine):
    assert engine.match(['Pixie','Mandrake'],{})['status']=='conditional'
    assert engine.match(['Pixie','Mandrake'],dict(STATE,protagonist_level=2))['status']=='blocked'
    assert engine.match(['Pixie','Mandrake'],dict(STATE,protagonist_level=2,rank_violation=True))['status']=='available'
    assert engine.match(['Pixie','Angel'],STATE)['status']=='unverified'
    assert engine.match(['Aquans','Aeros'],STATE)['status']=='not_found'
    for a,b,*_ in data['rules']['uncertain_pairs']:
        assert engine.match([a,b],dict(STATE,rank_violation=True))['status']=='unverified'
    d=engine.special_targets['Artemis'];s=dict(STATE,protagonist_level=99)
    assert engine.match(d,s,'special')['status']=='blocked'
    assert engine.match(d,dict(s,dlc_enabled=['Artemis']),'special')['status']=='blocked'
    assert engine.match(d,dict(s,unlocked=['Artemis']),'special')['status']=='blocked'
    assert engine.match(d,dict(s,dlc_enabled=['Artemis'],unlocked=['Artemis']),'special')['status']=='available'
    assert engine.recipe_page_state('Artemis',s)['total']==0
    assert engine.recipe_page_state('Artemis',s,include_blocked=True)['recipes'][0]['status']=='blocked'
    d=engine.special_targets['Abdiel']
    assert engine.match(d,dict(s,unlocked=['Abdiel']),'special')['status']=='available'
    d=engine.special_targets['Nuwa']
    assert engine.match(d,dict(s,unlocked=['Nuwa']),'special')['status']=='blocked'
    assert engine.match(d,dict(s,unlocked=['Nuwa'],new_game_plus=True),'special')['status']=='available'
    assert engine.fuse(['Pixie','Mandrake']) is None

def test_all_index_forward_reverse(engine):
    s=dict(STATE,protagonist_level=99,new_game_plus=True,unlocked=list(engine.rules['locks']),dlc_enabled=engine.rules['dlc'])
    count=0
    for target,recipes in engine.base_index.items():
        for items,kind,_ in recipes:
            assert target not in items
            for mats in (items,tuple(reversed(items))):
                r=engine.match(mats,s,'special' if kind=='special' else 'ordinary')
                assert r['status']=='available' and r['result']==target
            count+=1
    assert count==21432

def test_tree_policy(engine):
    r=engine.recipe_page_state('Angel',STATE,route_mode='progression',lineage=['Pixie','Angel'],limit=100)
    assert all(not set(x['ingredients'])&{'Pixie','Angel'} for x in r['recipes'])
    assert all(engine.by_name[n]['level']<10 for x in r['recipes'] for n in x['ingredients'])
    with pytest.raises(ValueError):engine.recipe_page_state('Angel',STATE,lineage=['Angel','Pixie'])
    p=engine.plan('High Pixie',STATE,['Pixie','Angel'],'progression')
    assert p['status']=='found' and p['steps'][-1]['result']=='High Pixie' and not p['missing']

def test_inheritance_violation_and_build(engine):
    selected=['Dia','Zio','Sukunda','Patra']
    r=engine.inheritance(DONORS,STATE,'special',selected)
    assert r['status']=='available' and r['capacity']==1 and r['selected']==selected and 'Humble Blessing' in r['excluded']
    assert engine.inheritance(DONORS,STATE,'special',['Patra'])['status']=='blocked'
    assert engine.inheritance(DONORS,dict(STATE,inheritance_violation=True),'special',['Patra'])['status']=='available'
    assert engine.inheritance(DONORS,STATE,'special',['Dia','Zio','Sukunda','Humble Blessing'])['status']=='blocked'
    assert engine.inheritance(DONORS,dict(STATE,unforgotten_memories=True),'special',selected)['status']=='conditional'
    assert engine.inheritance([dict(name='Pixie'),dict(name='Angel')],STATE,'special',selected)['status']=='conditional'
    with pytest.raises(ValueError):engine.inheritance([dict(DONORS[0],skills=['Humble Blessing']),DONORS[1]],STATE,'special',selected)
    p=engine.plan_build('High Pixie',['Patra'],STATE,DONORS)
    assert p['status']=='found' and p['steps'][-1]['action']=='fusion'
    p=engine.plan_build('High Pixie',['Patra','Hama','Dia','Zanma'],dict(STATE,inheritance_violation=True),DONORS)
    assert p['status']=='found' and p['steps'][-1]['action']=='train' and p['steps'][-1]['level']==20
    assert set(p['steps'][-1]['skills'])=={'Patra','Hama','Dia','Zanma'}
    assert engine.plan_build('High Pixie',['Patra'],dict(STATE,unforgotten_memories=True),DONORS)['status']=='incomplete'

def test_essence_and_potential(engine):
    e=engine.essence
    r=e('Pixie','Nahobino',['Agi'],['Agi','Dia'],'skills',STATE,True)
    assert r['status']=='available' and r['consumed']==1 and 'Zan' in r['art_locked']
    assert e('Pixie','Nahobino',[],['Zan'],'skills',STATE,True)['status']=='blocked'
    assert e('Pixie','Nahobino',[],['Zan'],'skills',dict(STATE,essence_arts=1),True)['status']=='available'
    assert e('Pixie','Nahobino',[],['Dia'],'skills',STATE,None)['status']=='conditional'
    assert e('Pixie','Nahobino',[],['Dia'],'skills',STATE,False)['status']=='blocked'
    assert e('Pixie','Nahobino',[],[],'affinity',STATE,True)['status']=='blocked'
    assert e('Pixie','Pixie',[],[],'affinity',dict(STATE,divine_amalgamation=True),True)['status']=='blocked'
    r=e('Pixie','Nahobino',[],[],'affinity',dict(STATE,divine_amalgamation=True),True)
    assert r['status']=='available' and r['elems']==engine.by_name['Pixie']['elems']
    assert e('Aogami Type-1','Nahobino',[],['Aramasa'],'skills',STATE,True)['status']=='available'
    assert e('Aogami Type-1','Angel',[],['Aramasa'],'skills',STATE,True)['status']=='blocked'
    r=e('Demi-fiend','Nahobino',[],['Gaea Rage','Deadly Fury','Javelin Rain','Chaotic Will'],'skills',STATE,True)
    assert r['status']=='available' and len(r['selected'])==4
    assert e('Demi-fiend','Angel',[],['Gaea Rage'],'skills',STATE,True)['status']=='blocked'
    r=engine.potential('Pixie','healing',1,10)
    assert r['status']=='available' and r['result']==5 and r['applied']==4 and r['remaining']==6
    assert engine.potential('Pixie','phys',0,1)['status']=='blocked'
    assert engine.potential('Pixie','force',None,1)['status']=='conditional'
    with pytest.raises(ValueError):engine.potential('Pixie','healing',6,1)

def test_actual_http(client):
    c=client
    cat=c.get('/api/games/smt5/catalog');assert cat.status_code==200,cat.text
    data=cat.json();assert len(data['entities'])==229 and data['metadata']['smt5_advanced']=='stateful_v1'
    assert call(c,'/fuse',dict(ingredients=['Pixie','Mandrake'],state=STATE))['result']=='Angel'
    assert call(c,'/recipes',dict(target='High Pixie',state=STATE,mode='progression',lineage=['High Pixie'],limit=1))['recipes'][0]['ingredients']==['Pixie','Angel']
    assert call(c,'/plan',dict(target='High Pixie',state=STATE,owned=['Pixie','Angel']))['status']=='found'
    assert call(c,'/inheritance',dict(ingredients=DONORS,state=STATE,mode='special',desired_skills=['Dia','Zio','Sukunda','Patra']))['status']=='available'
    assert call(c,'/plan-build',dict(target='High Pixie',skills=['Patra'],state=STATE,owned=DONORS))['status']=='found'
    assert call(c,'/requirements?target=High%20Pixie')['special']==['Pixie','Angel']
    assert call(c,'/skill-options?target=High%20Pixie')['possible']
    assert len(call(c,'/essences')['essences'])==241
    assert call(c,'/essence',dict(essence='Aogami Type-1',target='Nahobino',current_skills=[],desired_skills=['Aramasa'],state=STATE,essence_owned=True))['status']=='available'
    assert call(c,'/miracles')['miracles']
    assert call(c,'/talismans')['talismans']
    assert call(c,'/potential',dict(target='Pixie',element='healing',current=1,sutras=7))['result']==5
    assert c.post('/api/games/smt5/fuse',json={'ingredients':['Pixie','Mandrake']}).status_code==422
    for body in [dict(ingredients=['Pixie','Pixie'],state=STATE),dict(ingredients=['Pixie','Mandrake'],state=dict(STATE,protagonist_level=150)),dict(ingredients=['Pixie','Mandrake'],state=dict(STATE,dlc_enabled=['Pixie'])),dict(ingredients=['Pixie','Aogami Type-1'],state=STATE)]:
        assert c.post(PATH+'/fuse',json=body).status_code==422
    assert c.post(PATH+'/fuse',json=dict(ingredients=['Pixie','Mandrake'],state=STATE),headers={'Origin':'https://evil.invalid'}).status_code==403
