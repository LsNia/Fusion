"""SMT IV Apocalypse private-snapshot and isolated HTTP regression checks."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app import catalog,security
from app.db import Base,get_db,make_engine
from app.main import app
from app.seed import seed,check_snapshot
from app.fusion_smt4a import SMT4AFusion
from app.smt4a_plan import bounded_optimize
from app.fusion import Recipe
from collections import defaultdict

DATA=Path(__file__).resolve().parents[1]/'data'/'smt4a.json'
ORIGIN='https://compendium.example'
PATH='/api/games/smt4a/advanced'
STATE=dict(protagonist_level=30,fusion_booster=0,new_game_plus=False,unlocked=[],dlc_enabled=[],skill_slots=4)

@pytest.fixture(scope='module')
def data():
    if not DATA.is_file():pytest.skip('Authorized Apocalypse snapshot not mounted.')
    raw=DATA.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='ed825e39f4fa8b6e7a7aa5f4d79ece66943e176855997d092f08aae35bd3c17e'
    return json.loads(raw)

@pytest.fixture(scope='module')
def engine(data):
    check_snapshot(data,'smt4a')
    return SMT4AFusion(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})

@pytest.fixture()
def client(monkeypatch,data):
    e=make_engine('sqlite://');Base.metadata.create_all(e);sessions=sessionmaker(bind=e,expire_on_commit=False)
    def db():
        with sessions() as session:yield session
    monkeypatch.setitem(app.dependency_overrides,get_db,db)
    monkeypatch.setattr(security,'ALLOWED_ORIGINS',{ORIGIN});monkeypatch.setattr(security,'limiter',security.RateLimiter());catalog._published.cache_clear()
    with sessions.begin() as s:seed(s,edition='smt4a')
    try:
        with TestClient(app,base_url=ORIGIN,headers={'X-Velvet':'1','Origin':ORIGIN}) as c:yield c
    finally:catalog._published.cache_clear();e.dispose()

def call(c,path,body):
    r=c.post(PATH+path,json=body);assert r.status_code==200,(r.status_code,r.text);assert 'no-store' in r.headers['Cache-Control'];return r.json()

def test_exact_profile_and_satan(data,engine):
    assert len(data['entities'])==413 and len(data['skills'])==316 and len(data['sources'])==78
    assert sum(map(len,engine.base_index.values()))==61489
    assert len(data['specials'])==45 and len(data['rules']['locks'])==41
    assert sum(len(x['skills']) for x in data['entities'])==1702
    assert all(x['name_ja'].strip() for x in data['entities'])
    s=engine.by_name['Satan'];assert s['level']==120 and s['smt4a']['hp']==1253 and s['smt4a']['mp']==722
    assert engine.match(['Lucifer','Merkabah'],dict(STATE,unlimited_fusion=True),'special')['status']=='blocked'
    s=engine.match(['Lucifer','Merkabah'],dict(STATE,unlimited_fusion=True,new_game_plus=True,unlocked=['Satan']),'special')
    assert s['result']=='Satan' and s['status']=='available'
    assert all('FMT' not in x['effect'] and '$' not in x['effect'] for x in data['skills'])

@pytest.mark.parametrize('section',['entities','skills','specials','rules'])
def test_mutated_snapshot_fails_closed(data,section):
    d=deepcopy(data)
    if section=='entities':d[section][0]['stats'][0]+=1
    elif section=='skills':d[section][0]['transferable']=not d[section][0]['transferable']
    elif section=='specials':d[section][0]['ingredients'].reverse()
    else:d[section]['metadata']['max_ingredients']=3
    with pytest.raises(ValueError):check_snapshot(d,'smt4a')
    with pytest.raises(ValueError):check_snapshot(data,'smt4')

@pytest.mark.parametrize('ingredients,mode,target',[(['Centaur','Sudama'],'ordinary','Pele'),(['Napaea','Kabuso'],'special','Ame no Uzume'),(['Chagrin','Aeros'],'ordinary','Porewit'),(['Napaea','Pixie'],'ordinary','Aeros'),(['Maya','Aeros'],'ordinary','Fomorian')])
def test_reference_pairs(engine,ingredients,mode,target):
    result=engine.match(ingredients,STATE,mode);assert result['status']=='available' and result['result']==target
    assert engine.match(list(reversed(ingredients)),STATE,mode)['result']==target


def test_state_and_all_conflicting_cases(engine,data):
    assert engine.match(['Centaur','Sudama'],{})['status']=='conditional'
    assert engine.match(['Centaur','Sudama'],dict(STATE,protagonist_level=3))['status']=='blocked'
    assert engine.match(['Centaur','Sudama'],dict(STATE,protagonist_level=3,fusion_booster=4))['status']=='available'
    with pytest.raises(ValueError):engine.match(['Centaur','Sudama'],dict(STATE,fusion_booster=3))
    for a,b,_ in data['rules']['uncertain_pairs']:
        r=engine.match([a,b],dict(STATE,unlimited_fusion=True));assert r['status']=='unverified' and r['result'] is None
    assert engine.match(['Napaea','Kabuso'],STATE,'ordinary')['status']=='unverified'
    assert engine.match(['Aeros','Aquans'],STATE)['status']=='not_found'
    assert engine.match(['Centaur','Sudama','Kabuso'],STATE)['status']=='not_found'
    assert engine.fuse(('Centaur','Sudama')) is None


def test_dlc_and_recipe_filter(engine):
    pair=['Sphinx','Phoenix','Sarasvati'];base=dict(STATE,protagonist_level=99)
    assert engine.match(pair,base,'special')['status']=='blocked'
    assert engine.match(pair,dict(base,dlc_enabled=['Cleopatra']),'special')['status']=='blocked'
    assert engine.match(pair,dict(base,unlocked=['Cleopatra']),'special')['status']=='blocked'
    ok=dict(base,unlocked=['Cleopatra'],dlc_enabled=['Cleopatra'])
    assert engine.match(pair,ok,'special')['status']=='available'
    assert engine.recipe_page_state('Cleopatra',base)['total']==0
    assert engine.recipe_page_state('Cleopatra',base,include_blocked=True)['recipes'][0]['status']=='blocked'
    assert engine.recipe_page_state('Cleopatra',ok)['recipes'][0]['ingredients']==pair


def test_complete_index_and_forward_reverse_replay(engine):
    s=dict(STATE,unlimited_fusion=True,new_game_plus=True,unlocked=list(engine.rules['locks']),dlc_enabled=engine.rules['dlc'])
    checked=0
    for target,recipes in engine.base_index.items():
        for ingredients,kind,_ in recipes:
            r=engine.match(ingredients,s,'special' if kind=='special' else 'ordinary')
            assert r['status']=='available' and r['result']==target and target not in ingredients
            swapped=engine.match(tuple(reversed(ingredients)),s,'special' if kind=='special' else 'ordinary')
            assert swapped['result']==target and swapped['status']=='available'
            checked+=1
    assert checked==61489


def test_progression_lineage_and_owned_exceptions(engine):
    p=engine.plan('Pele',STATE,['Centaur','Sudama'],'progression');assert p['status']=='found' and p['missing']==[] and p['steps'][-1]['result']=='Pele'
    r=engine.recipe_page_state('Pele',STATE,owned=['Centaur','Sudama'],lineage=['Pele'],route_mode='progression')
    assert r['recipes'][0]['ingredients']==['Centaur','Sudama']
    r=engine.recipe_page_state('Pele',STATE,lineage=['Centaur','Pele'],route_mode='classic')
    assert all('Centaur' not in x['ingredients'] for x in r['recipes'])
    with pytest.raises(ValueError):engine.recipe_page_state('Pele',STATE,lineage=['Pele','Centaur'],route_mode='progression')
    p=engine.recipe_page_state('Fomorian',STATE,owned=['Maya','Aeros'],lineage=['Fomorian'],route_mode='progression',limit=100)
    assert any(set(r['ingredients'])=={'Maya','Aeros'} for r in p['recipes'])
    p=engine.plan('Yoshitsune',STATE,[],mode='progression');assert p['status']=='incomplete' and not p['steps']


def test_inheritance_actual_skills_slots_and_build(engine):
    ds=[dict(name='Centaur',level=4,skills=['Bufu']),dict(name='Sudama',level=3,skills=['Zio'])]
    r=engine.inheritance(ds,STATE,desired_skills=['Bufu','Zio']);assert r['status']=='available' and r['selected']==['Bufu','Zio'] and r['capacity']==2
    r=engine.inheritance([dict(ds[0],skills=['Bufu','Needle Shot']),ds[1]],STATE,desired_skills=['Bufu','Needle Shot','Zio']);assert r['status']=='blocked'
    r=engine.inheritance([dict(ds[0],skills=['Bufu','Die For Me!']),ds[1]],STATE,desired_skills=['Die For Me!']);assert r['status']=='blocked' and 'Die For Me!' in r['excluded']
    assert engine.inheritance([dict(name='Centaur'),dict(name='Sudama')],STATE,desired_skills=['Bufu'])['status']=='conditional'
    plan=engine.plan_build('Pele',['Agi','Needle Shot','Zio'],STATE,ds)
    assert plan['status']=='found' and any(x['action']=='train' and x['result']=='Centaur' and x['level']==5 for x in plan['steps'])
    assert set(['Agi','Needle Shot','Zio'])<=set(plan['steps'][-1]['skills'])
    assert engine.plan_build('Pele',['Die For Me!'],STATE,ds)['status']=='incomplete'


def test_evolution_and_whisper(engine):
    r=engine.evolution(dict(name='Angel',level=16,skills=['Dia','Hama']),STATE,True,False);assert r['status']=='available' and r['result']=='Archangel'
    assert engine.evolution(dict(name='Angel',level=15,skills=['Dia','Hama']),STATE,True,False)['status']=='blocked'
    assert engine.evolution(dict(name='Angel',level=16,skills=['Dia','Hama']),STATE,True,True)['status']=='blocked'
    assert engine.evolution(dict(name='Incubus',level=42,skills=[]),STATE,True,False)['status']=='unverified'
    d=dict(name='Pixie',level=12,skills=['Dia','Zio','Dormina','Healing Knowhow'])
    r=engine.whisper(d,STATE,[],8,False,['Dia'],True);assert r['status']=='available' and 'Healing Knowhow' in r['excluded']
    assert engine.whisper(d,STATE,[],8,False,['Dia','Zio'],True)['status']=='blocked'
    assert engine.whisper(d,STATE,[],8,False,['Healing Knowhow'],True)['status']=='blocked'
    assert engine.whisper(d,STATE,[],8,False,['Dia'])['status']=='conditional'
    assert engine.whisper(d,STATE,['Bufu','Agi','Zan'],4,True,['Dia'],True)['status']=='blocked'


def test_bounded_exponential_expansion():
    rows={};recipes={};consumers=defaultdict(list)
    for i in range(12):
        for k in ('a','b'):
            n=f'{i}{k}';rows[n]={'level':i+1,'stats':[1]*5,'special':i!=0};recipes[n]=[]
            if i:
                x=Recipe(n,(f'{i-1}a',f'{i-1}b'),'normal');recipes[n].append(x)
                for mat in x.ingredients:consumers[mat].append(x)
    assert len(bounded_optimize(rows,recipes,consumers,'4a',set(),'progression').steps)==15
    with pytest.raises(ValueError):bounded_optimize(rows,recipes,consumers,'11a',set(),'classic')


def test_http_catalog_forward_reverse_and_build(client):
    r=client.get('/api/games/smt4a/catalog');assert r.status_code==200,r.text
    cat=r.json();assert cat['metadata']['smt4a_advanced']=='stateful_v1' and len(cat['entities'])==413
    assert next(x for x in cat['entities'] if x['name']=='Satan')['level']==120
    r=call(client,'/fuse',dict(ingredients=['Centaur','Sudama'],state=STATE));assert r['result']=='Pele'
    page=call(client,'/recipes',dict(target='Pele',state=STATE,mode='progression',lineage=['Pele'],owned=['Centaur','Sudama'],limit=1));assert page['recipes'][0]['ingredients']==['Centaur','Sudama']
    own=[dict(name='Centaur',level=4,skills=['Bufu']),dict(name='Sudama',level=3,skills=['Zio'])]
    plan=call(client,'/plan-build',dict(target='Pele',skills=['Agi','Bufu','Zio'],state=STATE,owned=own,mode='progression'));assert plan['status']=='found'
    assert call(client,'/inheritance',dict(ingredients=own,state=STATE,desired_skills=['Bufu']))['status']=='available'
    assert call(client,'/evolution',dict(demon={'name':'Angel','level':16,'skills':['Dia','Hama']},state=STATE,event_ready=True,result_owned=False))['result']=='Archangel'
    whisper=call(client,'/whisper',dict(demon={'name':'Pixie','level':12,'skills':['Dia','Zio','Dormina','Healing Knowhow']},state=STATE,protagonist_skill_slots=8,awakening=False,event_ready=True,desired_skills=['Dia']));assert whisper['status']=='available'
    assert client.get(PATH+'/requirements?target=Satan').json()['level']==120
    opt=client.get(PATH+'/skill-options?target=Pele').json();assert any(x['skill']=='Bufu' and any(v['name']=='Centaur' for v in x['donors']) for x in opt['possible'])
    # Other editions, state-free and invalid inputs must fail closed.
    assert client.get('/api/games/smt4/catalog').status_code==404
    assert client.post('/api/games/smt4a/fuse',json={'ingredients':['Centaur','Sudama']}).status_code==422
    for body in [dict(ingredients=['Centaur','Centaur'],state=STATE),dict(ingredients=['Centaur','Sudama'],state=dict(STATE,fusion_booster=3)),dict(ingredients=['Centaur','Sudama'],state=dict(STATE,protagonist_level='30')),dict(ingredients=['Centaur','not-a-demon'],state=STATE),dict(ingredients=['Centaur','Sudama'],state=dict(STATE,dlc_enabled=['Pixie']))]:
        assert client.post(PATH+'/fuse',json=body).status_code==422
