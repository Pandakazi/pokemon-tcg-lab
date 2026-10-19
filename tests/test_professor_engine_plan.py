"""M6 source-authored development/holdout cases, not official TCG rulings.

The assertions on required relationships are written independently of discovery
and evaluation outputs. Synthetic cards are explicit regression instruments.
"""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace
import pytest
from pokelab.professor_engine_plan import create,admit,enforce,verify,EvidenceStore,seed_setup
from pokelab.complementary_retrieval import ComplementaryIndex
from pokelab.functional_index import gameplay_signature
from pokelab.engine_discovery import Request,Limits,byte_size
from pokelab.agent_context_budget import fit,RequiredContextOverflow
from pokelab.agent_capacity import STANDARD,DEEP
from pokelab.engine_evaluation import EngineEvaluator


def record(card):
    signature=gameplay_signature(card)
    key=signature if signature.startswith('deck-basic-energy:') else 'gameplay:'+hashlib.sha256(signature.encode()).hexdigest()[:32]
    return dict(card=deepcopy(card),functional_identity=key,standard=1,checked_at='M6-source-authored-oracle')


def base(key,name=None,**kwargs):
    return dict(id='m6-'+key,name=name or 'Fixture '+key,category='Pokemon',stage='Basic',hp=100,
        legal={'standard':True},regulationMark='I',variants={'normal':True},**kwargs)


def intent(row,mechanic=None):
    return dict(objective='Build a Standard deck around this engine. Keep the requested mechanic.',format='standard',
        requested_cards=[dict(printing_id=row['card']['id'],candidate_id=row['functional_identity'],name=row['card']['name'])],
        requested_mechanics=[dict(name=mechanic)] if mechanic else [],explicit_constraints=['Keep the requested mechanic.'],engine_objective=True)


def verification_status(plan,bundle):
    service=SimpleNamespace(professor_evidence=EvidenceStore());service.professor_evidence.retain(plan['id'],bundle)
    report=dict(kind='list',cards=[dict(candidate_id=c['candidate_id'],printing_id=c['printing_id'],quantity=c['minimum']) for c in plan['required_components']],hard_validation=[],validation_status='VALIDATED')
    enforce(report,plan)
    return verify(service,report,plan)['status']


def energy_case(kind='Fire',quantity=2,*,wrong=None,stage=False):
    symbol={'Fire':'R','Water':'W','Grass':'G','Lightning':'L','Metal':'M','Psychic':'P'}[kind]
    root=base('root-'+kind,attacks=[dict(name='Return Pulse',damage=80,cost=[kind,kind,'Colorless'],effect=f'Put {quantity} {{{symbol}}} Energy attached to this Pokémon into your hand.')])
    source='discard pile' if wrong=='zone' else 'hand'
    type_symbol='W' if wrong=='type' and kind!='Water' else 'R' if wrong=='type' else symbol
    target="1 of your opponent's Pokémon" if wrong=='target' else '1 of your Pokémon'
    timing='Once during your turn' if wrong=='once' else 'As often as you like during your turn'
    effect=f'{timing}, you may attach a Basic {{{type_symbol}}} Energy card from your {source} to {target}.'
    helper=base('helper-'+kind,abilities=[dict(name='Supply',effect=effect)])
    cards=[root,helper,dict(id='m6-energy-'+kind,name=kind+' Energy',category='Energy',energyType='Normal',legal={'standard':True})]
    if stage:
        helper.update(stage='Stage2',evolveFrom='Fixture Middle '+kind)
        cards += [dict(base('middle-'+kind),name='Fixture Middle '+kind,stage='Stage1',evolveFrom='Fixture Base '+kind),dict(base('base-'+kind),name='Fixture Base '+kind)]
    rows=[record(c) for c in cards]
    return rows,intent(rows[0],'Return Pulse')


@pytest.mark.parametrize('kind,stage',[('Fire',True),('Water',False),('Grass',True),('Lightning',False),('Metal',True),('Psychic',False)])
def test_independent_typed_energy_development_and_holdout(kind,stage):
    rows,objective=energy_case(kind,stage=stage)
    index=ComplementaryIndex(rows);plan,bundle=create(index,rows,objective)
    assert plan['selected_hypothesis_id'] is not None
    required={r['candidate_id']:r for r in plan['required_components']}
    assert {r['functional_identity'] for r in rows}<=set(required)
    assert plan['mandatory_cards']==objective['requested_cards']
    assert plan['requested_objective']==objective
    assert required[rows[2]['functional_identity']]['minimum']>=3
    assert bundle['discovery']['evidence']
    assert byte_size(plan)<STANDARD.context_bytes
    service=SimpleNamespace(professor_evidence=EvidenceStore())
    service.professor_evidence.retain(plan['id'],bundle)
    report=dict(kind='list',cards=[dict(candidate_id=c['candidate_id'],printing_id=c['printing_id'],quantity=c['minimum']) for c in plan['required_components']],hard_validation=[],validation_status='VALIDATED')
    enforce(report,plan)
    result=verify(service,report,plan)
    assert result['status']=='conditionally_supported'
    assert result['recovery_after_attacker_loss']=='not_verified'
    assert result['competitive_viability']=='not_measured'
    assert 'controller_turn' in json.dumps(bundle['discovery'])


@pytest.mark.parametrize('wrong',['zone','type','target','once'])
def test_negative_relationships_are_never_verified(wrong):
    rows,objective=energy_case(wrong=wrong)
    plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    assert plan['selected_hypothesis_id'] is None
    assert verification_status(plan,bundle)=='not_verified'
    assert rows[1]['functional_identity'] not in {r['candidate_id'] for r in plan['required_components']}


def trainer(key,effect,kind='Item'):
    return dict(id='m6-'+key,name='Fixture '+key,category='Trainer',trainerType=kind,effect=effect,legal={'standard':True})


@pytest.mark.parametrize('cards,expected',[
    ([base('counter',abilities=[dict(name='Place',effect='Place 3 damage counters on 1 of your Pokémon.')]),trainer('move',"Move 3 damage counters from 1 of your Pokémon to 1 of your opponent's Pokémon.")],True),
    ([trainer('mill','Discard the top 1 card of your deck.'),trainer('recover','Put 1 card from your discard pile into your hand.')],True),
    ([trainer('draw','Draw 1 card.'),trainer('discard','Discard 1 card from your hand.')],True),
    ([trainer('conditional-draw','If your opponent has exactly 3 Prize cards remaining, draw 1 card.'),trainer('discard','Discard 1 card from your hand.')],True),
    ([base('counter',abilities=[dict(name='Place',effect='Place 3 damage counters on 1 of your Pokémon.')]),trainer('heal','Heal 30 damage from 1 of your Pokémon.')],False),
    ([trainer('stadium',"Once during each player's turn, that player may draw a card.",'Stadium'),trainer('discard','Discard 1 card from your hand.')],False),
    ([trainer('tool','If the Pokémon this card is attached to is your Active Pokémon, prevent all damage done to it.','Tool'),trainer('discard','Discard 1 card from your hand.')],False),
])
def test_cross_card_functions_and_unresolved_types(cards,expected):
    rows=[record(c) for c in cards];objective=intent(rows[0])
    plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    assert bool(plan['selected_hypothesis_id'])==expected
    assert verification_status(plan,bundle)==('conditionally_supported' if expected else 'not_verified')
    assert plan['requested_objective']==objective
    if expected:assert {r['functional_identity'] for r in rows}<={r['candidate_id'] for r in plan['required_components']}
    else:assert plan['uncertainties']


def test_dependency_expansion_closes_an_intermediate_discard_chain():
    rows,objective=energy_case(quantity=1)
    rows=[rows[0],rows[2],record(trainer('discard-fire','Discard 1 {R} Energy card from your hand.')),
        record(trainer('attach-discard','Attach 1 {R} Energy card from your discard pile to 1 of your Pokémon.'))]
    plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    assert plan['selected_hypothesis_id'] is not None
    assert verification_status(plan,bundle)=='conditionally_supported'
    assert {r['functional_identity'] for r in rows}<={r['candidate_id'] for r in plan['required_components']}
    assert bundle['diagnostics']['discovery_passes']==2
    assert plan['requested_objective']==objective
    assert bundle['discovery']['request']['strategic_intent']==objective


def test_package_admission_retains_ordinary_scores_and_all_source_fields():
    rows,objective=energy_case(stage=True);plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    ordinary=dict(candidate_id='ordinary',name='Ordinary',ranking={'score':17},unfamiliar_field={'restriction':'preserve'})
    sandbox=dict(candidates=[ordinary]);original=deepcopy(sandbox)
    result=admit(sandbox,plan,bundle)
    assert sandbox==original and result['candidates'][0]==ordinary
    by_id={r['candidate_id']:r for r in result['candidates']}
    for row in bundle['source_records']:
        value=by_id[row['functional_identity']]
        assert all(value[k]==v for k,v in row['card'].items())
        if value.get('stage') in ('Stage1','Stage2'):assert value['predecessor_candidate_ids']


def test_missing_intermediate_cannot_be_selected_as_a_complete_package():
    rows,objective=energy_case(stage=True);rows=[r for r in rows if r['card'].get('stage')!='Stage1']
    plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    assert plan['selected_hypothesis_id'] is None
    assert verification_status(plan,bundle)=='not_verified'
    assert bundle['package_errors']


def test_complete_legal_list_cannot_omit_engine_or_exact_core():
    rows,objective=energy_case();plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    for omitted in plan['required_components']:
        report=dict(kind='list',cards=[dict(candidate_id=c['candidate_id'],printing_id=c['printing_id'],quantity=c['minimum']) for c in plan['required_components'] if c!=omitted],hard_validation=[],validation_status='VALIDATED')
        enforce(report,plan)
        assert report['validation_status']=='NEEDS_REPAIR'
        assert report['engine_missing_components']==[omitted]
    report=dict(kind='list',cards=[dict(candidate_id=c['candidate_id'],printing_id='wrong',quantity=c['minimum']) for c in plan['required_components']],hard_validation=[],validation_status='VALIDATED')
    enforce(report,plan);assert report['validation_status']=='NEEDS_REPAIR'


def test_evidence_expansion_expiry_and_tamper_cannot_upgrade_verification():
    rows,objective=energy_case();plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    service=SimpleNamespace(professor_evidence=EvidenceStore());cache=service.professor_evidence
    cache.retain(plan['id'],bundle)
    effect=next(iter(bundle['discovery']['evidence']))
    assert cache.expand(plan['id'],[effect])[effect]==bundle['discovery']['evidence'][effect]
    with pytest.raises(ValueError):cache.expand(plan['id'],['unknown'])
    report=dict(validation_status='VALIDATED',engine_missing_components=[])
    altered=deepcopy(plan);altered['requested_objective']['objective']='different'
    assert verify(service,report,altered)['status']=='not_verified'
    cache.items.clear();assert verify(service,report,plan)['status']=='not_verified'


def test_engine_plan_is_essential_at_context_boundary():
    rows,objective=energy_case();plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    envelope=dict(engine_plan=plan,question=objective['objective'],evidence=[],history=[],artifacts={},candidate_sandbox=admit(dict(candidates=[]),plan,bundle))
    fitted=fit(envelope,STANDARD.context_bytes)
    assert fitted['engine_plan']==plan
    with pytest.raises(RequiredContextOverflow):fit(envelope,100)


def test_explicit_dependency_expansion_preserves_m4_default_behavior():
    rows,objective=energy_case()
    assert Request(strategic_intent=objective).seed_printing==rows[0]['card']['id']
    with pytest.raises(ValueError):Request(strategic_intent=objective,bind_seed_from_intent=False)


@pytest.mark.parametrize('profile',[STANDARD,DEEP],ids=lambda p:p.name)
@pytest.mark.parametrize('pressure',['ordinary','near','over','combined'])
def test_plan_evidence_survives_profiles_and_refuses_essential_overflow(profile,pressure):
    rows,objective=energy_case();plan,bundle=create(ComplementaryIndex(rows),rows,objective)
    envelope=dict(engine_plan=plan,question=objective['objective'],evidence=[],history=[],artifacts={},candidate_sandbox=admit(dict(candidates=[]),plan,bundle))
    if pressure!='ordinary':plan['essential_restrictions']='x'*(profile.context_bytes-byte_size(envelope)+(2000 if pressure=='over' else -2000))
    system_bytes=profile.input_bytes-profile.context_bytes+4000 if pressure=='combined' else 5000
    limit=min(profile.context_bytes,profile.input_bytes-system_bytes)
    if pressure in ('over','combined'):
        with pytest.raises(RequiredContextOverflow):fit(envelope,limit)
    else:
        fitted=fit(envelope,limit)
        assert fitted['engine_plan']==plan
        assert byte_size(fitted)<=limit
        assert 'engine_plan' not in fitted['candidate_sandbox']


def test_metadata_only_source_anchor_is_validated_without_fabricating_an_effect():
    row=record(base('empty-stage',name='No mechanical body'))
    index=ComplementaryIndex([row]);assert index.entries==[]
    assert EngineEvaluator(index,[row]).facts[row['card']['id']]==row['card']
    altered=deepcopy(row);altered['card']['evolveFrom']='Invented predecessor'
    with pytest.raises(ValueError):EngineEvaluator(index,[altered])
    assert ComplementaryIndex([altered]).snapshot_hash!=index.snapshot_hash


def test_source_cache_is_bounded():
    cache=EvidenceStore()
    for i in range(10):cache.retain(str(i),{'value':i})
    assert len(cache.items)==8 and cache.get('0') is None
    with pytest.raises(ValueError):cache.retain('huge',{'value':'x'*(9*1024*1024)})


def test_unsupported_engine_still_retains_printed_energy_prerequisite_and_evidence():
    raw=base('conditional',abilities=[dict(name='Conditional Move',effect="If this Pokémon has any {D} Energy attached, you may move up to 3 damage counters from 1 of your Pokémon to 1 of your opponent's Pokémon.")])
    rows=[record(raw),record(dict(id='m6-dark',name='Darkness Energy',category='Energy',energyType='Normal',legal={'standard':True}))]
    plan,bundle=create(ComplementaryIndex(rows),rows,intent(rows[0],'Conditional Move'))
    assert plan['selected_hypothesis_id'] is None
    assert verification_status(plan,bundle)=='not_verified'
    assert any(c['candidate_id']=='deck-basic-energy:Darkness' and c['minimum']==1 for c in plan['required_components'])
    assert any(r['requirement']['kind']=='requires_attached_energy' for r in plan['dependencies'])
    cache=EvidenceStore();cache.retain(plan['id'],bundle)
    effect=plan['mechanical_effects'][0]['effect_id']
    assert cache.expand(plan['id'],[effect])[effect]['interpretation']['raw_text']==raw['abilities'][0]['effect']
