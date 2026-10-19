"""Orchestration: missing discriminators repair explicitly, never silently infer."""
import json
import httpx
import pytest
from test_agent_custom_contract_shape import obj
from test_agent_build_routing import novel,quality,stores,sources,setup,research,offline,cohort,install,service,custom,ask,actions,change
from test_agent_strategic_intent import engine_cards,seeded,ask as strategic_ask


def missing_type(e):
    value=obj(e);value.pop('type')
    return actions(value)


def repaired(e):
    value=obj(e);value.pop('rationale',None)
    return json.dumps(value)


def test_missing_type_is_explicitly_repaired_and_validated(novel):
    svc,calls=service(novel,[missing_type,repaired])
    before={key:path.read_bytes() for key,path in novel.paths.items()}
    result=ask(svc,'Build me a Pikachu deck')
    assert result['execution']['initial_contract_issues']==['action_discriminator_missing']
    assert result['execution']['contract_repair_calls']==1 and len(calls)==2
    assert calls[1]['selected_core']==calls[0]['selected_core']
    assert calls[1]['constraints']==calls[0]['build_constraints']
    assert result['answer']['proposal']['validation_status']=='VALIDATED'
    assert result['answer']['proposal']['total_cards']==60
    assert result['execution']['workload']=='standard' and result['execution']['output_allowance_tokens']==8192
    assert before=={key:path.read_bytes() for key,path in novel.paths.items()}


@pytest.mark.parametrize('failure,reason',[
    ('not valid JSON','contract_repair_invalid'),
    (httpx.Response(429,json={'error':{'code':429}}),'contract_repair_provider_failure'),
    (httpx.Response(200,json={'choices':[{'message':{'content':'partial'},'finish_reason':'length'}]}),'contract_repair_output_token_limit_reached'),
])
def test_failed_contract_repair_never_claims_complete(novel,failure,reason):
    svc,calls=service(novel,[missing_type,failure])
    result=ask(svc,'Build me a Pikachu deck')
    assert len(calls)==2 and result['answer']['build_failure']['reason']==reason
    assert 'proposal' not in result['answer']


def test_extended_natural_explanation_survives_answer_assessment(novel):
    text=('I would test this plan with the supplied mechanical restrictions.\n\n'*500).strip()
    assert len(text.encode())>16384
    svc,calls=service(novel,[text])
    result=ask(svc,'Explain the tradeoffs in detail.')
    assert result['status']=='answered' and len(calls)==1
    rendered='\n\n'.join(p['text'] for p in result['answer']['paragraphs'])
    assert rendered==text
    assert result['execution']['output_bytes']==len(text.encode())


def test_missing_type_repair_retains_exact_backfire_objective(engine_cards):
    svc,calls=service(engine_cards,['Backfire is the Energy-return focus.',missing_type,repaired])
    first=seeded(svc)
    result=strategic_ask(svc,"Let's build a deck around this mechanic!",first['conversation_id'],
        printing='me01-025',variant='reverse',primary_context='selected_card')
    assert len(calls)==3 and result['execution']['initial_contract_issues']==['action_discriminator_missing']
    assert calls[2]['strategic_intent']==calls[1]['strategic_intent']
    intent=calls[2]['strategic_intent']
    assert intent['requested_cards'][0]['printing_id']=='me01-025'
    assert intent['requested_mechanics'][0]['name']=='Backfire'
    assert 'Keep the Energy-return engine and avoid unrelated attackers.' in str(intent['explicit_constraints'])
    report=result['answer']['proposal']
    assert report['validation_status']=='VALIDATED' and report['total_cards']==60
    assert any(c['printing_id']=='me01-025' for c in report['cards'])
