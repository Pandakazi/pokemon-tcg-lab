"""Lossless mechanical context under construction/modification pressure."""
from copy import deepcopy
import sqlite3
import pytest
from pokelab.agent_context_budget import fit, size, RequiredContextOverflow, REPEATED_CONSTRUCTION_INSTRUCTIONS
from pokelab.agent_context_sources import Sources
from pokelab.agent_research import ResearchRequest
from test_agent_strategic_intent import engine_cards, quality, stores, sources, setup, research, offline, ask, seeded
from test_agent_build_routing import service, custom, install


def mechanical_packet(mode):
    complex_card=dict(candidate_id='complex',printing_id='exact-complex',name='Complex ex',
        category='Pokemon',stage='Stage2',evolveFrom='Predecessor',types=['Fire'],hp=320,suffix='ex',
        requested_core=True,predecessor_candidate_ids=['parent'],ace_spec=False,basic_energy=False,
        copy_limit_name='complex ex',role='requested-core',
        attacks=[dict(name='Conditional Return',cost=['Fire','Fire','Colorless'],damage=130,
            effect='Only if your opponent has 3 or fewer Prize cards remaining, return 2 Fire Energy attached to your Benched Pokémon. Do not apply Weakness or Resistance.')],
        abilities=[dict(name='Once Per Turn',effect='You may use this Ability only once during your turn, before you attack, and only if this Pokémon is on your Bench.')],
        rules=['When this Pokémon is Knocked Out, your opponent takes 2 Prize cards.'],
        future_restriction={'target':'Benched Pokémon only','timing':'before attacking'},
        ranking=dict(score=8,recent_prior=.2,roles=['energy-return','secondary-attacker']),
        rarity='Illustration Rare',ranking_provenance='duplicate '*4000)
    core=dict(candidate_id='complex',printing_id='exact-complex',canonical_name='Complex ex')
    e=dict(version='pokelab-conversation-v1',question='Build around the conditional return.',
        lifecycle='FINALIZE' if mode=='new' else 'RECOMMEND',new_build=mode=='new',
        generation=dict(build_mode='custom',requested_core_ids=['complex']),
        generation_instruction='Duplicate custom build instructions.',selected_core=core,
        selected=dict(printing='exact-complex',variant='reverse'),revision=7,
        strategic_intent=dict(requested_cards=[core],requested_mechanics=deepcopy(complex_card['attacks']),
            explicit_constraints=['Keep this exact core and its Energy-return plan.']),
        build_constraints=dict(format='standard',target_total=60,all_slots_standard_legal=True),
        candidate_sandbox=dict(candidates=[complex_card],core_resolution=dict(status='selected',selected_core=core),
            instruction=' '.join(REPEATED_CONSTRUCTION_INSTRUCTIONS)+' Ranking is a heuristic. Consider evolution predecessors.'),
        history=[],artifacts={},evidence=[dict(id='active-deck',kind='fact',value=dict(revision=7,entries=[dict(identity='complex',quantity=4)]))])
    if mode=='modify':
        e['generated_intent']='RECOMMEND'
        e['current_generated_deck']=dict(id='deck',artifact_hash='a'*64,cards=[dict(candidate_id='complex',quantity=4)])
        e['pending_changes']=dict(source_artifact_id='deck',source_artifact_hash='a'*64,adds=[],removes=[])
    return e


@pytest.mark.parametrize('mode',['new','modify'])
def test_all_mechanics_ranking_unknown_restrictions_and_requirements_survive(mode):
    original=mechanical_packet(mode);before=deepcopy(original)
    compacted=fit(original,23000)
    assert size(original)>23000 and size(dict(compacted,content_hash='0'*64))<=23000
    assert original==before
    card=compacted['candidate_sandbox']['candidates'][0]
    assert card=={k:v for k,v in before['candidate_sandbox']['candidates'][0].items() if k not in ('rarity','ranking_provenance')}
    for key in ('strategic_intent','selected_core','selected','build_constraints','evidence','revision'):
        assert compacted[key]==before[key]
    assert compacted['candidate_sandbox']['instruction']=='Ranking is a heuristic. Consider evolution predecessors.'
    assert 'selected_core' not in compacted['candidate_sandbox']['core_resolution']
    if mode=='modify':
        assert compacted['current_generated_deck']==before['current_generated_deck']
        assert compacted['pending_changes']==before['pending_changes']


@pytest.mark.parametrize('mode',['new','modify'])
def test_overflow_never_discards_complex_mechanics_to_make_construction_fit(mode):
    e=mechanical_packet(mode)
    e['candidate_sandbox']['candidates'][0]['attacks'][0]['effect']='Required targeting restriction. '*2000
    before=deepcopy(e)
    with pytest.raises(RequiredContextOverflow):fit(e,23000)
    assert e==before


def test_unrecognized_generation_guidance_is_not_assumed_redundant():
    e=mechanical_packet('new')
    e['generation_instruction']='Preserve this additional unique construction instruction.'
    assert fit(e,23000)['generation_instruction']==e['generation_instruction']


def test_fresh_volcanion_construction_reaches_provider_with_full_intent(engine_cards,monkeypatch):
    import pokelab.agent_conversation as conversation
    svc,calls=service(engine_cards,['Backfire is the focus.',custom])
    first=seeded(svc);original_context=conversation.context;packets=[]
    def pressured(*args,**kwargs):
        e=original_context(*args,**kwargs)
        if e.get('new_build'):
            for row in e['candidate_sandbox']['candidates']:row['ranking_provenance']='duplicate '*2000
            packets.append(deepcopy(e))
        return e
    monkeypatch.setattr(conversation,'context',pressured)
    result=ask(svc,"Let's build a deck around this mechanic!",first['conversation_id'],
        printing='me01-025',variant='reverse',primary_context='selected_card')
    e=calls[-1]
    assert len(calls)==2 and e['context_budget']['before_bytes']>23000 and size(e)<=131072
    assert e['generation']['requested_core_ids']==[e['selected_core']['candidate_id']]
    assert e['strategic_intent']['requested_cards'][0]['printing_id']=='me01-025'
    assert e['strategic_intent']['requested_mechanics'][0]['name']=='Backfire'
    assert 'Keep the Energy-return engine and avoid unrelated attackers.' in str(e['strategic_intent']['explicit_constraints'])
    for old,new in zip(packets[0]['candidate_sandbox']['candidates'],e['candidate_sandbox']['candidates'],strict=True):
        # M6 annotates mandatory package members after initial context assembly.
        # The annotation must agree with the local plan; every original identity
        # and mechanical field retains the same preservation requirement.
        required={r['candidate_id'] for r in e['engine_plan']['required_components']}
        assert new.get('engine_required',False)==(new['candidate_id'] in required)
        assert {k:v for k,v in new.items() if k!='engine_required'}=={k:v for k,v in old.items() if k not in ('rarity','ranking_provenance','presentation_provenance')}
    assert custom(packets[0])==custom(e)  # deterministic action serialization, not model quality
    assert result['answer']['proposal']['validation_status']=='VALIDATED'


@pytest.mark.parametrize('question,retain',[
    ("Let's build a deck around this mechanic!",False),
    ('Build around Volcanion Backfire using my active deck.',True),
    ('Build around Volcanion Backfire and compare it to the current deck.',True),
    ('Build around Volcanion Backfire using cards from the deck builder.',True),
    ('What would you change in my current deck to use Volcanion?',True),
])
def test_selected_card_workspace_relevance(engine_cards,question,retain):
    from pokelab.agent_conversation import context
    with sqlite3.connect(engine_cards.paths['workspace']) as db:revision=db.execute('SELECT revision FROM workspace WHERE id=1').fetchone()[0]
    req=ResearchRequest(scope='conversation',question=question,primary_context='selected_card',
        printing='me01-025',include_deck=True,revision=revision)
    e=context(req,Sources(**engine_cards.paths),dict(turns=[],printings=[]))
    assert any(r['id']=='active-deck' for r in e['evidence'])==retain
    assert e['revision']==(revision if retain else None)


def test_retained_explicit_workspace_requirement_is_not_omitted(engine_cards):
    from pokelab.agent_conversation import context
    with sqlite3.connect(engine_cards.paths['workspace']) as db:revision=db.execute('SELECT revision FROM workspace WHERE id=1').fetchone()[0]
    req=ResearchRequest(scope='conversation',question='Build around Volcanion Backfire.',
        primary_context='selected_card',printing='me01-025',include_deck=True,revision=revision)
    intent=dict(explicit_constraints=['Use the cards in my active deck.'])
    e=context(req,Sources(**engine_cards.paths),dict(turns=[],printings=[]),strategic_intent=intent)
    assert any(r['id']=='active-deck' for r in e['evidence']) and e['strategic_intent']==intent


def test_active_deck_primary_always_retains_workspace_for_new_build(engine_cards):
    from pokelab.agent_conversation import context
    with sqlite3.connect(engine_cards.paths['workspace']) as db:revision=db.execute('SELECT revision FROM workspace WHERE id=1').fetchone()[0]
    req=ResearchRequest(scope='conversation',question='Build a new deck around Volcanion.',
        primary_context='active_deck',include_deck=True,revision=revision)
    e=context(req,Sources(**engine_cards.paths),dict(turns=[],printings=[]))
    assert any(r['id']=='active-deck' for r in e['evidence']) and e['revision']==revision
