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
            raw=card(printing);raw.update(name=name,category='Pokemon' if subtype=='Pokemon' else 'Trainer',trainerType=subtype,legal={'standard':False})
            store.put(raw)
    return store

def test_rotated_stadium_supporter_exact_boundaries_and_read_only(cache,tmp_path):
    client=TestClient(create_app(cache.path,state_database=tmp_path/'collection.sqlite3',deck_database=tmp_path/'deck.sqlite3'))
    before=cache.path.read_bytes()
    result=client.post('/api/v1/card-name-references',json={'text':'Pair Magcargo ex with **Magma Basin** and `kindler`. Magma Basins is a plural, not a card name.'})
    assert result.status_code==200
    references={r['name']:r for r in result.json()['references']}
    assert set(references)=={'Magcargo ex','Magma Basin','Kindler'}
    assert references['Magma Basin']['total']==2
    assert references['Magma Basin']['candidates'][0]['trainer_type']=='Stadium'
    assert references['Kindler']['candidates'][0]['trainer_type']=='Supporter'
    assert references['Kindler']['candidates'][0]['standard'] is False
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
