"""Printed-text relationship oracle independent of matcher output.

Finite review corpus, not exhaustive rules certification or engine evaluation.
"""
from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import socket
import pytest
from pokelab.complementary_retrieval import ComplementaryIndex,RelationshipQuery as Q,evidence_packet
from pokelab.functional_index import gameplay_signature
from pokelab.mechanics_discovery import components,represent,digest

FIXTURES=Path(__file__).parent/'fixtures'
GOLD=json.loads((FIXTURES/'mechanical_interpretation_gold.json').read_text(encoding='utf-8'))
EXTRA=json.loads((FIXTURES/'complementary_retrieval_sources.json').read_text(encoding='utf-8'))


def record(card,standard=True):
    sig=gameplay_signature(card)
    fid=sig if sig.startswith('deck-basic-energy:') else 'gameplay:'+hashlib.sha256(sig.encode()).hexdigest()[:32]
    return dict(card=deepcopy(card),functional_identity=fid,standard=standard,checked_at='frozen-test-source')


def records():
    return ([record(r['card']) for r in GOLD['cards'].values()]+
            [record(c['card']) for c in GOLD['cases'] if 'card' in c]+deepcopy(EXTRA['records']))


def case_id(case):
    return next(c['card']['id'] for c in GOLD['cases'] if c['id']==case)


def printed(result):
    return {p for h in result['results'] for p in [h['printing'],*(e['printing'] for e in h['additional_evidence'])]}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args,**kwargs):raise AssertionError('Retrieval must remain offline')
    monkeypatch.setattr(socket.socket,'connect',blocked)
    monkeypatch.setattr(socket.socket,'connect_ex',blocked)


@pytest.fixture(scope='module')
def index():return ComplementaryIndex(records())


# Each pair was specified from source semantics, including negative contrasts.
# These do not infer relevance from the matcher's own action tags or outputs.
ORACLE=[
 ('hand_fire',Q('transfers','energy_card',('Fire',),'hand','attached_pokemon'),
  ['sv10.5w-013','sv10.5w-098','bw1-20', 'case:fire_hand_attachment','case:once_attachment','case:repeatable_attachment','case:unspecified_attachment_limit'],
  ['me02-094','me02.5-064','case:fire_discard_attachment','case:negated_attachment']),
 ('discard_fire',Q('transfers','energy_card',('Fire',),'discard_pile','attached_pokemon'),
  ['case:fire_discard_attachment'],['case:fire_hand_attachment','sv10.5w-013']),
 ('deck_lightning',Q('transfers','energy_card',('Lightning',),'deck','attached_pokemon'),
  ['me02.5-064'],['me02-094','case:fire_hand_attachment']),
 ('return_fire',Q('transfers','energy_card',('Fire',),'attached_to_this_pokemon','hand'),
  ['me01-025','case:fire_return'],['me03-062','sv06-166']),
 ('move_counters',Q('action',action='move_damage_counters'),
  ['sv08.5-044','case:move_existing_counters'],['case:place_new_counters','case:heal_not_transfer','sv05-152']),
 ('place_counters',Q('action',action='place_damage_counters'),
  ['me04-022','me04-007','case:place_new_counters'],['sv08.5-044','case:move_existing_counters','case:heal_not_transfer']),
 ('heal',Q('action',action='heal_damage'),
  ['sv06-146','sv08-188','case:heal_not_transfer'],['sv05-152','case:move_existing_counters']),
 ('self_mill',Q('transfers','card',source_zone='deck_top',destination_zone='discard_pile',owner='controller'),
  ['me03-074'],['case:opponent_mill']),
 ('opponent_mill',Q('transfers','card',source_zone='deck_top',destination_zone='discard_pile',owner='opponent'),
  ['case:opponent_mill'],['me03-074']),
 ('pokemon_recovery',Q('transfers','pokemon_card',source_zone='discard_pile',destination_zone='hand'),
  ['case:recover_pokemon'],['me02-094','case:fire_hand_attachment']),
 ('opponent_choice',Q('action',action='choose_target',selector='opponent'),
  ['case:opponent_chooses'],['case:controller_chooses_opponent']),
 ('controller_choice',Q('action',action='choose_target',selector='controller',target_owner='opponent'),
  ['case:controller_chooses_opponent'],['case:opponent_chooses']),
 ('evolution_support',Q('action',action='evolve',evidence_terms=('evolve','stage 2')),
  ['sv07-136'],['sv05-152','case:fire_hand_attachment']),
 ('evolution_requirement',Q('requirement',requirement_kind='evolution_predecessor'),
  ['me04-022','me04-063','bw1-20','me02.5-064','me04-007','sv10-136','sv10.5w-013','sv10.5w-098'],['me01-025','sv05-152']),
 ('draw',Q('action',action='draw'),
  ['me02.5-214','sv08-191','sv08-190','case:conditional_draw'],['mee-001','case:unknown_words']),
 ('units_not_cards',Q('produces','energy_unit'),
  ['sv06-167','sv05-162','sv06-166','sv08-191'],['case:fire_hand_attachment','mee-001']),
 ('complex_trigger',Q('action',action='mill',evidence_terms=('opponent','discard','8')),
  ['me04-063','me03-074','case:opponent_mill'],['me01-025','sv05-152']),
]


def resolve(value):return case_id(value[5:]) if value.startswith('case:') else value


@pytest.mark.parametrize('name,query,positive,negative',ORACLE,ids=[r[0] for r in ORACLE])
def test_source_annotated_relationships(index,name,query,positive,negative):
    result=index.search(query,limit=100);ids=printed(result)
    assert {resolve(p) for p in positive} <= ids,(name,ids)
    assert not {resolve(p) for p in negative} & ids,(name,ids)


def test_dependency_expansion_preserves_exact_origin_and_no_automatic_search(index):
    item=next(i for _,_,_,e,i in index.entries if e.printing=='me01-025' and e.component_name=='Backfire')
    q=Q.for_dependency(item,0)
    assert q.types==('Fire',) and q.source_zone=='hand' and q.destination_zone=='attached_pokemon'
    assert q.origin_effect_id==item.effect_id
    result=index.search(q,limit=100)
    assert 'sv10.5w-013' in printed(result)
    assert 'me01-025' not in printed(result)
    assert not hasattr(index,'discover_engines')


def test_format_reprint_identity_and_stage2_preserved(index):
    query=ORACLE[0][1]
    hits=index.search(query,limit=100)['results']
    allhits=[x for h in hits for x in [h,*h['additional_evidence']]]
    modern=next(h for h in allhits if h['printing']=='sv10.5w-013')
    historical=next(h for h in allhits if h['printing']=='bw1-20')
    assert modern['eligibility']=='playable' and historical['eligibility']=='research_only'
    assert modern['functional_identity']==next(r['functional_identity'] for r in EXTRA['records'] if r['card']['id']=='sv10.5w-013')
    assert not any(h['eligibility']!='playable' for h in index.search(query,limit=100,include_research=False)['results'])
    assert 'bw1-20' not in printed(index.search(query,limit=100,include_research=False))
    assert len({h['functional_identity'] for h in hits})==len(hits)


def test_unknown_legality_never_playable():
    r=record(next(c['card'] for c in GOLD['cases'] if c['id']=='fire_hand_attachment'),None)
    result=ComplementaryIndex([r]).search(ORACLE[0][1])
    assert result['results'][0]['eligibility']=='legality_unknown'
    assert not ComplementaryIndex([r]).search(ORACLE[0][1],include_research=False)['results']


def test_every_source_and_constraint_survives(index):
    cards={r['card']['id']:r['card'] for r in records()}
    for _,query,_,_ in ORACLE:
        for h in index.search(query,limit=100)['results']:
            for item in [h,*h['additional_evidence']]:
                card=cards[item['printing']];effect=item['effect'];interp=item['interpretation']
                assert effect['source_card_hash']==digest(card)==interp['source_card_hash']
                assert effect['raw_text']==interp['raw_text']
                assert effect['structured_json']==interp['structured_json']
                assert effect['source_url']==interp['source_url']
                assert effect['printing']==interp['printing']==item['printing']
                assert interp['source_verification']=='card_hash_and_component'
                for op in interp['operations']:
                    span=op['evidence'];assert interp['raw_text'][span['start']:span['end']]==span['text']


def test_uncertainty_and_conditional_costs_are_not_engine_proofs(index):
    hits=index.search(ORACLE[0][1],limit=100)['results']
    emboar=next(h for h in hits if h['printing']=='sv10.5w-013')
    assert emboar['status']=='requires_interpretation' # Basic-only restriction unbound
    result=index.search(Q('action',action='place_damage_counters'),limit=100)
    greninja=next(h for h in result['results'] if h['printing']=='me04-022')
    assert greninja['interpretation']['operations'][1]['depends_on']==(0,)
    assert greninja['interpretation']['operations'][1]['requirements']
    tree=next(h for h in index.search(ORACLE[12][1],limit=100)['results'] if h['printing']=='sv07-136')
    assert tree['path']=='evidence_assisted' and tree['status']=='requires_interpretation'


def test_usage_limits_are_explicit_not_inferred(index):
    once=next(i for _,_,_,e,i in index.entries if e.printing==case_id('once_attachment'))
    query=Q('action',action='attach_energy',window=once.usage_limits[0].window,maximum_per_window=1)
    hits=index.search(query,limit=100)['results']
    fixed=next(h for h in hits if h['printing']==case_id('once_attachment'))
    unspecified=next(h for h in hits if h['printing']==case_id('unspecified_attachment_limit'))
    assert fixed['status']=='verified_match'
    assert unspecified['status']=='requires_interpretation'


def test_budget_export_is_explicit_lossless_and_safe(index):
    result=index.search(Q('action',action='move_damage_counters'),limit=1)
    raw=evidence_packet(result);size=len(raw.encode())
    assert json.loads(evidence_packet(result,max_bytes=size))==json.loads(raw)
    with pytest.raises(ValueError,match='Essential retrieval evidence'):evidence_packet(result,max_bytes=size-1)
    assert evidence_packet(result,existing_input_bytes=393216-size)==raw
    with pytest.raises(ValueError,match='Combined retrieval input'):evidence_packet(result,existing_input_bytes=393217-size)
    with pytest.raises(ValueError,match='cannot raise'):evidence_packet(result,max_bytes=262145)
    large=index.search(Q('action',action='draw'),limit=100)
    with pytest.raises(ValueError):evidence_packet(large,max_bytes=1)


def test_deterministic_order_diversity_and_no_input_mutation():
    data=records();before=deepcopy(data)
    a=ComplementaryIndex(data);b=ComplementaryIndex(reversed(data))
    query=Q('produces','energy_card',destination_zone='attached_pokemon')
    assert a.search(query,limit=100)['results']==b.search(query,limit=100)['results']
    assert a.snapshot_hash==b.snapshot_hash
    whole=a.search(query,limit=100)['results']
    assert a.search(query,limit=1,offset=1)['results']==whole[1:2]
    assert len({h['approach'] for h in a.search(query,limit=100)['results']})>=2
    assert data==before
    result=a.search(query);result['results'].clear()
    assert a.search(query)['results']


@pytest.mark.parametrize('args',[dict(relation='bad'),dict(relation='transfers'),
    dict(relation='action'),dict(relation='requirement'),
    dict(relation='produces',resource='card',source_zone='deck'),
    dict(relation='action',action='draw',resource='energy_card'),
    dict(relation='action',action='draw',maximum_per_window=1)])
def test_invalid_query_rejected(args):
    with pytest.raises(ValueError):Q(**args)


def test_database_adapter_readonly_and_current_index(tmp_path):
    import sqlite3
    from tcg_lab.card_db import SQLiteCards
    from pokelab.functional_index import rebuild
    dbpath=tmp_path/'cards.sqlite3';store=SQLiteCards(dbpath)
    for row in EXTRA['records']:store.put(row['card'])
    with store.connect() as db:
        db.execute("UPDATE cards SET game='tcg'");rebuild(db);db.commit()
    before=dbpath.read_bytes()
    index=ComplementaryIndex.from_database(dbpath)
    assert dbpath.read_bytes()==before
    assert 'sv10.5w-013' in printed(index.search(ORACLE[0][1],limit=100))
    with sqlite3.connect(dbpath) as db:db.execute("DELETE FROM metadata WHERE key='gameplay_index_version'")
    before=dbpath.read_bytes()
    with pytest.raises(ValueError,match='offline rebuild'):ComplementaryIndex.from_database(dbpath)
    assert dbpath.read_bytes()==before


def test_complex_candidates_remain_visible_without_verified_promotion(index):
    for query,printing in [(ORACLE[12][1],'sv07-136'),(ORACLE[16][1],'me04-063')]:
        item=next(h for h in index.search(query,limit=100)['results'] if h['printing']==printing)
        assert item['status']=='requires_interpretation'
        assert item['interpretation']['unresolved_spans']
    # A fixed resource restriction can be requested explicitly, but other
    # activation and evolution requirements remain attached to the evidence.
    q=replace(ORACLE[0][1],resource_restrictions=('Basic',))
    result=index.search(q,limit=100)
    assert 'sv10.5w-013' in printed(result)


def test_resource_queries_also_search_unresolved_effects(index):
    result=index.search(Q('produces','damage_counter',action='place_damage_counters'),limit=100)
    chesnaught=next(h for h in result['results'] if h['printing']=='me04-007')
    assert chesnaught['status']=='requires_interpretation'
    result=index.search(Q('consumes','damage'),limit=100)
    assert 'sv08-188' in printed(result)
    with pytest.raises(ValueError):Q('action',action='draw',owner='opponent')


def test_target_type_zone_and_owner_constraints(index):
    q=Q('transfers','energy_card',('Psychic',),'discard_pile','attached_pokemon',
        target_entity='pokemon',target_owner='controller',target_zone='bench',
        target_types=('Psychic',),resource_restrictions=('Basic',))
    assert 'me02-094' in printed(index.search(q,limit=100))
    for change in [dict(target_owner='opponent'),dict(target_zone='active'),dict(target_types=('Fire',))]:
        assert 'me02-094' not in printed(index.search(replace(q,**change),limit=100))
