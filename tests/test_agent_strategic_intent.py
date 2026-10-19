"""Professor M1 production orchestration regressions; fake providers only."""
from copy import deepcopy
import json
import pytest
from pokelab.agent_research import ResearchRequest
from test_agent_build_routing import stores,quality,cohort,novel,service,custom,install
from test_card_pool_research import sources,setup,research,offline

REQUESTS=[
 'Build me a deck that revolves around this type of engine.',
 'Lets build a deck around this mechanic!',
 'OK lets do it. Build me a standard deck and then we can look at what to add or remove',
]


def preserved(envelope,objective):
    from pokelab.agent_consensus import build_request
    from pokelab.agent_deck_proposals import lifecycle
    assert build_request(objective) and lifecycle(objective)=='FINALIZE'
    intent=envelope['strategic_intent']
    assert intent['objective']==objective
    assert intent['requested_cards'][0]['printing_id']=='me01-025'
    assert intent['requested_mechanics'][0]['name']=='Backfire'
    assert intent['requested_mechanics'][0]['effect']=='Put 2 {R} Energy attached to this Pokémon into your hand.'
    assert any('Keep the Energy-return engine and avoid unrelated attackers.' in q for q in intent['explicit_constraints'])
    assert envelope['selected_core']['printing_id']=='me01-025'
    if envelope.get('version')=='pokelab-conversation-v1':
        assert envelope['lifecycle']=='FINALIZE'
        if envelope.get('generation'):assert envelope['selected_core']['candidate_id'] in envelope['generation']['requested_core_ids']


def seeded(svc):
    return ask(svc,'Explain Backfire. Keep the Energy-return engine and avoid unrelated attackers.',printing='me01-025',variant='reverse',primary_context='selected_card')


@pytest.mark.parametrize('question',REQUESTS+[
 "Sure, let's put together a deck around this engine.",
 'Could you construct a deck around that mechanic?',
 'Sounds good. Please assemble a Standard deck.',
 'Yes, now build me a deck around this card.',
 'Please create a deck around this engine; afterward we can replace some cards.',
])
def test_corrective_independent_construction(engine_cards,question):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom]);first=seeded(svc)
    result=ask(svc,question,first['conversation_id'])
    preserved(calls[-1],question)
    assert calls[-1]['new_build']
    core=next(r for r in result['answer']['proposal']['cards'] if r['canonical_name']=='Volcanion')
    assert core['printing_id']=='me01-025'


@pytest.mark.parametrize('attached',[False,True])
def test_corrective_sequential_construction(engine_cards,attached):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom,custom,custom]);first=seeded(svc);key=first['conversation_id']
    before={k:p.read_bytes() for k,p in engine_cards.paths.items()}
    for question in REQUESTS:
        result=ask(svc,question,key,printing='me01-025' if attached else None,**(dict(variant='reverse',primary_context='selected_card') if attached else {}));preserved(calls[-1],question)
        assert calls[-1]['new_build'] and result['conversation_id']==key
        assert svc.conversations.get(key)['strategic_intent']['objective']==question
    assert before=={k:p.read_bytes() for k,p in engine_cards.paths.items()}


@pytest.mark.parametrize('question',REQUESTS)
def test_corrective_attached_selected_card_keeps_mandatory_engine(engine_cards,question):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom]);first=seeded(svc)
    result=ask(svc,question,first['conversation_id'],printing='me01-025',variant='reverse',primary_context='selected_card')
    preserved(calls[-1],question)
    assert calls[-1]['selected']==dict(printing='me01-025',variant='reverse')


@pytest.mark.parametrize('question',REQUESTS)
@pytest.mark.parametrize('repair_kind',['serialization','completion'])
def test_corrective_all_requests_keep_requirements_through_repair(engine_cards,question,repair_kind):
    def partial(e):
        preserved(e,question)
        data=json.loads(custom(e).split('<POKELAB_ACTIONS>')[1].split('</POKELAB_ACTIONS>')[0])
        data['cards'][-1]['quantity']-=2
        return '<POKELAB_ACTIONS>'+json.dumps(data)+'</POKELAB_ACTIONS>'
    def repair(e):
        preserved(e,question)
        if repair_kind=='serialization':
            data=json.loads(custom(e).split('<POKELAB_ACTIONS>')[1].split('</POKELAB_ACTIONS>')[0])
            return json.dumps(dict(type='generated_deck',cards=data['cards']))
        energy=next(r for r in e['candidate_sandbox']['candidates'] if r['basic_energy'])
        return '<POKELAB_ACTIONS>'+json.dumps(dict(type='generated_deck_completion',adds=[dict(candidate_id=energy['candidate_id'],quantity=2)],removes=[]))+'</POKELAB_ACTIONS>'
    svc,calls=service(engine_cards,['Backfire is the focus.','I would test setup.' if repair_kind=='serialization' else partial,repair]);first=seeded(svc)
    result=ask(svc,question,first['conversation_id'])
    assert len(calls)==3 and result['answer']['proposal']['total_cards']==60
    assert svc.conversations.get(first['conversation_id'])['strategic_intent']['objective']==question


@pytest.mark.parametrize('question',[
 'What if we built a Standard deck around this mechanic?',
 'How would you build a Standard deck around Backfire?',
 "Don't build a deck yet. Explain this engine.",
 'Can we make it better?',
 'Discuss whether a complete legal deck would work.',
])
def test_corrective_discussion_is_not_construction(engine_cards,question):
    from pokelab.agent_consensus import build_request
    from pokelab.agent_deck_proposals import lifecycle
    svc,calls=service(engine_cards,['Backfire is the focus.','I would discuss its setup.']);first=seeded(svc)
    result=ask(svc,question,first['conversation_id'])
    assert not build_request(question) and lifecycle(question)=='EXPLORE'
    assert not calls[-1]['new_build'] and not calls[-1].get('generation') and not calls[-1].get('strategic_intent')
    assert 'proposal' not in result['answer']


@pytest.mark.parametrize('question',['OK. Build me an Imaginarymon deck.',"Sure, let's build a Fixture Water deck.",'We discussed Volcanion and Backfire. Build me a Fixture Water deck.'])
@pytest.mark.parametrize('attached',[False,True])
def test_corrective_unrelated_prefaced_build_does_not_inherit(engine_cards,question,attached):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom]);first=seeded(svc)
    result=ask(svc,question,first['conversation_id'],printing='me01-025' if attached else None)
    envelope=result['envelope']
    assert not envelope.get('strategic_intent')
    assert not envelope.get('selected_core') or envelope['selected_core']['canonical_name']!='Volcanion'


@pytest.mark.parametrize('question',[REQUESTS[1],"OK. Build around this engine."])
def test_corrective_missing_reference_asks_without_provider(engine_cards,question):
    svc,calls=service(engine_cards,['must not call']);result=ask(svc,question)
    assert not calls and 'Which card or engine' in result['answer']['paragraphs'][0]['text']


def test_corrective_finalization_entry_binds_discussed_engine(engine_cards):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom]);first=seeded(svc)
    result=ask(svc,'Give me the PTCGL list.',first['conversation_id'])
    assert calls[-1]['strategic_intent']['objective']=='Give me the PTCGL list.'
    assert calls[-1]['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'
    assert calls[-1]['selected_core']['printing_id']=='me01-025'
    assert result['answer']['proposal']['total_cards']==60


@pytest.mark.parametrize('question',[REQUESTS[2],'Sure. Please build me a Standard deck.'])
def test_corrective_new_named_objective_clears_old_engine(engine_cards,question):
    svc,calls=service(engine_cards,['Backfire is the focus.',custom,custom]);first=seeded(svc)
    named=ask(svc,'Build me a Fixture Water deck.',first['conversation_id'])
    result=ask(svc,question,first['conversation_id'])
    assert calls[-1]['strategic_intent']['requested_cards'][0]['name']=='Fixture Water'
    assert all(r['canonical_name']!='Volcanion' for r in result['answer']['proposal']['cards'])


@pytest.mark.parametrize('question',['What if we built a Standard deck?','Could we make it better?','Do not build a deck yet.','Please do not build anything.','Explain how to finalize a deck.','Please do not finalize yet.','How would you make this tournament legal?'])
def test_corrective_classifier_agreement_for_discussion(question):
    from pokelab.agent_consensus import build_request
    from pokelab.agent_deck_proposals import lifecycle
    assert not build_request(question) and lifecycle(question)=='EXPLORE'


@pytest.fixture
def engine_cards(quality):
    stores,_=quality
    base=dict(category='Pokemon',stage='Basic',hp=130,types=['Fire'],regulationMark='I',legal={'standard':True},variants={'normal':True,'reverse':True})
    install(stores,[dict(base,id='me01-025',name='Volcanion',attacks=[dict(name='Singe',cost=['Fire'],effect="Your opponent's Active Pokémon is now Burned."),dict(name='Backfire',cost=['Fire','Fire','Colorless'],damage=130,effect='Put 2 {R} Energy attached to this Pokémon into your hand.')]),
                   dict(base,id='other-volcanion',name='Volcanion',hp=300,attacks=[dict(name='Other Plan',cost=['Fire'],damage=300)]),
                   dict(base,id='water-focus',name='Fixture Water',types=['Water'],attacks=[dict(name='Return Current',cost=['Water'],damage=80,effect='Put 2 {W} Energy attached to this Pokémon into your hand.')])])
    return stores


def ask(svc,q,key=None,printing=None,**extra):
    return svc.run(ResearchRequest(scope='conversation',question=q,conversation_id=key,printing=printing,**extra))


@pytest.mark.parametrize('followup',["Build me a deck that revolves around this type of engine","let's build one",'lets build one','Build around this engine.'])
def test_discussion_becomes_exact_core_construction_without_prose_authority(engine_cards,followup):
    svc,calls=service(engine_cards,['I would test an imaginary attachment engine.',custom])
    before={k:p.read_bytes() for k,p in engine_cards.paths.items()}
    first=ask(svc,'Explain Backfire. Keep the concept and avoid unrelated attackers.',printing='me01-025',variant='reverse',primary_context='selected_card')
    result=ask(svc,followup,first['conversation_id'])
    envelope=calls[-1];intent=envelope['strategic_intent']
    assert result['status']=='answered' and result['answer']['proposal']['total_cards']==60
    assert envelope['new_build'] and envelope['lifecycle']=='FINALIZE' and envelope['history']==[]
    assert envelope['selected']==dict(printing='me01-025',variant='reverse')
    assert envelope['selected_core']['canonical_name']=='Volcanion'
    assert envelope['selected_core']['printing_id']=='me01-025'
    assert intent['objective']==followup and intent['format']=='standard'
    assert intent['requested_mechanics'][0]['name']=='Backfire'
    assert intent['requested_mechanics'][0]['effect']=='Put 2 {R} Energy attached to this Pokémon into your hand.'
    assert 'imaginary' not in str(intent)
    assert 'Explain Backfire. Keep the concept and avoid unrelated attackers.' in intent['explicit_constraints']
    assert envelope['generation']['fallback_reason']=='user_engine_objective'
    assert svc.conversations.get(result['conversation_id'])['strategic_intent']==intent
    assert before=={k:p.read_bytes() for k,p in engine_cards.paths.items()}


def test_named_component_uses_selected_printing_not_stronger_same_name(engine_cards):
    svc,calls=service(engine_cards,[custom])
    result=ask(svc,'Build around Volcanion and its Backfire attack.',printing='me01-025')
    assert result['envelope']['strategic_intent']['requested_cards'][0]['printing_id']=='me01-025'
    assert result['envelope']['selected_core']['printing_id']=='me01-025'


def test_named_component_without_selection_resolves_from_printed_catalog(engine_cards):
    svc,calls=service(engine_cards,[custom])
    result=ask(svc,"Build around Volcanion's Backfire attack.")
    assert calls[-1]['selected_core']['canonical_name']=='Volcanion'
    assert calls[-1]['strategic_intent']['requested_cards'][0]['printing_id']=='me01-025'
    assert result['answer']['proposal']['total_cards']==60


def test_no_special_case_for_reference_card(engine_cards):
    svc,calls=service(engine_cards,['Consider its setup.',custom])
    first=ask(svc,'Explain Return Current.',printing='water-focus')
    result=ask(svc,'Build around this engine.',first['conversation_id'])
    assert calls[-1]['selected_core']['canonical_name']=='Fixture Water'
    assert calls[-1]['strategic_intent']['requested_mechanics'][0]['name']=='Return Current'


def test_unknown_referent_clarifies_locally_without_constructing(engine_cards):
    svc,calls=service(engine_cards,['must not call'])
    result=ask(svc,"let's build one")
    assert not calls and 'Which card or engine' in result['answer']['paragraphs'][0]['text']
    assert 'proposal' not in result['answer']


def test_new_named_build_does_not_inherit_previous_engine(engine_cards):
    svc,calls=service(engine_cards,['Consider its setup.','must not call'])
    first=ask(svc,'Explain Backfire.',printing='me01-025')
    result=ask(svc,'Build me an Imaginarymon deck.',first['conversation_id'],printing='me01-025')
    assert len(calls)==1 and not result['envelope'].get('strategic_intent') and not result['envelope'].get('selected_core')


def test_active_deck_context_does_not_promote_supporting_card(engine_cards):
    svc,calls=service(engine_cards,['must not call'])
    result=ask(svc,'Build around this engine.',printing='me01-025',primary_context='active_deck',include_deck=True,revision=7)
    assert not calls and 'Which card or engine' in result['answer']['paragraphs'][0]['text']


def test_clear_or_switch_subject_never_retains_wrong_card(engine_cards):
    svc,calls=service(engine_cards,['Consider setup.','Consider setup.',custom])
    first=ask(svc,'Explain Backfire.',printing='me01-025')
    second=ask(svc,'Explain Return Current.',first['conversation_id'],printing='water-focus')
    result=ask(svc,"let's build one",second['conversation_id'])
    assert calls[-1]['selected_core']['canonical_name']=='Fixture Water'
    assert 'Backfire' not in str(calls[-1]['strategic_intent'])


def test_engine_intent_survives_generated_discussion_without_artifact_mutation(engine_cards):
    svc,calls=service(engine_cards,[custom,'I would test recovery.'])
    first=ask(svc,'Build around this card and Backfire.',printing='me01-025')
    history=svc.conversations.get(first['conversation_id']);before=deepcopy(history['artifacts']);intent=deepcopy(history['strategic_intent'])
    second=ask(svc,'Critique this deck.',first['conversation_id'])
    assert second['status']=='answered' and calls[-1]['strategic_intent']==intent
    assert svc.conversations.get(first['conversation_id'])['artifacts']==before


def test_transcript_reference_retains_discussed_name_but_not_model_effect(engine_cards):
    svc,calls=service(engine_cards,['Backfire can be a useful starting point. Its imaginary unlimited attachment is a hypothesis.',custom])
    first=ask(svc,'Why would I run this card?',printing='me01-025')
    result=ask(svc,'Build me a deck that revolves around this type of engine',first['conversation_id'])
    intent=calls[-1]['strategic_intent']
    assert intent['mechanic_selection']=='discussed_printed_components'
    assert intent['requested_mechanics'][0]['name']=='Backfire'
    assert intent['requested_mechanics'][0]['effect']=='Put 2 {R} Energy attached to this Pokémon into your hand.'
    assert 'imaginary' not in str(intent)


def test_expanded_requirement_is_not_silently_converted(engine_cards):
    svc,calls=service(engine_cards,['Consider this historical concept.'])
    first=ask(svc,'Discuss Backfire for an Expanded deck.',printing='me01-025')
    result=ask(svc,"let's build one",first['conversation_id'])
    assert len(calls)==1 and 'retained Expanded constraint' in result['answer']['paragraphs'][0]['text']
    assert 'proposal' not in result['answer']


def test_named_consensus_still_has_no_model_or_inherited_intent(cohort):
    svc,calls=service(cohort,['must not call'])
    result=ask(svc,'Make me a Dragapult deck')
    assert not calls and result['answer']['proposal']['build_mode']=='consensus'
    assert not result['envelope'].get('strategic_intent')


def test_intent_is_kept_when_context_budget_refuses(engine_cards,monkeypatch):
    import pokelab.agent_conversation as c
    monkeypatch.setattr(c,'CONTEXT_BYTES',1)
    svc,calls=service(engine_cards,['must not call'])
    result=ask(svc,'Build around this card and Backfire.',printing='me01-025')
    assert not calls and result['answer']['build_failure']['reason']=='required_context_overflow'
    assert svc.conversations.get(result['conversation_id'])['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'


def test_intent_survives_first_build_completion_repair(engine_cards):
    def partial(e):
        text=custom(e);prose,block=text.split('<POKELAB_ACTIONS>')
        data=json.loads(block.split('</POKELAB_ACTIONS>')[0]);data['cards'][-1]['quantity']-=2
        return prose+'<POKELAB_ACTIONS>'+json.dumps(data)+'</POKELAB_ACTIONS>'
    def fill(e):
        assert e['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'
        energy=next(r for r in e['candidate_sandbox']['candidates'] if r['basic_energy'])
        return '<POKELAB_ACTIONS>'+json.dumps(dict(type='generated_deck_completion',adds=[dict(candidate_id=energy['candidate_id'],quantity=2)],removes=[]))+'</POKELAB_ACTIONS>'
    svc,calls=service(engine_cards,[partial,fill])
    result=ask(svc,'Build around this card and Backfire.',printing='me01-025')
    assert len(calls)==2 and result['answer']['proposal']['total_cards']==60
    assert svc.conversations.get(result['conversation_id'])['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'


def test_serialization_repair_receives_original_constraints(engine_cards):
    def repair(e):
        assert e['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'
        block=custom(e).split('<POKELAB_ACTIONS>')[1].split('</POKELAB_ACTIONS>')[0]
        data=json.loads(block)
        return json.dumps(dict(type=data['type'],cards=data['cards']))
    svc,calls=service(engine_cards,['I would test its setup.',repair])
    result=ask(svc,'Build around this card and Backfire. Avoid unrelated attackers.',printing='me01-025')
    assert len(calls)==2 and result['answer']['proposal']['total_cards']==60
    assert 'Avoid unrelated attackers.' in calls[1]['strategic_intent']['objective']


def test_build_confirmation_preserves_existing_gameplay_choice(novel):
    svc,calls=service(novel,[custom])
    first=ask(svc,'Build me Mega Lopunny ex')
    selected=deepcopy(svc.conversations.get(first['conversation_id'])['artifacts']['selected_core'])
    result=ask(svc,"let's build one",first['conversation_id'])
    assert calls[-1]['selected_core']['candidate_id']==selected['candidate_id']
    assert result['answer']['proposal']['total_cards']==60
