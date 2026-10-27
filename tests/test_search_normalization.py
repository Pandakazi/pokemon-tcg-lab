"""Search folding is presentation-only; exact IDs and stored source text stay intact."""
from contextlib import closing
import pytest
from fastapi.testclient import TestClient
from tcg_lab.card_db import SQLiteCards
from pokelab.api import create_app
from test_card_data import card,set_record


@pytest.mark.parametrize('name,queries',[
    ("Lillie's Determination",['Lillies Determination',"Lillie\u2019s Determination",'lillies']),
    ('Pok\u00e9gear 3.0',['poke','POKEGEAR','Pokegear 3.0']),
    ('Lillie\u2019s Determination',["Lillie's Determination",'Lillies Determination'])])
def test_search_accent_and_apostrophe_insensitive_without_source_mutation(tmp_path,name,queries):
    store=SQLiteCards(tmp_path/'cards.sqlite3');store.put_set(set_record())
    raw=card('sm2-1',name);raw.update(category='Trainer',trainerType='Item',regulationMark='I',legal={'standard':True})
    store.put(raw);before=store.path.read_bytes()
    client=TestClient(create_app(store.path))
    for query in queries:
        assert store.search(query)['cards'][0]['name']==name
        response=client.get('/api/v1/cards',params={'q':query,'category':'Trainer'})
        assert response.status_code==200
        assert response.json()['cards'][0]['name']==name
    assert store.path.read_bytes()==before
