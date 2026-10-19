import json
import pytest
from pydantic import ValidationError
from pokelab.agent_research import ResearchRequest
from test_agent_conversation import sources, setup, research, offline, service, request

@pytest.mark.parametrize('context,extra',[
    ('selected_card',{}),('active_deck',{}),
    ('active_deck',{'include_deck':True}),
])
def test_primary_requires_real_object(context,extra):
    with pytest.raises(ValidationError):
        ResearchRequest(scope='conversation',question='Explain',primary_context=context,**extra)

def test_context_switch_keeps_session_and_authoritative_objects_read_only(sources):
    before={key:path.read_bytes() for key,path in sources.paths.items()}
    svc,calls=service(sources)
    first=svc.run(request('What does this card do?',primary_context='selected_card',printing='me02.5-016',variant='normal',include_deck=True,revision=7))
    assert first['status']=='answered',first
    second=svc.run(request('What would you change?',primary_context='active_deck',printing='me02.5-016',variant='normal',include_deck=True,revision=7,conversation_id=first['conversation_id']))
    assert second['status']=='answered',second
    assert second['conversation_id']==first['conversation_id']
    for call,primary in zip(calls,['selected_card','active_deck']):
        envelope=json.loads(call['messages'][1]['content'])
        assert envelope['primary_context']==primary
        assert envelope['selected']=={'printing':'me02.5-016','variant':'normal'}
        assert envelope['revision']==7
        assert any(e['id']=='active-deck' for e in envelope['evidence'])
    assert before=={key:path.read_bytes() for key,path in sources.paths.items()}

def test_nonconversation_rejects_primary_context():
    with pytest.raises(ValidationError):
        ResearchRequest(scope='card_pool_research',question='Explain',printing='me02.5-016',primary_context='selected_card')

@pytest.mark.parametrize('extra',[{'printing':'me02.5-016'},{'include_deck':True,'revision':7}])
def test_general_mode_rejects_attached_objects(extra):
    with pytest.raises(ValidationError):
        request(primary_context='general',**extra)

def test_general_followup_uses_existing_session_without_active_objects(sources):
    svc,calls=service(sources)
    first=svc.run(request('What does this card do?',primary_context='selected_card',printing='me02.5-016',include_deck=True,revision=7))
    second=svc.run(request('How do I start playing?',primary_context='general',conversation_id=first['conversation_id']))
    assert second['status']=='answered',second
    assert second['conversation_id']==first['conversation_id']
    envelope=json.loads(calls[-1]['messages'][1]['content'])
    assert envelope['primary_context']=='general'
    assert envelope['selected'] is None and envelope['revision'] is None
    assert not any(e['id']=='active-deck' for e in envelope['evidence'])
