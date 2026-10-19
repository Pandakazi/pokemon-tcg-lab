"""Production conversation routing, construction, repair and artifact preservation."""
from copy import deepcopy
import json
import sqlite3
import httpx
import pytest
from pokelab.agent_research import ResearchRequest
from test_agent_build_routing import novel,quality,stores,sources,setup,research,offline,cohort,install,service,custom,ask,actions,change
from test_agent_strategic_intent import engine_cards,seeded,ask as strategic_ask
from test_agent_custom_contract_shape import obj
from test_professor_engine_plan import energy_case,base,trainer
from pokelab.agent_deck_proposals import Candidate,Proposal,evaluate
from pokelab.agent_context_sources import Sources
from pokelab.agent_generated_changes import compose,change_set


@pytest.fixture
def m6_cards(engine_cards):
    cards=[]
    for kind,stage in [('Fire',True),('Water',False),('Metal',True)]:
        rows,_=energy_case(kind,stage=stage)
        cards.extend(r['card'] for r in rows)
    attack=dict(name='Practice',cost=['Fire'],damage=20)
    cards += [base('counter',types=['Fire'],attacks=[attack],abilities=[dict(name='Counter Setup',effect='Place 3 damage counters on 1 of your Pokémon.')]),
        trainer('counter-move',"Move 3 damage counters from 1 of your Pokémon to 1 of your opponent's Pokémon."),
        base('mill',types=['Fire'],attacks=[attack],abilities=[dict(name='Mill Setup',effect='Discard the top 1 card of your deck.')]),
        trainer('recover','Put 1 card from your discard pile into your hand.')]
    install(engine_cards,cards)
    return engine_cards


def complete(e,total=60):
    value=obj(e);counts={r['candidate_id']:r['quantity'] for r in value['cards']}
    minima={r['candidate_id']:r['minimum'] for r in e['engine_plan']['required_components']}
    for key,n in minima.items():counts[key]=max(counts.get(key,0),n)
    candidates={r['candidate_id']:r for r in e['candidate_sandbox']['candidates']}
    # Remove only surplus copies, preferring excess Energy; never remove a plan
    # requirement. This is a controlled model stub, not production deck strategy.
    for key in sorted(counts,key=lambda k:(not candidates[k]['basic_energy'],k)):
        cut=min(counts[key]-minima.get(key,0),max(0,sum(counts.values())-total))
        counts[key]-=cut
    assert sum(counts.values())==total
    value['cards']=[dict(candidate_id=k,quantity=n) for k,n in counts.items() if n]
    return value


@pytest.mark.parametrize('printing,mechanic',[
    ('m6-root-Fire','Return Pulse'),('m6-root-Water','Return Pulse'),('m6-root-Metal','Return Pulse'),
    ('m6-counter','Counter Setup'),('m6-mill','Mill Setup'),('me01-025','Backfire')])
def test_actual_workflow_selects_supports_and_retains_plan(m6_cards,printing,mechanic):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e))])
    before={k:p.read_bytes() for k,p in m6_cards.paths.items()}
    result=strategic_ask(svc,'Build a Standard deck around this card and its '+mechanic+' mechanic.',printing=printing,primary_context='selected_card')
    assert len(calls)==1,result
    assert result.get('answer') is not None,{k:v for k,v in result.items() if k not in ('envelope',)}
    assert 'proposal' in result['answer'],result['answer']
    plan=calls[0]['engine_plan'];report=result['answer']['proposal']
    assert plan['selected_hypothesis_id'] is not None
    assert report['validation_status']=='VALIDATED' and report['total_cards']==60
    assert result['answer']['engine_verification']['status']=='conditionally_supported'
    assert report['engine_plan']==plan
    assert any(r['printing_id']==printing for r in report['cards'])
    held=svc.conversations.get(result['conversation_id'])['artifacts']['generated_deck']['report']
    assert held['engine_plan']==plan and held['engine_verification']==report['engine_verification']
    assert set(r['candidate_id'] for r in plan['required_components'])<=set(r['candidate_id'] for r in report['cards'])
    assert before=={k:p.read_bytes() for k,p in m6_cards.paths.items()}
    assert 'guaranteed' not in ' '.join(p['text'] for p in result['answer']['paragraphs'])


@pytest.mark.parametrize('mode',['serialization','missing_package','underfilled','failed_repair'])
def test_same_engine_plan_survives_all_construction_repairs(m6_cards,mode):
    def initial(e):
        if mode=='serialization':return 'Engine idea, without a structured artifact.'
        if mode=='underfilled':return actions(complete(e,57))
        return actions(obj(e))  # legal-sized list omits the required setup engine
    def repair(e):
        assert e['engine_plan']['mandatory_cards'][0]['printing_id']=='me01-025'
        if mode=='failed_repair':return httpx.Response(503)
        if mode=='serialization':
            value=complete(e);value.pop('rationale',None)
            return json.dumps(value)
        if mode=='underfilled':
            energy=next(r for r in e['candidate_sandbox']['candidates'] if r['basic_energy'])
            return actions(dict(type='generated_deck_completion',adds=[dict(candidate_id=energy['candidate_id'],quantity=3)],removes=[]))
        return actions(complete(e))
    svc,calls=service(m6_cards,[initial,repair])
    result=strategic_ask(svc,'Build around this card and Backfire. Keep the Energy-return mechanic.',printing='me01-025',primary_context='selected_card')
    assert len(calls)==2,result
    assert calls[0]['engine_plan']==calls[1]['engine_plan']
    report=result['answer']['proposal']
    if mode=='failed_repair':
        assert report['validation_status']!='VALIDATED'
        assert result['answer']['completion']['status']=='incomplete'
        assert result['answer']['engine_verification']['status']=='not_verified'
    else:
        assert report['validation_status']=='VALIDATED' and report['total_cards']==60
        assert result['answer']['engine_verification']['status']=='conditionally_supported'


def test_failed_additive_provider_uses_strategy_preserving_local_completion(m6_cards):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e,57)),httpx.Response(503)])
    result=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    report=result['answer']['proposal']
    assert report['validation_status']=='VALIDATED' and report['total_cards']==60
    assert report['engine_plan']==calls[0]['engine_plan']
    assert result['answer']['engine_verification']['status']=='conditionally_supported'


def test_unrelated_new_build_does_not_inherit_an_engine(m6_cards):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e)),custom])
    first=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    second=ask(svc,'Build me a Pikachu deck',first['conversation_id'])
    assert len(calls)==2 and 'engine_plan' not in calls[1]
    assert 'engine_plan' not in second['answer']['proposal']
    assert second['answer']['proposal']['validation_status']=='VALIDATED'


def test_engine_certainty_is_server_owned_and_recount_keeps_labels(m6_cards):
    svc,calls=service(m6_cards,[lambda e:'This is a guaranteed infinite loop. '+actions(complete(e))])
    result=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    assert 'engine_certainty_claim_withheld' in result['answer']['notices']
    assert not any('guaranteed infinite loop' in p['text'] for p in result['answer']['paragraphs'])
    again=ask(svc,'Recount that deck.',result['conversation_id'])
    assert again['answer']['proposal']['engine_verification']['status']=='conditionally_supported'
    assert len(calls)==1


def test_discussion_preserves_plan_without_constructing_again(m6_cards):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e)),'I would test the setup carefully.'])
    first=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    original=deepcopy(svc.conversations.get(first['conversation_id'])['artifacts']['generated_deck'])
    second=ask(svc,'Explain how this deck works.',first['conversation_id'])
    assert calls[1]['engine_plan']==calls[0]['engine_plan']
    assert svc.conversations.get(first['conversation_id'])['artifacts']['generated_deck']==original
    assert second['status']=='answered'


@pytest.mark.parametrize('remove_engine',[False,True])
def test_local_apply_revalidates_engine_requirements(m6_cards,remove_engine):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e))])
    first=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    key=first['conversation_id'];history=svc.conversations.get(key);artifact=deepcopy(history['artifacts']['generated_deck'])
    report=first['answer']['proposal'];plan=report['engine_plan']
    counts={r['candidate_id']:r['quantity'] for r in report['cards']}
    required={r['candidate_id'] for r in plan['required_components']}
    candidates=report['candidate_sandbox']['candidates']
    if remove_engine:
        cut=next(r for r in plan['required_components'] if r['candidate_id']!=plan['mandatory_cards'][0]['candidate_id'] and not r['candidate_id'].startswith('deck-basic-energy:'))
        cut_key=cut['candidate_id'];n=counts[cut_key]
    else:
        cut_key=next(r['candidate_id'] for r in candidates if r['basic_energy'] and counts.get(r['candidate_id'],0)>4);n=1
    addition=next(r for r in candidates if r['category']=='Trainer' and not r['ace_spec'] and r['candidate_id'] not in required and counts.get(r['candidate_id'],0)+n<=4)
    proposal=Proposal(kind='diff',removes=(Candidate(candidate_id=cut_key,quantity=n),),adds=(Candidate(candidate_id=addition['candidate_id'],quantity=n),))
    full=compose(artifact,proposal)
    preview,_,_=evaluate(full,(),Sources(**m6_cards.paths),ResearchRequest(scope='conversation',question='Make those changes.'),first['envelope'])
    history['artifacts']['proposed_change_set']=change_set(artifact,proposal,preview)
    before={k:p.read_bytes() for k,p in m6_cards.paths.items()}
    result=ask(svc,'Make those changes.',key)
    if remove_engine:
        assert preview['validation_status']=='NEEDS_REPAIR'
        assert svc.conversations.get(key)['artifacts']['generated_deck']==artifact
    else:
        assert result['answer']['proposal']['validation_status']=='VALIDATED'
        assert result['answer']['engine_plan']==plan
        assert result['answer']['engine_verification']['status']=='conditionally_supported'
    assert before=={k:p.read_bytes() for k,p in m6_cards.paths.items()}
    assert len(calls)==1


def test_unrelated_card_discussion_does_not_receive_an_old_engine_plan(m6_cards):
    svc,calls=service(m6_cards,[lambda e:actions(complete(e)),'I would look at its printed attack.'])
    first=strategic_ask(svc,'Build around this card and Backfire.',printing='me01-025')
    result=strategic_ask(svc,'Tell me about this card.',first['conversation_id'],printing='water-focus',primary_context='selected_card')
    assert 'engine_plan' not in calls[1]
    assert result['status']=='answered'


def test_noncanonical_exact_printing_survives_real_resolution(m6_cards):
    rows,_=energy_case('Fire',stage=True)
    alternate=dict(rows[0]['card'],id='m6-alternate-Fire')
    install(m6_cards,[alternate])
    with sqlite3.connect(m6_cards.paths['cards']) as db:
        key=db.execute('SELECT functional_id FROM gameplay_printings WHERE printing_id=?',(alternate['id'],)).fetchone()[0]
        canonical=db.execute('SELECT canonical_printing FROM gameplay_functions WHERE id=?',(key,)).fetchone()[0]
    selected=next(p for p in ('m6-root-Fire','m6-alternate-Fire') if p!=canonical)
    svc,calls=service(m6_cards,[lambda e:actions(complete(e))])
    result=strategic_ask(svc,'Build around this exact card and Return Pulse.',printing=selected,primary_context='selected_card')
    report=result['answer']['proposal']
    assert report['validation_status']=='VALIDATED'
    assert next(r for r in report['cards'] if r['candidate_id']==key)['printing_id']==selected
    assert report['engine_plan']['mandatory_cards'][0]['printing_id']==selected
