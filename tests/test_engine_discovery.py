"""Source-text scenario oracle; flow completion is not full TCG validation."""
from copy import deepcopy
from dataclasses import asdict,replace
import hashlib
import json
from pathlib import Path
import socket
import pytest
from pokelab.engine_discovery import EngineDiscovery,Request,Limits,resource,discovery_packet,byte_size
from pokelab.complementary_retrieval import ComplementaryIndex,RelationshipQuery as Q
from pokelab.functional_index import gameplay_signature

CORPUS=json.loads((Path(__file__).parent/'fixtures/engine_discovery_corpus.json').read_text(encoding='utf-8'))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*a,**kw):raise AssertionError('Discovery must be offline')
    monkeypatch.setattr(socket.socket,'connect',blocked)
    monkeypatch.setattr(socket.socket,'connect_ex',blocked)


def record(card):
    signature=gameplay_signature(card)
    return dict(card=deepcopy(card),functional_identity='gameplay:'+hashlib.sha256(signature.encode()).hexdigest()[:32],standard=1,checked_at='synthetic-source')


def prepare(case):
    rows=([deepcopy(r) for r in CORPUS['actual_records'] if r['card']['id'] in case.get('actual_printings',[])] if case.get('actual') else [])
    rows.extend(record(CORPUS['cards'][key]) for key in case.get('cards',[]))
    request=Request(seed_printing=(case['seed'] if case.get('actual') else 'engine-'+case['seed']) if case.get('seed') else None,
        objective=Q(**case['objective']) if 'objective' in case else None,
        available=tuple(resource(**r) for r in case['available']))
    return EngineDiscovery(ComplementaryIndex(rows)),request


def expected_printings(case):return set(case['expected']) if case.get('actual') else {'engine-'+v for v in case['expected']}
def complete(result):return [h for h in result['hypotheses'] if h['flow_status']=='complete_under_stated_conditions']


def independently_check_sequence(case,hypothesis):
    """Balance annotated source flows without calling the interpreter/planner."""
    stock={};activations={}
    for s in case['available']:
        key=(s['resource'],s['zone'],'controller',tuple(s.get('types',())))
        stock[key]=stock.get(key,0)+s.get('amount',1)
    sequence=hypothesis['sequence']
    for position,step in enumerate(sequence):
        key=step['printing'] if step['printing'] in CORPUS['flow_oracle'] else step['printing'].removeprefix('engine-')
        activations[key]=activations.get(key,0)+1
        if activations[key]>1 and key not in ('repeat','sv10.5w-013'):return False,'unprinted_repeat'
        for flow in CORPUS['flow_oracle'].get(key,[]):
            types=tuple(flow['types']);n=flow['quantity']
            if flow['source']:
                before=(flow['resource'],flow['source'],flow['source_owner'],types)
                if stock.get(before,0)<n:return False,('unavailable_input',before,stock)
                stock[before]-=n
            if flow['destination']:
                after=(flow['resource'],flow['destination'],flow['destination_owner'],types)
                stock[after]=stock.get(after,0)+n
        if key=='draw-end' and position<len(sequence)-1:return False,'continuation_after_turn_end'
    return True,None


@pytest.mark.parametrize('case',CORPUS['cases'],ids=lambda c:c['id'])
def test_source_reviewed_chains_and_failures(case):
    explorer,request=prepare(case);result=explorer.discover(request)
    desired=expected_printings(case)
    if case.get('negative'):
        assert not complete(result),result
    else:
        assert any({c['printing'] for c in h['cards']}==desired for h in complete(result)),result
        for h in complete(result):assert independently_check_sequence(case,h)[0],independently_check_sequence(case,h)
    if case.get('requires_unverified_guard'):
        assert any(h['unresolved_requirements'] for h in result['hypotheses'])
    if case.get('expect_hypothesis'):assert result['hypotheses'],result
    for h in result['hypotheses']:
        assert h['verification']=='unverified'
        assert 2<=len(h['cards'])<=4
        assert len({c['functional_identity'] for c in h['cards']})==len(h['cards'])
        assert all(r['satisfied']=='not_verified' for r in h['unresolved_requirements'])
        assert len(h['sequence'])<=result['limits']['actions']
    assert byte_size(result)<=262144
    assert result['diagnostics']['model_calls']==0


def test_missing_function_is_retrieved_iteratively_without_answer_card_prompt():
    case=next(c for c in CORPUS['cases'] if c['id']=='cards-bridge-four')
    explorer,request=prepare(case)
    assert 'draw' not in json.dumps(asdict(request))
    result=explorer.discover(request)
    assert complete(result) and result['diagnostics']['retrieval_calls']>=4
    h=complete(result)[0]
    assert [step['printing'] for step in h['sequence']]==['engine-draw','engine-top','engine-mill','engine-recover']


@pytest.mark.parametrize('seed,keys,stock,expected',[('place',['place','move'],(),{'engine-place','engine-move'}),
    ('draw',['draw','discard'],(resource('card','deck'),),{'engine-draw','engine-discard'})])
def test_seed_output_consumers_are_discovered_generally(seed,keys,stock,expected):
    explorer=EngineDiscovery(ComplementaryIndex([record(CORPUS['cards'][key]) for key in keys]))
    result=explorer.discover(Request(seed_printing='engine-'+seed,available=stock))
    assert any({c['printing'] for c in h['cards']}==expected for h in complete(result)),result


def test_repeatable_supporting_effects_can_supply_multi_unit_requirements():
    draw=dict(id='repeat-draw',name='Repeated Supplier',category='Pokemon',stage='Basic',
        abilities=[dict(effect='As often as you like during your turn, draw 1 card.')])
    discard=dict(id='discard-two',name='Double Consumer',category='Trainer',trainerType='Item',effect='Discard 2 cards from your hand.')
    explorer=EngineDiscovery(ComplementaryIndex([record(draw),record(discard)]))
    result=explorer.discover(Request(objective=Q('transfers','card',source_zone='hand',destination_zone='discard_pile'),available=(resource('card','deck',2),)))
    assert complete(result),result
    assert [step['printing'] for step in complete(result)[0]['sequence']]==['repeat-draw','repeat-draw','discard-two']


def test_shared_name_limit_cannot_be_bypassed_with_another_card():
    ability=dict(name='Shared',effect="Draw 1 card. You can't use more than 1 Shared Abilities each turn.")
    suppliers=[dict(id='shared-'+s,name='Shared Supplier '+s,category='Pokemon',stage='Basic',abilities=[deepcopy(ability)]) for s in ('a','b')]
    consumer=dict(id='needs-two',name='Double Consumer',category='Trainer',trainerType='Item',effect='Discard 2 cards from your hand.')
    explorer=EngineDiscovery(ComplementaryIndex([record(c) for c in [*suppliers,consumer]]))
    result=explorer.discover(Request(objective=Q('transfers','card',source_zone='hand',destination_zone='discard_pile'),available=(resource('card','deck',2),)))
    assert not complete(result),result


def test_source_identity_and_mechanics_survive_without_duplicate_text():
    case=next(c for c in CORPUS['cases'] if c['id']=='volcanion-emboar')
    explorer,request=prepare(case);result=explorer.discover(request)
    for h in result['hypotheses']:
        for c in h['cards']:
            evidence=result['evidence'][c['effect_id']];original=explorer.entries[c['effect_id']]
            assert evidence['printing']==original[3].printing==c['printing']
            assert evidence['functional_identity']==original[0]==c['functional_identity']
            assert evidence['interpretation']==asdict(original[4])
            assert evidence['interpretation']['raw_text']==original[3].raw_text
    assert any(r['requirement']['kind']=='attack_energy_prerequisite' for h in result['hypotheses'] for r in h['unresolved_requirements'])
    assert any(r['requirement']['kind']=='evolution_predecessor' for h in result['hypotheses'] for r in h['unresolved_requirements'])


def test_depth_call_action_and_evidence_limits_are_real():
    case=next(c for c in CORPUS['cases'] if c['id']=='cards-bridge-four')
    explorer,request=prepare(case)
    for bounds in [Limits(cards=2),Limits(retrieval_calls=1),Limits(actions=2),Limits(expansions=1),Limits(evidence_bytes=1000)]:
        result=explorer.discover(request,bounds)
        assert not complete(result)
        assert byte_size(result)<=max(1000,bounds.evidence_bytes)
        assert result['diagnostics'].get('retrieval_calls',0)<=bounds.retrieval_calls
    result=explorer.discover(request,Limits(retrieval_bytes=1))
    assert not result['hypotheses'] and 'retrieval_evidence_budget' in result['stops']
    result=explorer.discover(request,Limits(seconds=0.000000001))
    assert not result['hypotheses'] and 'time_budget' in result['stops']


def test_combined_budget_and_no_silent_source_truncation():
    case=next(c for c in CORPUS['cases'] if c['id']=='counters-direct-two')
    explorer,request=prepare(case);result=explorer.discover(request)
    raw=discovery_packet(result);size=len(raw.encode())
    assert discovery_packet(result,existing_input_bytes=393216-size)==raw
    with pytest.raises(ValueError):discovery_packet(result,existing_input_bytes=393217-size)
    small=explorer.discover(request,Limits(evidence_bytes=3000))
    assert not small['hypotheses'] and not small['evidence']
    assert 'essential_evidence_budget' in small['stops']


def test_diverse_approaches_and_equivalent_printings_are_not_votes():
    keys=['draw','discard','mill','top','recover']
    rows=[record(CORPUS['cards'][k]) for k in keys]
    reprint=deepcopy(CORPUS['cards']['draw']);reprint['id']='draw-reprint';rows.append(record(reprint))
    explorer=EngineDiscovery(ComplementaryIndex(rows))
    request=Request(objective=Q('produces','card',destination_zone='discard_pile'),available=(resource('card','deck'),))
    result=explorer.discover(request)
    assert len(complete(result))>=2
    assert len({tuple(sorted(c['functional_identity'] for c in h['cards'])) for h in result['hypotheses']})==len(result['hypotheses'])
    assert result['diagnostics']['duplicate_states']>0 or len(result['hypotheses'])>=2


def test_missing_resources_remain_explicit():
    case=next(c for c in CORPUS['cases'] if c['id']=='wrong-zone')
    explorer,request=prepare(case);result=explorer.discover(request)
    assert result['diagnostics']['unresolved_resource_frontier']
    assert result['diagnostics']['unresolved_resource_frontier'][0]['zone']=='hand'


def test_unrelated_seed_and_objective_are_not_presented_as_an_engine():
    choice=dict(id='choice',name='Choose a target',category='Trainer',trainerType='Item',effect="Choose 1 of your opponent's Benched Pokémon.")
    explorer=EngineDiscovery(ComplementaryIndex([record(CORPUS['cards']['place']),record(choice)]))
    result=explorer.discover(Request(seed_printing='engine-place',objective=Q('action',action='choose_target')))
    assert not result['hypotheses']
    assert 'seed_objective_relationship_unresolved' in result['stops']


def test_research_format_and_input_immutability():
    case=next(c for c in CORPUS['cases'] if c['id']=='counters-direct-two')
    rows=[record(CORPUS['cards'][k]) for k in case['cards']];rows[0]['standard']=0
    before=deepcopy(rows);explorer=EngineDiscovery(ComplementaryIndex(rows));_,request=prepare(case)
    assert not complete(explorer.discover(request))
    result=explorer.discover(replace(request,include_research=True))
    assert complete(result)
    assert any(c['eligibility']=='research_only' for h in complete(result) for c in h['cards'])
    assert rows==before


def test_captured_strategic_intent_and_exact_core_are_preserved():
    case=next(c for c in CORPUS['cases'] if c['id']=='volcanion-emboar');explorer,request=prepare(case)
    fid=next(e[0] for e in explorer.index.entries if e[3].printing=='me01-025')
    intent=dict(version='pokelab-strategic-intent-v1',format='standard',objective='Use Backfire Energy return',
        requested_cards=[dict(printing_id='me01-025',candidate_id=fid)],requested_mechanics=[dict(name='Backfire')],
        explicit_constraints=['Keep the exact Volcanion; do not build a different engine.'])
    original=deepcopy(intent);request=replace(request,strategic_intent=intent)
    intent['explicit_constraints'].append('external mutation')
    result=explorer.discover(request)
    assert result['request']['strategic_intent']==original
    assert complete(result)
    assert all('me01-025' in {c['printing'] for c in h['cards']} for h in result['hypotheses'])
    with pytest.raises(ValueError):replace(request,seed_printing='sv10.5w-013')


def test_catalog_reuse_invalidates_real_content_and_never_writes(tmp_path):
    from tcg_lab.card_db import SQLiteCards
    from pokelab.functional_index import rebuild
    from pokelab.discovery_catalog import DiscoveryCatalog
    path=tmp_path/'cards.sqlite3';store=SQLiteCards(path)
    def installed(key):return dict(CORPUS['cards'][key],localId=key,variants={'normal':True})
    store.put(installed('draw'))
    with store.connect() as db:db.execute("UPDATE cards SET game='tcg'");rebuild(db);db.commit()
    before=path.read_bytes();cache=DiscoveryCatalog();a=cache.get(path)
    assert cache.get(path) is a and cache.builds==1 and cache.hits==1
    assert path.read_bytes()==before
    store.put(installed('discard'))
    with store.connect() as db:db.execute("UPDATE cards SET game='tcg'");rebuild(db);db.commit()
    assert cache.get(path) is not a and cache.builds==2
    cache.clear();assert cache.get(path) is not a and cache.builds==3


def test_taxonomy_read_once_per_snapshot(monkeypatch):
    from pokelab import complementary_retrieval as retrieval
    actual=retrieval.load_taxonomy;calls=[]
    def counted():calls.append(1);return actual()
    monkeypatch.setattr(retrieval,'load_taxonomy',counted)
    ComplementaryIndex([record(c) for c in CORPUS['cards'].values()])
    assert len(calls)==1


def test_oracle_integrity_and_same_size_same_timestamp_cache_invalidation(tmp_path):
    from pokelab.discovery_catalog import fingerprint
    import os
    body=dict(CORPUS);expected=body.pop('corpus_sha256')
    assert hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==expected
    path=tmp_path/'db';path.write_bytes(b'AAAA');stamp=path.stat();old=fingerprint(path)
    path.write_bytes(b'BBBB');os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
    assert fingerprint(path)!=old
    old=fingerprint(path);Path(str(path)+'-wal').write_bytes(b'WAL evidence')
    assert fingerprint(path)!=old


@pytest.mark.parametrize('kwargs',[dict(cards=5),dict(cards=1),dict(actions=0),dict(evidence_bytes=262145),dict(seconds=float('nan')),dict(seconds=61)])
def test_invalid_bounds(kwargs):
    with pytest.raises(ValueError):Limits(**kwargs)
