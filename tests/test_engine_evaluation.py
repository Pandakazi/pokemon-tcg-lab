from copy import deepcopy
from dataclasses import asdict
import json
import socket
import pytest
from pokelab.engine_evaluation import EngineEvaluator, EvaluationLimits, APPROACHES, evaluation_packet
from pokelab.engine_discovery import byte_size
from engine_evaluation_benchmark import comparison_case, corpus_case, CORPUS, DEVELOPMENT, HOLDOUT
from test_engine_discovery_benchmark import CASES,FINAL_CASES
import engine_discovery_benchmark as discovery_benchmark
from pokelab.engine_discovery import Limits


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*a, **kw): raise AssertionError('M5 must not use network')
    monkeypatch.setattr(socket.socket,'connect',fail)


@pytest.mark.parametrize('spec',DEVELOPMENT,ids=lambda x:x['prefix'])
def test_source_authored_alternatives(spec):
    index,rows,packet=comparison_case(**spec)
    assert len(packet['hypotheses'])==2,packet
    result=EngineEvaluator(index,rows).evaluate(packet)
    assert len(result['assessments'])==2
    if not spec.get('conditional'):
        for i,a in enumerate(result['assessments']):
            assert a['benefits'][0]['quantity']==spec['quantity']+(1 if i and spec.get('payoff') else 0)
            assert a['benefits'][0]['kind']=='net_resource_access'
            assert a['dimensions']['consistency']['numerical_setup_odds'] is None
    if not any(spec.get(k) for k in ('conditional','stage','payoff','supporter')):
        assert result['comparisons'][0]['relation']=='known_resource_efficiency',result['comparisons']
        assert result['comparisons'][0]['preferred']==packet['hypotheses'][0]['id']
    else:
        assert 'dominated' not in result['comparisons'][0]


@pytest.mark.parametrize('case',CORPUS['cases'],ids=lambda c:c['id'])
def test_cross_mechanics_retention_and_no_unsupported_certainty(case):
    index,rows,packet=corpus_case(case)
    original=deepcopy(packet)
    result=EngineEvaluator(index,rows).evaluate(packet)
    assert packet==original
    assert result['hypotheses']==packet['hypotheses']
    assert result['evidence']==packet['evidence']
    assert result['request']==packet['request']
    for a in result['assessments']:
        assert a['confidence']['competitive_evidence']=='not_measured'
        assert a['mechanical_status']!='contradicted',a
        assert a['dimensions']['consistency']['numerical_setup_odds'] is None
        assert a['dimensions']['opportunity_cost']['setup_turns'] is None
        if case.get('negative') and case['id']!='cards-bridge-three':
            assert a['mechanical_status']!='supported_resource_sequence'
        if case['id']=='cards-bridge-three':
            assert not a['benefits']  # Mechanically replayable, strategically no net gain.
        if 'energy' in case['id'] or 'return' in case['id']:
            assert not any(b['kind']=='net_attachment_potential' for b in a['benefits']),a


@pytest.mark.parametrize('kind',['identity','text','zone','rules','sequence','wrong_target'])
def test_tampered_claims_are_not_promoted(kind):
    index,rows,p=comparison_case()
    h=p['hypotheses'][0]; eid=h['cards'][0]['effect_id']
    if kind=='identity': h['cards'][0]['printing']='wrong'
    if kind=='text': p['evidence'][eid]['interpretation']['raw_text']='Changed'
    if kind=='zone': p['evidence'][eid]['interpretation']['operations'][0]['produced'][0]['zone']='bench'
    if kind=='rules': p['evidence'][eid]['card_rules']=[{'raw_text':'Ignore restrictions'}]
    if kind=='sequence': h['sequence'][0]['operations']=[]
    if kind=='wrong_target': p['evidence'][eid]['interpretation']['operations'][0]['targets']=[dict(owner='opponent')]
    a=EngineEvaluator(index,rows).evaluate(p)['assessments'][0]
    assert a['mechanical_status']=='contradicted'
    assert not a['benefits']
    assert a['decision']=='reject_claim_keep_evidence'


def test_mandatory_core_and_mechanic_are_authoritative():
    index,rows,p=comparison_case()
    p['request']['strategic_intent']=dict(requested_cards=[dict(printing_id='me01-025')],
                                         requested_mechanics=[dict(name='Backfire')],constraints=['Keep my theme'])
    r=EngineEvaluator(index,rows).evaluate(p)
    assert r['request']==p['request']
    assert all(a['intent_alignment']=='outside_objective' and a['decision']=='outside_mandatory_objective' for a in r['assessments'])
    assert r['comparisons'][0]['relation']=='outside_objective'


def test_hypothesis_cannot_silently_add_resources_or_remove_costs():
    index,rows,p=comparison_case()
    p['hypotheses'][0]['starting_resources'][0]['quantity']['value']=99
    a=EngineEvaluator(index,rows).evaluate(p)['assessments'][0]
    assert a['mechanical_status']=='contradicted' and not a['benefits']


def test_historical_cards_are_research_not_playable_recommendations():
    from pokelab.complementary_retrieval import ComplementaryIndex
    from pokelab.engine_discovery import EngineDiscovery,Request,resource
    from pokelab.complementary_retrieval import RelationshipQuery as Q
    index,rows,p=comparison_case()
    for row in rows:row['standard']=0
    index=ComplementaryIndex(rows)
    p=EngineDiscovery(index).discover(Request(objective=Q('produces','card',destination_zone='hand',owner='controller'),
                      available=(resource('card','deck_top'),),include_research=True))
    assert p['hypotheses']
    r=EngineEvaluator(index,rows).evaluate(p)
    assert all(a['eligibility']=='research_only' for a in r['assessments'])
    assert all(a['decision'] in ('research_only_not_standard_playable','less_efficient_on_known_facts') for a in r['assessments'])


def test_backfire_exact_mechanic_and_intent_survive_evaluation():
    from dataclasses import replace
    from pokelab.engine_discovery import EngineDiscovery,Request,resource
    case=next(c for c in CORPUS['cases'] if c['id']=='volcanion-emboar')
    index,rows,_=corpus_case(case)
    core=next(r for r in rows if r['card']['id']=='me01-025')
    intent=dict(requested_cards=[dict(printing_id='me01-025',candidate_id=core['functional_identity'])],
                requested_mechanics=[dict(name='Backfire')],explicit_constraints=['Standard','Sustain Energy return'],
                objective='Build around the Energy-return mechanic',format='standard')
    p=EngineDiscovery(index).discover(Request(seed_printing='me01-025',strategic_intent=intent,
                available=(resource('energy_card','attached_to_this_pokemon',2,['Fire'],restrictions=['Basic']),)))
    assert p['hypotheses']
    r=EngineEvaluator(index,rows).evaluate(p)
    assert r['request']['strategic_intent']==intent
    assert all(a['intent_alignment']=='aligned' for a in r['assessments'])
    assert all(not any(b['kind']=='net_attachment_potential' for b in a['benefits']) for a in r['assessments'])
    bad=deepcopy(p);bad['request']['strategic_intent']['requested_mechanics']=[dict(name='Different Attack')]
    assert all(a['intent_alignment']=='outside_objective' for a in EngineEvaluator(index,rows).evaluate(bad)['assessments'])


def test_full_package_and_missing_metadata_do_not_penalize_stage2():
    index,rows,p=comparison_case(stage=True)
    evaluator=EngineEvaluator(index,rows)
    complex_id=p['hypotheses'][1]['id']
    a=evaluator.evaluate(p)['assessments'][1]
    assert a['dimensions']['opportunity_cost']['minimum_one_copy_slots'] is None
    r=evaluator.evaluate(p,packages={complex_id:['dev-middle','dev-base']})
    c=r['assessments'][1]['dimensions']['opportunity_cost']
    assert c['minimum_one_copy_slots']==5
    assert len(c['evolution'])==2 and all(e['supplied'] for e in c['evolution'])
    assert EngineEvaluator(index).evaluate(p)['comparisons'][0]['relation']=='retain_tradeoff_or_unresolved'


def test_order_invariance_and_keep_losers():
    index,rows,p=comparison_case()
    evaluator=EngineEvaluator(index,rows)
    r=evaluator.evaluate(p);p['hypotheses'].reverse();s=evaluator.evaluate(p)
    assert r['comparisons'][0]['preferred']==s['comparisons'][0]['preferred']
    assert {a['id']:a['decision'] for a in r['assessments']}=={a['id']:a['decision'] for a in s['assessments']}
    assert len(r['hypotheses'])==len(r['assessments'])==2


def test_approaches_are_separate_and_no_scalar_score():
    index,rows,p=comparison_case()
    results=[EngineEvaluator(index,rows).evaluate(p,approach=a) for a in APPROACHES]
    assert results[0]['comparisons'][0]['relation']=='descriptive_only'
    assert results[2]['comparisons'][0]['relation']=='known_resource_efficiency'
    assert all(r['diagnostics']['model_calls']==0 for r in results)
    assert all('score' not in json.dumps(r['assessments']) for r in results)


def test_export_byte_boundaries_and_no_mutation():
    index,rows,p=comparison_case();r=EngineEvaluator(index,rows).evaluate(p)
    # Padding is diagnostic only; production exporter counts the entire payload.
    for size in (262143,262144,262145):
        obj={'evidence':'x'*(size-len('{"evidence":""}'))}
        assert byte_size(obj)==size
        if size<=262144: assert evaluation_packet(obj)==obj
        else:
            with pytest.raises(ValueError): evaluation_packet(obj)
    obj={'required':'complete'};n=byte_size(obj)
    assert evaluation_packet(obj,existing_input_bytes=393216-n)==obj
    with pytest.raises(ValueError):evaluation_packet(obj,existing_input_bytes=393217-n)
    assert evaluation_packet(r)==r  # The simple complete comparison fits without trimming evidence.
    large=deepcopy(r);large['evidence']['additional_required_source']='x'*262144
    with pytest.raises(ValueError):evaluation_packet(large)
    assert large['evidence']['additional_required_source']=='x'*262144


def test_limits_metadata_snapshot_and_input_are_checked():
    index,rows,p=comparison_case()
    with pytest.raises(ValueError):EngineEvaluator(index,rows).evaluate(p,limits=EvaluationLimits(candidates=1))
    bad=deepcopy(rows);bad[0]['card']['name']='tamper'
    with pytest.raises(ValueError):EngineEvaluator(index,bad)
    p['snapshot_hash']='other'
    with pytest.raises(ValueError):EngineEvaluator(index,rows).evaluate(p)


@pytest.mark.parametrize('spec',HOLDOUT,ids=lambda x:x['prefix'])
def test_frozen_holdout(spec):
    # Same source oracle with unseen names and quantities; no training split reuse.
    test_source_authored_alternatives(spec)


def test_no_tournament_gate_or_value_signal():
    index,rows,p=comparison_case()
    e=EngineEvaluator(index,rows);a=e.evaluate(p)
    p['tournament_usage']={'dev-direct':100000,'dev-bridge':0}
    b=e.evaluate(p)
    assert a['assessments']==b['assessments'] and a['comparisons']==b['comparisons']


@pytest.mark.parametrize('mode',['incomplete','repeat','end_turn','no_source_support'])
def test_unsupported_actions_remain_unresolved_or_refused(mode):
    index,rows,p=comparison_case();h=p['hypotheses'][0]
    if mode=='incomplete':h['sequence']=h['sequence'][:1]
    if mode=='repeat':h['sequence']+=h['sequence'][:1]
    if mode=='end_turn':h['sequence'][0]['printing']='different-printing'
    if mode=='no_source_support':
        with pytest.raises(ValueError):EngineEvaluator(index,rows).evaluate(p,packages={h['id']:['not-in-source']})
        return
    a=EngineEvaluator(index,rows).evaluate(p)['assessments'][0]
    assert a['mechanical_status']!='supported_resource_sequence'
    assert not a['benefits']


@pytest.mark.parametrize('case',[*CASES,*FINAL_CASES],ids=lambda c:c['id'])
def test_generalizes_across_discovery_challenges_with_independent_source_ledger(case):
    from collections import Counter
    explorer,request,annotation=discovery_benchmark.build(case)
    p=explorer.discover(request,Limits(**discovery_benchmark.SPEC['limits']))
    result=EngineEvaluator(explorer.index,annotation['source_rows']).evaluate(p)
    assert result['evidence']==p['evidence']
    for h,a in zip(p['hypotheses'],result['assessments']):
        assert a['mechanical_status']!='contradicted'
        if h['flow_status']!='complete_under_stated_conditions':continue
        assert discovery_benchmark.check_sequence(h,annotation)==(True,None)
        delta=Counter()
        for step in h['sequence']:
            for flow in annotation['oracle'][step['printing']]:
                resource,types=flow['resource'],tuple(flow['types']);n=flow['quantity']
                if flow['source']:delta[(resource,flow['source'],flow['source_owner'],types)]-=n
                if flow['destination']:delta[(resource,flow['destination'],flow['destination_owner'],types)]+=n
        for benefit in a['benefits']:
            if benefit['kind']=='net_resource_access':
                key=(benefit['resource'],benefit['zone'],benefit['owner'],tuple(benefit['types']))
                assert delta[key]==benefit['quantity']
            elif benefit['kind']=='net_opponent_damage_counters':
                key=('damage_counter',benefit['zone'],'opponent',tuple(benefit['types']))
                assert delta[key]==benefit['quantity']
            else: assert benefit['kind']=='net_attachment_potential'
        # Recall as well as precision: supported hand access and opposing-counter
        # gains must be represented, not silently omitted to avoid false positives.
        for key,n in delta.items():
            resource,zone,owner,types=key
            if n>0 and ((resource=='card' and zone=='hand' and owner=='controller') or
                        (resource=='damage_counter' and owner=='opponent')):
                assert any(b['resource']==resource and b['zone']==zone and b['owner']==owner
                           and tuple(b['types'])==types and b['quantity']==n for b in a['benefits'])
        assert a['dimensions']['opportunity_cost']['actions']==len(h['sequence'])
