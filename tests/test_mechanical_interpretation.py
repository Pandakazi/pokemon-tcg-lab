"""Independent printed-text oracle, negative contrasts and compatibility checks."""
from copy import deepcopy
from dataclasses import asdict,replace
import hashlib
import json
from pathlib import Path
import socket
import pytest
from pokelab import mechanics_discovery as lexical

GOLD=json.loads((Path(__file__).parent/'fixtures/mechanical_interpretation_gold.json').read_text(encoding='utf-8'))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args,**kwargs):raise AssertionError('Mechanical interpretation cannot use the network')
    monkeypatch.setattr(socket.socket,'connect',blocked)
    monkeypatch.setattr(socket.socket,'connect_ex',blocked)


def source(case):
    if 'card' in case:return deepcopy(case['card']),'synthetic-source'
    record=GOLD['cards'][case['printing']]
    return deepcopy(record['card']),record['checked_at']


def effect(case):
    card,checked=source(case)
    item=next((kind,index,data) for kind,index,data in lexical.components(card) if kind==case['component'] and index==case['index'])
    return card,lexical.represent(card,*item,checked)


def get_path(value,path):
    for part in path.split('.'):
        value=value[int(part)] if isinstance(value,list) else value[part]
    return value


def evaluate_case(case):
    card,representation=effect(case)
    result=representation.interpret(source_card=card)
    data=json.loads(json.dumps(asdict(result),ensure_ascii=False))
    checks=[]
    for path,expected in case['checks'].items():
        try:actual=get_path(data,path);correct=actual==expected
        except (KeyError,IndexError,TypeError):actual='NOT_REPRESENTED';correct=False
        checks.append(dict(path=path,expected=expected,actual=actual,correct=correct))
    actions=[o.action for o in result.operations]
    return result,dict(id=case['id'],origin='synthetic' if 'card' in case else 'actual',
        actions=actions,action_claims_correct=actions==case['allowed_actions'],checks=checks,
        uncertainty_ok=not case['requires_uncertainty'] or result.status in ('partial','unresolved','missing'),
        status=result.status,unresolved_clauses=len(result.unresolved_spans),operation_count=len(result.operations),
        source_preserved=result.raw_text==representation.raw_text and result.structured_json==representation.structured_json)


@pytest.mark.parametrize('case',GOLD['cases'],ids=lambda c:c['id'])
def test_independently_annotated_semantics(case):
    result,metrics=evaluate_case(case)
    assert metrics['action_claims_correct'],metrics
    assert all(c['correct'] for c in metrics['checks']),metrics
    assert metrics['uncertainty_ok'] and metrics['source_preserved'],metrics
    assert result.source_verification=='card_hash_and_component'
    card,original=effect(case)
    assert result.effect_id==original.id and result.printing==card['id']
    assert result.functional_identity==original.functional_identity
    assert result.source_card_hash==lexical.digest(card)
    if 'source_quote' in case:assert result.raw_text==case['source_quote']
    for item in [*(o.evidence for o in result.operations),*(r.evidence for r in result.requirements),*(u.evidence for u in result.usage_limits),*result.unresolved_spans]:
        assert (result.raw_text or '')[item.start:item.end]==item.text


def test_gold_integrity():
    snapshot=dict(GOLD);expected=snapshot.pop('corpus_sha256')
    assert hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==expected
    assert len(GOLD['cards'])>=24
    cards=[r['card'] for r in GOLD['cards'].values()]
    assert {'Pokemon','Trainer','Energy'}=={c['category'] for c in cards}
    assert {'Item','Supporter','Stadium','Tool'}<={c.get('trainerType') for c in cards}


def test_return_and_attachment_dependencies_do_not_claim_a_working_engine():
    by_id={c['id']:c for c in GOLD['cases']}
    returned,_=evaluate_case(by_id['fire_return']);attached,_=evaluate_case(by_id['fire_hand_attachment'])
    assert returned.operations[0].dependencies[0].source_zone=='hand'
    assert attached.operations[0].dependencies[0].source_zone=='hand'
    assert returned.operations[0].dependencies[0].status=='potential_not_satisfied'
    assert not hasattr(returned,'synergies')


def test_attack_energy_requirements_are_not_energy_discard_costs():
    result,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='fire_return'))
    assert result.attack_energy_requirements==( ('Colorless',1),('Fire',2) )
    assert all(o.role!='activation_cost' for o in result.operations)
    colorless=next(r for r in result.requirements if r.kind=='attack_energy_prerequisite' and r.text=='Colorless')
    assert colorless.types==('any_energy_type',) and colorless.resource=='energy_unit'
    result,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='pokemon_ability_cost'))
    assert result.operations[1].depends_on==(0,)
    assert result.operations[1].requirements[0].kind=='active_position_required'


def test_source_mismatch_and_component_forgery_rejected():
    case=GOLD['cases'][0];card,original=effect(case)
    wrong=deepcopy(card);wrong['name']='Changed'
    with pytest.raises(ValueError,match='provenance'):original.interpret(source_card=wrong)
    forged=lexical.represent(card,'trainer_effect',0,dict(effect='Draw 99 cards.'),'fixture')
    with pytest.raises(ValueError,match='Component'):forged.interpret(source_card=card)
    assert original.interpret().source_verification=='effect_record_only'
    with pytest.raises(ValueError,match='Effect text'):
        replace(original,raw_text='Draw 99 cards.').interpret(source_card=card)


@pytest.mark.parametrize('case',GOLD['cases'],ids=lambda c:c['id'])
def test_opt_in_annotation_never_mutates_legacy_record_or_card(case):
    card,record=effect(case);before_card=deepcopy(card);before=asdict(record)
    one=record.interpret(source_card=card);two=record.interpret(source_card=card)
    assert one==two and card==before_card and asdict(record)==before
    assert 'operations' not in asdict(record) and record.representation==before['representation']
    assert lexical.digest(before)==case['legacy_representation_sha256']


def test_no_card_specific_parser_rules():
    from pokelab import mechanical_interpretation as module
    text=Path(module.__file__).read_text(encoding='utf-8')
    for name in ('Volcanion','Dragapult','Greninja','Munkidori','Canari','Grand Tree'):
        assert name not in text


def test_per_target_quantity_is_not_a_global_total():
    card=dict(id='counter-spread',name='Counter spread',category='Trainer',effect="Place 2 damage counters on each of your opponent's Pokémon.")
    record=lexical.represent(card,'trainer_effect',0,dict(effect=card['effect']),'fixture')
    op=record.interpret(source_card=card).operations[0]
    assert op.produced[0].quantity.value==2 and op.produced[0].quantity_scope=='per_target'
    assert op.targets[0].quantity.mode=='each' and op.targets[0].selector=='none'


def test_missing_evolution_metadata_is_not_no_evolution_requirement():
    card=dict(id='stage2',name='Stage2 fixture',category='Pokemon',stage='Stage2',attacks=[dict(cost=[],damage=40)])
    record=lexical.represent(card,'attack',0,card['attacks'][0],'fixture')
    result=record.interpret(source_card=card)
    assert result.evolution_predecessor.state=='missing'
    assert 'evolution_predecessor_unresolved' in result.uncertainties


def test_scaled_counter_quantity_never_becomes_fixed_three():
    c=dict(id='scaling',name='Scaling',category='Trainer',effect="Place 3 damage counters on the Attacking Pokémon for each {G} Energy attached to this Pokémon.")
    e=lexical.represent(c,'trainer_effect',0,dict(effect=c['effect']),'fixture')
    result=e.interpret(source_card=c)
    assert not result.operations and result.unresolved_spans and result.status=='unresolved'


def test_later_opponent_choice_does_not_leave_controller_selection_claim():
    c=dict(id='choice',name='Choice',category='Trainer',effect="Place 3 damage counters on 1 of your opponent's Pokémon. Your opponent chooses which Pokémon.")
    e=lexical.represent(c,'trainer_effect',0,dict(effect=c['effect']),'fixture')
    result=e.interpret(source_card=c)
    assert result.operations[0].targets[0].selector=='unknown'
    assert result.operations[0].status=='partial' and result.unresolved_spans


def test_long_text_is_retained_but_not_interpreted_past_local_safety_bound():
    c=dict(id='long',name='Long',category='Trainer',effect='Unknown effect. '*1200)
    e=lexical.represent(c,'trainer_effect',0,dict(effect=c['effect']),'fixture')
    result=e.interpret(source_card=c)
    assert not result.operations and result.raw_text==c['effect']
    assert result.unresolved_spans[0].text==c['effect'] and 'interpretation_text_limit' in result.uncertainties


def test_invalid_empty_list_effect_and_boolean_damage_are_not_empty_or_zero():
    c=dict(id='malformed',name='Malformed',category='Pokemon',attacks=[dict(cost=[],damage=False,effect=[])])
    e=lexical.represent(c,'attack',0,c['attacks'][0],'fixture');result=e.interpret(source_card=c)
    assert result.effect_field.state=='invalid' and result.printed_damage.state=='invalid'
    assert result.attack_cost.state=='empty'


def test_verification_distinguishes_target_owner_from_selection_authority():
    from pokelab.mechanical_interpretation import verify_claim
    result,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='pokemon_ability_cost'))
    assert verify_claim(result,'operations.1.targets.0.owner','opponent').status=='supported'
    assert verify_claim(result,'operations.1.targets.0.selector','opponent').status=='contradicted'
    proof=verify_claim(result,'operations.1.targets.0.selector','controller')
    assert proof.status=='supported' and proof.evidence and proof.requirements
    assert proof.activation_costs[0].role=='activation_cost' and proof.source_effect_id==result.effect_id
    assert 'not_game_execution' in proof.reason


def test_verification_does_not_convert_missing_or_variable_fields_to_zero():
    from pokelab.mechanical_interpretation import verify_claim
    missing,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='missing_attack_cost'))
    zero,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='zero_attack_cost'))
    assert verify_claim(missing,'attack_energy_requirements',[]).status=='unresolved'
    assert verify_claim(zero,'attack_energy_requirements',[]).status=='supported'
    variable,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='coin_scaled_damage'))
    assert verify_claim(variable,'printed_damage.value',140).status=='unresolved'


def test_verification_cannot_claim_repeatability_or_synergy_from_omission():
    from pokelab.mechanical_interpretation import verify_claim
    result,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='unspecified_attachment_limit'))
    assert verify_claim(result,'usage_limits',[]).status=='unresolved'
    assert verify_claim(result,'synergies','guaranteed loop').status=='unresolved'
    card,record=effect(GOLD['cases'][0])
    assert verify_claim(record.interpret(),'operations.0.action','attach_energy').status=='unresolved'


def test_conditional_energy_capacity_is_not_added_to_base_capacity():
    result,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='conditional_two_energy'))
    assert [o.produced[0].quantity.value for o in result.operations]==[1,2]
    assert 'alternative_energy_capacity_not_aggregated' in result.uncertainties


def test_malformed_evolution_metadata_is_not_a_verified_predecessor():
    c=dict(id='bad-evolution',name='Bad evolution',category='Pokemon',stage='Stage1',evolveFrom=['A','B'],attacks=[dict(cost=[],damage=20)])
    e=lexical.represent(c,'attack',0,c['attacks'][0],'fixture');result=e.interpret(source_card=c)
    assert result.evolution_predecessor.state=='invalid'
    assert all(r.kind!='evolution_predecessor' for r in result.requirements)


def test_unrecognized_energy_symbols_are_not_verified_as_known_types():
    from pokelab.mechanical_interpretation import verify_claim
    c=dict(id='unknown-type',name='Unknown type',category='Trainer',effect='Attach a Basic {Q} Energy card from your hand to this Pokémon.')
    e=lexical.represent(c,'trainer_effect',0,dict(effect=c['effect']),'fixture');result=e.interpret(source_card=c)
    assert result.operations[0].status=='partial'
    assert verify_claim(result,'operations.0.consumed.0.types',['Fire']).status=='unresolved'
    cost,_=evaluate_case(next(c for c in GOLD['cases'] if c['id']=='unrecognized_cost_type'))
    assert verify_claim(cost,'attack_energy_requirements',[['Quantum',1]]).status=='unresolved'
