"""Legacy compatibility is a serialization bridge, not construction authority."""
import json
import httpx
import pytest
from pokelab.agent_hybrid import normalize_legacy_construction,parse
from test_agent_capacity_integration import repaired
from test_agent_custom_contract_shape import obj
from test_agent_build_routing import novel,quality,stores,sources,setup,research,offline,cohort,install,service,custom,ask,actions,change
from test_agent_strategic_intent import engine_cards,seeded,ask as strategic_ask


def legacy(e,n=60):
    value=obj(e,n);value.pop('type')
    value['changes']=[dict(row,action='add') for row in value.pop('cards')]
    return value


@pytest.mark.parametrize('total',[45,50,53,56,59,60])
def test_explicit_legacy_build_uses_existing_completion(novel,total):
    svc,calls=service(novel,[lambda e:actions(legacy(e,total)),httpx.Response(503)])
    before={k:p.read_bytes() for k,p in novel.paths.items()}
    result=ask(svc,'Build me a Pikachu deck')
    assert result['execution']['contract_normalization']=='legacy_additions_to_generated_deck'
    assert not result['execution'].get('contract_repair_calls')
    report=result['answer']['proposal']
    assert report['validation_status']=='VALIDATED' and report['total_cards']==60
    assert before=={k:p.read_bytes() for k,p in novel.paths.items()}
    if total==60:assert len(calls)==1


@pytest.mark.parametrize('bad',[
    {'type':None},{'cards':[]},{'unknown':'operation'},
    {'changes':[]},{'changes':[{'action':'remove','candidate_id':'a','quantity':1}]},
    {'changes':[{'action':'add','card_name':'Unknown','quantity':1}]},
    *[{'changes':[{'action':'add','candidate_id':'a','quantity':q}]} for q in (True,'1',0,-1,None)],
    {'changes':[{'action':'add','candidate_id':'unknown','quantity':1}]},
    {'changes':[{'action':'add','candidate_id':'a','quantity':1}]*2},
    {'changes':[{'action':'add','candidate_id':'a','quantity':1},{'action':'oops','candidate_id':'b','quantity':1}]},
    {'changes':[{'action':'add','candidate_id':'a','quantity':1,'role':'filler'}]},
])
def test_ambiguous_legacy_shapes_are_not_normalized(bad):
    value={'changes':[{'action':'add','candidate_id':'a','quantity':1}],**bad}
    text=actions(value)
    assert normalize_legacy_construction(text,{'candidates':[{'candidate_id':'a'},{'candidate_id':'b'}]})==text


@pytest.mark.parametrize('text',[
    '<POKELAB_ACTIONS>{"changes":[],"changes":[{"action":"add","candidate_id":"a","quantity":1}]}</POKELAB_ACTIONS>',
    '<POKELAB_ACTIONS>{"changes":[{"action":"add","candidate_id":"a","quantity":1,"quantity":2}]}</POKELAB_ACTIONS>',
    actions({'changes':[{'action':'add','candidate_id':'a','quantity':1}]})*2,
    '<POKELAB_ACTIONS>{broken',
])
def test_duplicate_or_broken_wire_stays_on_repair_path(text):
    assert normalize_legacy_construction(text,{'candidates':[{'candidate_id':'a'}]})==text


def test_default_parser_does_not_gain_inferred_construction_authority():
    text=actions({'changes':[{'action':'add','candidate_id':'a','quantity':1}]})
    assert parse(text,False)[2]==['action_discriminator_missing']
    assert parse(text,True)[1].kind=='diff'


def test_malformed_legacy_routes_to_bounded_contract_repair(novel):
    def invalid(e):
        value=legacy(e);value['changes'][0]['quantity']=True
        return actions(value)
    svc,calls=service(novel,[invalid,repaired])
    result=ask(svc,'Build me a Pikachu deck')
    assert len(calls)==2 and result['execution']['contract_repair_calls']==1
    assert 'contract_normalization' not in result['execution']
    assert result['answer']['proposal']['validation_status']=='VALIDATED'


def test_discussion_cannot_normalize_a_legacy_new_deck(novel):
    svc,calls=service(novel,[actions({'changes':[dict(action='add',candidate_id='untrusted',quantity=60)]})])
    result=ask(svc,'What does Pikachu do?')
    assert result['status']=='invalid_answer_contract' and len(calls)==1
    assert 'contract_normalization' not in result.get('execution',{})
    assert not ((result.get('answer') or {}).get('proposal') or {}).get('validation_status')=='VALIDATED'


def test_legacy_backfire_build_preserves_intent_and_exact_printing(engine_cards):
    svc,calls=service(engine_cards,['Backfire returns Fire Energy.',lambda e:actions(legacy(e))])
    first=seeded(svc)
    result=strategic_ask(svc,"Let's build a deck around this mechanic!",first['conversation_id'],
        printing='me01-025',variant='reverse',primary_context='selected_card')
    intent=calls[1]['strategic_intent']
    assert intent['requested_cards'][0]['printing_id']=='me01-025'
    assert intent['requested_mechanics'][0]['name']=='Backfire'
    assert 'Keep the Energy-return engine and avoid unrelated attackers.' in str(intent['explicit_constraints'])
    report=result['answer']['proposal']
    assert report['validation_status']=='VALIDATED' and report['total_cards']==60
    assert any(c['printing_id']=='me01-025' for c in report['cards'])
    assert len(calls)==2 and 'contract_repair_calls' not in result['execution']


@pytest.mark.parametrize('violation',['copies','identity','printing','ace_spec'])
def test_normalization_does_not_override_hard_validation(novel,violation):
    def invalid(e):
        value=legacy(e)
        if violation=='copies':value['changes'][0]['quantity']=30
        elif violation=='identity':value['changes'][0]['candidate_id']='not-in-sandbox'
        elif violation=='printing':value['changes'][0]['printing_id']='not-a-printing'
        else:
            ace=next((r for r in e['candidate_sandbox']['candidates'] if r['ace_spec']),None)
            assert ace is not None
            value['changes'].append(dict(action='add',candidate_id=ace['candidate_id'],quantity=2))
        return actions(value)
    svc,calls=service(novel,[invalid,httpx.Response(503)])
    result=ask(svc,'Build me a Pikachu deck')
    report=result.get('answer',{}).get('proposal') or {}
    # Ordinary validators may repair a bad proposal; only a legal exact60 may
    # ever be promoted. Otherwise the controlled provider failure stays safe.
    if report.get('validation_status')=='VALIDATED':
        assert report['total_cards']==60
        assert all(c.get('printing_id')!='not-a-printing' for c in report['cards'])
        assert all(c['quantity']<=4 for c in report['cards'] if c['category']!='Energy')
    else:assert result.get('answer',{}).get('build_failure') or report.get('validation_status')!='VALIDATED'
