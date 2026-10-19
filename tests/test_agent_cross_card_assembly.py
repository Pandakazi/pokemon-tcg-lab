"""Real source assembly and binding, using frozen actual cards and mock transport."""
from copy import deepcopy
import json
import sqlite3
import pytest
from tcg_lab.card_db import SQLiteCards
from pokelab.agent_context_sources import Sources
from pokelab.agent_research import ResearchRequest
from pokelab import agent_conversation as conversation
from pokelab.agent_strategic_intent import bind
from test_agent_deck_proposals import stores
from test_card_pool_research import sources,setup,research,offline
from test_agent_deck_completion import service
from test_agent_cross_card_context import RECORDS,MECHANICS
from test_agent_consensus import cohort,quality


@pytest.fixture
def cross_sources(stores):
    catalog=SQLiteCards(stores.paths['cards'])
    for record in RECORDS:
        c=record['card'];catalog.put(dict(set={'id':'cross-card-fixture'},localId=c['id'],**c))
    with sqlite3.connect(stores.paths['cards']) as db:
        db.executemany("UPDATE cards SET game='tcg' WHERE id=?",[(r['card']['id'],) for r in RECORDS])
    return Sources(**stores.paths)


@pytest.mark.parametrize('mode',['new','modify','followup'])
def test_actual_source_assembly_across_all_cards(cross_sources,mode):
    for record in RECORDS:
        card=record['card'];history=dict(turns=[],printings=[],artifacts={})
        question='Build a Standard deck around this exact card.' if mode=='new' else 'What changes would help my active deck use this card?' if mode=='modify' else 'Explain this exact card and all of its mechanical requirements.'
        with sqlite3.connect(cross_sources.paths['workspace']) as db:revision=db.execute('SELECT revision FROM workspace WHERE id=1').fetchone()[0]
        req=ResearchRequest(scope='conversation',question=question,printing=card['id'],primary_context='selected_card',
            include_deck=True,revision=revision)
        e=conversation.context(req,cross_sources,history)
        selected=next(f for f in e['evidence'] if f.get('printing')==card['id'])
        assert e['selected']['printing']==card['id']
        for field in MECHANICS:
            if field in card:assert selected['value'].get(field)==card[field],(mode,card['id'],field)
        assert any(f['id']=='active-deck' for f in e['evidence'])==(mode!='new')
        if mode=='new':
            # Snapshot membership may be limited, but supplied candidate facts
            # must match their own exact printing, never the selected card's text.
            with sqlite3.connect(cross_sources.paths['cards']) as db:
                for candidate in e['candidate_sandbox']['candidates']:
                    raw=json.loads(db.execute('SELECT raw FROM cards WHERE id=?',(candidate['printing_id'],)).fetchone()[0])
                    for key in ('attacks','abilities','effect','rules','stage','evolveFrom','suffix','trainerType','energyType'):
                        if key in raw:assert candidate.get(key)==raw[key],(card['id'],candidate['printing_id'],key)


def test_binding_and_serialized_intent_across_all_card_categories(cross_sources):
    for record in RECORDS:
        c=record['card'];history=dict(turns=[],printings=[],artifacts={})
        first=ResearchRequest(scope='conversation',question='Explain this card. Keep every printed targeting and timing restriction.',
            printing=c['id'],primary_context='selected_card')
        envelope=conversation.context(first,cross_sources,history)
        store=conversation.Conversations();key=store.put(None,[dict(question=first.question,answer=dict(paragraphs=[dict(text='Consider the supplied facts.')]))],[c['id']],context=envelope)
        follow=first.model_copy(update=dict(question='Build a Standard deck around this exact card and mechanic.',conversation_id=key))
        bound,core,intent,error=bind(follow,store.items[key],cross_sources.paths)
        assert error is None and intent['requested_cards'][0]['printing_id']==c['id']
        assert intent['explicit_constraints']==['Explain this card. Keep every printed targeting and timing restriction.',follow.question]
        assert bound.printing==c['id'] and core['printing_id']==c['id']
        # Trainer/Energy effects are grounded in the selected fact even though
        # the existing strategic schema names attack/ability components only.
        if c.get('attacks') or c.get('abilities'):
            assert all(m['effect']==next(v for k in ('attacks','abilities') for v in c.get(k,[]) if v.get('name')==m['name'])['effect'] for m in intent['requested_mechanics'] if 'effect' in m)


def test_followup_context_retains_original_question_without_mutating_input():
    store=conversation.Conversations()
    turns=[dict(question='build a deck around the selected card',answer=dict(paragraphs=[dict(text='Consider the exact supplied facts.')]))]
    before=deepcopy(turns)
    key=store.put(None,turns,[],context=dict(question=turns[0]['question'],user_question='Build a deck around the SELECTED card!'))
    assert store.get(key)['turns'][0]['question']=='Build a deck around the SELECTED card!'
    assert turns==before


@pytest.mark.parametrize('question',[
    'How do I pilot this deck?',
    'What exact changes would you make to improve this deck while preserving its core?',
])
def test_generated_deck_assembly_preserves_all_current_candidate_facts(cohort,question):
    from test_agent_consensus_authority import QUESTION,ask
    svc,calls=service(cohort,['Use the supplied facts.'])
    first=ask(svc,QUESTION);history=svc.conversations.get(first['conversation_id'])
    history['artifacts']['generated_deck']['report']['build_mode']='custom'
    saved=history['artifacts']['generated_deck']['report']['candidate_sandbox']['candidates']
    for row in saved:row['future_restriction']=dict(target='Printed target only.',timing='Printed timing only.')
    before=deepcopy(history)
    request=ResearchRequest(scope='conversation',question=question,conversation_id=first['conversation_id'])
    e=conversation.context(request,Sources(**cohort.paths),history)
    current={r['candidate_id'] for r in e['current_generated_deck']['cards']}
    projected={r['candidate_id']:r for r in e['candidate_sandbox']['candidates']}
    for row in saved:
        if row['candidate_id'] in current:
            assert all(projected[row['candidate_id']].get(k)==v for k,v in row.items() if k not in ('rarity','ranking_provenance','presentation_provenance'))
    assert history==before


@pytest.mark.parametrize('system_bytes',[190000,196608])
def test_real_orchestration_combined_gate_with_mocked_provider(cross_sources,monkeypatch,system_bytes):
    original_contract=conversation.provider_contract
    def padded(stage,active_deck=False):
        system,schema=original_contract(stage,active_deck)
        return system+'x'*(system_bytes-len(system.encode())),schema
    monkeypatch.setattr(conversation,'provider_contract',padded)
    svc,calls=service(cross_sources,['I would use the supplied card facts.'])
    record=next(r for r in RECORDS if r['card']['category']=='Pokemon')
    req=ResearchRequest(scope='conversation',question='Explain this card.',printing=record['card']['id'],primary_context='selected_card')
    response=svc.run(req)
    if calls:
        assert system_bytes+len(json.dumps(calls[0],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())<=196608
    else:
        assert response['context_diagnostics']['provider_called'] is False
    if system_bytes==196608:assert not calls and response['status']=='budget_exceeded'
