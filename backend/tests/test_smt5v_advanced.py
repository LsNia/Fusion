"""Private authorized Vengeance snapshot tests; no bulk game data in public fixtures."""
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import hashlib,json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app import catalog,security
from app.db import Base,get_db,make_engine
from app.main import app
from app.seed import seed,check_snapshot
from app.fusion_smt5v import SMT5VFusion

DATA=Path(__file__).resolve().parents[1]/'data'/'smt5v.json'
PATH='/api/games/smt5v/advanced'
ORIGIN='https://compendium.example'
STATE=dict(protagonist_level=99,unlocked=[],dlc_enabled=[],skill_slots=8)

@pytest.fixture(scope='module')
def data():
    if not DATA.is_file():pytest.skip('Authorized Vengeance snapshot not mounted.')
    raw=DATA.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='2da28d571979d6d014b2e24b89733668390726ca9f247ead3e6749fcf84cb54a'
    return json.loads(raw)

@pytest.fixture(scope='module')
def engine(data):
    check_snapshot(data,'smt5v')
    return SMT5VFusion(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})

@pytest.fixture()
def client(monkeypatch,data):
    e=make_engine('sqlite://');Base.metadata.create_all(e);sessions=sessionmaker(bind=e,expire_on_commit=False)
    def db():
        with sessions() as session:yield session
    monkeypatch.setitem(app.dependency_overrides,get_db,db)
    monkeypatch.setattr(security,'ALLOWED_ORIGINS',{ORIGIN});monkeypatch.setattr(security,'limiter',security.RateLimiter());catalog._published.cache_clear()
    with sessions.begin() as s:seed(s,edition='smt5v')
    try:
        with TestClient(app,base_url=ORIGIN,headers={'X-Velvet':'1','Origin':ORIGIN}) as c:yield c
    finally:catalog._published.cache_clear();e.dispose()

def call(c,path,body):
    r=c.post(PATH+path,json=body);assert r.status_code==200,(r.status_code,r.text);assert 'no-store' in r.headers['Cache-Control'];return r.json()

def test_profile(engine,data):
    assert len(data['entities'])==275 and len(data['skills'])==614 and len(data['specials'])==62
    assert len(engine.essences)==296
    assert all(r['name_ja'] and r['smt5v']['innate'] for r in data['entities'])
    assert all('FMT' not in r['effect'] and '$' not in r['effect'] for r in data['skills'])
    assert engine.by_name['Marici']['level']==78
    assert 'Guardian of Light' in engine.requirements('Marici')['condition']
    assert engine.by_name['Lucifer']['level']==99
    assert len(engine.accident_only)==3
    for r in data['entities']:
        assert not engine.skills[r['smt5v']['innate']]['transferable']
        assert all(not engine.skills[x['skill']]['transferable'] for x in r['smt5v']['magatsuhi'])
        assert not any(engine.skills[n]['smt5v']['innate'] or engine.skills[n]['smt5v']['magatsuhi'] for n in r['skills'])

@pytest.mark.parametrize('section',['entities','skills','specials','rules'])
def test_tampering_rejected(data,section):
    d=deepcopy(data)
    if section=='entities':d[section][0]['stats'][0]+=1
    elif section=='skills':d[section][0]['transferable']=not d[section][0]['transferable']
    elif section=='specials':d[section][0]['ingredients'].reverse()
    else:d[section]['metadata']['max_ingredients']=3
    with pytest.raises(ValueError):check_snapshot(d,'smt5v')
    with pytest.raises(ValueError):check_snapshot(data,'smt5')

def test_forward_special_and_reverse(engine):
    assert engine.match(['Pixie','Slime'],STATE)['result']=='Neko Shogun'
    assert engine.match(['Slime','Pixie'],STATE)['result']=='Neko Shogun'
    assert engine.match(['Pixie','Slime'],dict(STATE,protagonist_level=4))['status']=='blocked'
    assert engine.match(['Pixie','Slime'],dict(STATE,protagonist_level=4,rank_violation=True))['status']=='available'
    assert engine.match(['Pixie','Angel'],STATE,'ordinary')['status']=='unverified'
    assert engine.match(['Pixie','Angel'],STATE,'special')['result']=='High Pixie'
    assert engine.match(['Pixie','Slime'],{})['status']=='conditional'
    rs=engine.recipe_page_state('Neko Shogun',STATE,route_mode='progression',lineage=['Neko Shogun'])
    assert any(set(r['ingredients'])=={'Pixie','Slime'} for r in rs['recipes'])
    assert all(engine.by_name[n]['level']<5 for r in rs['recipes'] for n in r['ingredients'])
    assert not engine.recipe_page_state('Amabie',STATE)['recipes']

def test_route_gates_and_levels(engine):
    items=['Dormarth','Anzu','Macabre']
    assert engine.match(items,dict(STATE,canon='creation',unlocked=['Glasya-Labolas']),'special')['status']=='blocked'
    assert engine.match(items,dict(STATE,canon='vengeance',unlocked=['Glasya-Labolas']),'special')['status']=='available'
    assert engine.match(items,dict(STATE,canon='creation',new_game_plus=True,unlocked=['Glasya-Labolas']),'special')['status']=='available'
    assert engine.match(['Metatron','Beelzebub'],dict(STATE,unlocked=['Lucifer']),'special')['status']=='blocked'
    assert engine.match(['Metatron','Beelzebub'],dict(STATE,unlocked=['Lucifer'],new_game_plus=True,godborn=True),'special')['status']=='available'
    assert engine.match(['Pixie','Slime'],dict(STATE,protagonist_level=150,level_cap_150=True))['status']=='available'
    with pytest.raises(ValueError):engine.match(['Pixie','Slime'],dict(STATE,protagonist_level=150))
    with pytest.raises(ValueError):engine.match(['Pixie','Slime'],dict(STATE,godborn=True))

def test_full_reverse_replay(engine):
    state=dict(STATE,unlocked=list(engine.by_name),dlc_enabled=['Dagda','Konohana Sakuya'],new_game_plus=True,godborn=True,level_cap_150=True,protagonist_level=150)
    index,_=engine._state_index(state,[])
    assert sum(map(len,index.values()))==30624
    for target,recipes in index.items():
        for r in recipes:
            assert r.result==target and target not in r.ingredients
            assert engine.match(r.ingredients,state,'special' if r.kind=='special' else 'ordinary')['result']==target
    for target in ['Neko Shogun','High Pixie','Marici','Alice','Lucifer','Satan','Amabie']:
        out=engine.plan(target,state,[],'progression')
        for r in out['steps']:
            assert r['status']=='available'
            assert all(engine.by_name[n]['level']<engine.by_name[r['result']]['level'] for n in r['ingredients'])

def test_inheritance_and_build(engine):
    donors=[dict(name='Pixie',level=2,skills=['Dia','Patra']),dict(name='Slime',level=1,skills=['Lunge'])]
    desired=['Dia','Rakunda','Lunge','Patra']
    result=engine.inheritance(donors,STATE,desired_skills=desired)
    assert result['status']=='available' and result['retained_skills']==desired
    assert engine.inheritance(donors,STATE,desired_skills=['Lunge'])['status']=='blocked'
    assert engine.inheritance(donors,dict(STATE,inheritance_violation=True),desired_skills=['Lunge'])['retained_skills']==['Lunge']
    assert engine.inheritance(donors,dict(STATE,unforgotten_memories=True),desired_skills=desired)['status']=='conditional'
    assert engine.plan_build('Neko Shogun',['Lunge'],dict(STATE,unforgotten_memories=True),donors)['status']=='incomplete'
    result=engine.plan_build('Neko Shogun',['Lunge'],STATE,donors)
    assert result['status']=='found' and not result['missing']
    assert result['steps'][-1]['result']=='Neko Shogun'
    with pytest.raises(ValueError):engine.inheritance([dict(donors[0],skills=[engine.by_name['Pixie']['smt5v']['innate']]),donors[1]],STATE)

def test_essence_and_potential(engine):
    s=dict(STATE,essence_arts=0,divine_amalgamation=True)
    assert engine.essence('Pixie','Nahobino',[],['Dia'],'skills',s,True)['status']=='available'
    assert engine.essence('Pixie','Nahobino',[],['Zan'],'skills',s,True)['status']=='blocked'
    assert engine.essence('Pixie','Nahobino',[],['Zan'],'skills',dict(s,essence_arts=1),True)['status']=='available'
    assert engine.essence('Pixie','Nahobino',[],['Rakukaja'],'skills',dict(s,essence_arts=2),True)['status']=='available'
    assert engine.essence('Pixie','Nahobino',[],[],'affinity',s,True)['elems']==['-','-','-','-','rs','-','wk']
    assert engine.essence('Pixie','Slime',[],[],'affinity',s,True)['status']=='blocked'
    assert engine.essence('Demi-fiend','Nahobino',[],['Gaea Rage'],'skills',s,True)['status']=='available'
    assert engine.essence('Demi-fiend','Slime',[],['Gaea Rage'],'skills',s,True)['status']=='blocked'
    assert engine.essence('Kelpie','Nahobino',[],['Inspiring Leader'],'skills',s,True)['status']=='blocked'
    assert engine.potential('Pixie','healing',None,9)['result']==5
    assert engine.potential('Pixie','healing',None,9)['applied']==4
    assert engine.potential('Pixie','phys',None,1)['status']=='blocked'

def test_real_http(client):
    assert call(client,'/fuse',dict(ingredients=['Pixie','Slime'],state=STATE))['result']=='Neko Shogun'
    assert call(client,'/fuse',dict(ingredients=['Pixie','Angel'],mode='special',state=STATE))['result']=='High Pixie'
    assert call(client,'/recipes',dict(target='Neko Shogun',state=STATE,mode='progression'))['total']>0
    assert call(client,'/plan',dict(target='Neko Shogun',state=STATE,owned=['Pixie','Slime'],mode='progression'))['status']=='found'
    assert call(client,'/essence',dict(essence='Pixie',target='Nahobino',state=dict(STATE,essence_arts=0),essence_owned=True,desired_skills=['Dia']))['status']=='available'
    assert call(client,'/potential',dict(target='Pixie',element='healing',sutras=9))['result']==5
    assert client.get(PATH+'/essences').status_code==200
    assert client.get(PATH+'/miracles').status_code==200
    assert client.post(PATH+'/fuse',json=dict(ingredients=['Pixie','Slime'],state=dict(STATE,protagonist_level=151))).status_code==422
    assert client.post(PATH+'/fuse',json=dict(ingredients=['Pixie','Slime'],state=dict(STATE,canon='wrong'))).status_code==422
    assert client.post(PATH+'/fuse',json=dict(ingredients=['Pixie','Pixie'],state=STATE)).status_code==422
