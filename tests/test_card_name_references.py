from contextlib import closing
import pytest
from fastapi.testclient import TestClient
from pokelab.api import create_app
from tcg_lab.card_db import SQLiteCards
from test_card_data import card, set_record

@pytest.fixture
def cache(tmp_path):
    store=SQLiteCards(tmp_path/'cards.sqlite3');store.put_set(set_record())
    for name,subtype,ids in [('Magma Basin','Stadium',['sm2-1','sm2-2']),('Kindler','Supporter',['sm2-3']),('Magcargo','Pokemon',['sm2-4']),('Magcargo ex','Pokemon',['sm2-5'])]:
        for printing in ids:
            raw=card(printing);raw.update(name=name,category='Pokemon' if subtype=='Pokemon' else 'Trainer',trainerType=subtype,legal={'standard':True},regulationMark='I')
            store.put(raw)
    return store

def test_standard_stadium_supporter_exact_boundaries_and_read_only(cache,tmp_path):
    client=TestClient(create_app(cache.path,state_database=tmp_path/'collection.sqlite3',deck_database=tmp_path/'deck.sqlite3'))
    before=cache.path.read_bytes()
    result=client.post('/api/v1/card-name-references',json={'text':'Pair Magcargo ex with **Magma Basin** and `kindler`. Magma Basins is a plural, not a card name.'})
    assert result.status_code==200
    references={r['name']:r for r in result.json()['references']}
    assert set(references)=={'Magcargo ex','Magma Basin','Kindler'}
    assert references['Magma Basin']['total']==2
    assert references['Magma Basin']['candidates'][0]['trainer_type']=='Stadium'
    assert references['Kindler']['candidates'][0]['trainer_type']=='Supporter'
    assert references['Kindler']['candidates'][0]['standard'] is True
    assert cache.path.read_bytes()==before
    assert not (tmp_path/'collection.sqlite3').exists() and not (tmp_path/'deck.sqlite3').exists()

def test_explicit_printing_first_and_unknown_name_is_not_fabricated(cache):
    client=TestClient(create_app(cache.path))
    refs=client.post('/api/v1/card-name-references',json={'text':'Magma Basin (sm2-2). Phantom Stadium. Kindlers.'}).json()['references']
    assert len(refs)==1
    assert refs[0]['candidates'][0]['printing']=='sm2-2'

@pytest.mark.parametrize('body',[{'text':''},{'text':'a'*24001},{'text':'Kindler','question':'extra'}])
def test_bounded_reference_lookup(cache,body):
    assert TestClient(create_app(cache.path)).post('/api/v1/card-name-references',json=body).status_code==422


def add_printing(cache, printing, name='Moltres', mark='I', legal=True):
    raw=card(printing, name);raw.update(regulationMark=mark,legal={} if legal is None else {'standard':legal})
    cache.put(raw)
    return raw


def refs(cache, text, deck=(), evidence=()):
    from pokelab.card_name_references import named_card_references
    with closing(cache.connect()) as db:
        return named_card_references(db,text,deck,evidence)['references']


def test_exact_active_moltres_beats_earlier_rotated_catalog_printing(cache):
    add_printing(cache,'sm2-10',mark='G',legal=True)
    add_printing(cache,'sm2-11')
    result=refs(cache,'Moltres is the backup attacker.',('sm2-11',),('sm2-10',))[0]
    assert result['resolution']=='active_deck'
    assert [c['printing'] for c in result['candidates']]==['sm2-11']


def test_mixed_active_printings_remain_ambiguous_and_ids_disambiguate(cache):
    add_printing(cache,'sm2-10');add_printing(cache,'sm2-11')
    result=refs(cache,'Moltres',('sm2-10','sm2-11'))[0]
    assert result['total']==2
    exact=refs(cache,'Moltres (sm2-11)',('sm2-10','sm2-11'))[0]
    assert [c['printing'] for c in exact['candidates']]==['sm2-11']


def test_outside_deck_only_verified_standard_and_unknown_explicit_unresolved(cache):
    add_printing(cache,'sm2-10',mark='G',legal=True)
    add_printing(cache,'sm2-11')
    add_printing(cache,'sm2-12',mark=None,legal=None)
    assert [c['printing'] for c in refs(cache,'Moltres')[0]['candidates']]==['sm2-11']
    for printing in ('sm2-10','sm2-12'):
        result=refs(cache,f'Moltres ({printing})')[0]
        assert result['resolution']=='unresolved_legality' and result['candidates']==[]


def test_rotated_and_unknown_only_names_are_unresolved_not_legal_previews(cache):
    add_printing(cache,'sm2-20','Old Suggestion',mark='G')
    add_printing(cache,'sm2-21','Unknown Suggestion',mark=None,legal=None)
    result=refs(cache,'Try Old Suggestion or Unknown Suggestion.')
    assert len(result)==2 and all(r['resolution']=='unresolved_legality' and not r['candidates'] for r in result)


def test_will_needs_card_context_not_capitalization(cache):
    add_printing(cache,'sm2-30','Will')
    assert refs(cache,'You will rely on this. You Will rely on this.')==[]
    assert refs(cache,'Play Will.')[0]['name']=='Will'
    assert refs(cache,'Will (sm2-30)')[0]['name']=='Will'


def test_endpoint_reads_existing_exact_allocations_without_writing(cache,tmp_path):
    import sqlite3,json
    add_printing(cache,'sm2-10');add_printing(cache,'sm2-11')
    path=tmp_path/'workspace.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE workspace(id INTEGER,document TEXT)')
        db.execute('INSERT INTO workspace VALUES(1,?)',(json.dumps({'entries':[{'allocations':[{'printing_id':'sm2-11','quantity':1}]}]}),))
    before=path.read_bytes()
    result=TestClient(create_app(cache.path,deck_database=path)).post('/api/v1/card-name-references',json={'text':'Moltres'}).json()
    assert result['references'][0]['candidates'][0]['printing']=='sm2-11'
    assert path.read_bytes()==before


def test_exact_evidence_binding_is_verified_and_never_silently_substituted(cache):
    add_printing(cache,'sm2-10',mark='G');add_printing(cache,'sm2-11');add_printing(cache,'sm2-12')
    assert [c['printing'] for c in refs(cache,'Moltres',evidence=('sm2-11',))[0]['candidates']]==['sm2-11']
    unresolved=refs(cache,'Moltres',evidence=('sm2-10',))[0]
    assert unresolved['resolution']=='unresolved_legality' and unresolved['candidates']==[]
