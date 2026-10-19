"""Frozen public card facts + explicitly synthetic byte-pressure scenarios."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pytest
from pokelab.agent_context_budget import fit,size,RequiredContextOverflow

CORPUS=json.loads((Path(__file__).parent/'fixtures/construction_context_cross_card.json').read_text(encoding='utf-8'))
RECORDS=CORPUS['records']
MODES=('new','modify','followup')
PROFILES=('below','near','support_over','essential_over','combined')
MECHANICS=('attacks','abilities','effect','rules','types','hp','stage','evolveFrom','suffix','trainerType','energyType','weaknesses','resistances','retreat')


def candidate(record):
    c=record['card']
    return dict(c,candidate_id=record['candidate_id'],printing_id=c['id'],role='support',
        requested_core=False,ace_spec='ACE SPEC' in c.get('rarity','').upper(),
        basic_energy=c['category']=='Energy' and c.get('energyType')=='Normal',
        copy_limit_name=c['name'].casefold(),predecessor_candidate_ids=[],
        ranking=dict(score=8,recent_prior=.25,roles=record['labels']),
        future_restriction=dict(target='Read the complete printed target.',timing='Read the complete printed timing.'))


def packet(index,mode):
    record=RECORDS[index];c=record['card'];core=dict(candidate_id=record['candidate_id'],printing_id=c['id'],canonical_name=c['name'])
    peers=[RECORDS[(index+i)%len(RECORDS)] for i in range(8)]
    cards=[candidate(r) for r in peers];cards[0]['requested_core']=True;cards[0]['role']='requested-core'
    requirements=[dict(kind=k,**part) for k in ('attacks','abilities') for part in c.get(k,[])]
    if c.get('effect'):requirements.append(dict(kind='effect',effect=c['effect']))
    e=dict(version='pokelab-conversation-v1',question='Build around the selected card and its complete printed conditions.',
        lifecycle='FINALIZE' if mode=='new' else 'RECOMMEND' if mode=='modify' else 'EXPLORE',
        new_build=mode=='new',primary_context='selected_card',selected=dict(printing=c['id'],variant=None),
        selected_core=core,revision=7,
        strategic_intent=dict(version='pokelab-strategic-intent-v1',objective='Preserve the printed engine and all restrictions.',
            requested_cards=[core],requested_mechanics=requirements,engine_objective=True,
            explicit_constraints=['Keep this exact printing and all timing, targeting, evolution and Energy requirements.']),
        build_constraints=dict(format='standard',target_total=60,all_slots_resolved=True,all_slots_standard_legal=True),
        generation=dict(build_mode='custom',requested_core_ids=[record['candidate_id']]),
        candidate_sandbox=dict(candidates=cards,core_resolution=dict(status='selected',selected_core=core),
            instruction='Ranking is a heuristic, not tournament evidence. Preserve all printed restrictions.'),
        evidence=[dict(id='selected-fact',kind='fact',printing=c['id'],value=deepcopy(c)),
            dict(id='active-deck',kind='fact',value=dict(revision=7,entries=[dict(identity=record['candidate_id'],quantity=4)]))],
        history=[dict(question='Keep the exact engine and restrictions.',answer={'paragraphs':[dict(text='Use the supplied card facts.')]})],
        artifacts={},previous_proposal=None)
    if mode!='new':
        e['generated_intent']='RECOMMEND' if mode=='modify' else 'DISCUSS'
        e['current_generated_deck']=dict(id='fixture-deck',artifact_hash='a'*64,cards=[dict(candidate_id=record['candidate_id'],quantity=4)])
        e['pending_changes']=dict(source_artifact_id='fixture-deck',source_artifact_hash='a'*64,adds=[],removes=[])
    return e


def pressured(index,mode,profile):
    e=packet(index,mode);system_bytes=5000
    if profile=='near':
        e['candidate_sandbox']['candidates'][0]['ranking_provenance']='x'*max(0,22750-size(e)-24)
    elif profile in ('support_over','combined'):
        e['candidate_sandbox']['candidates'][0]['ranking_provenance']='x'*max(0,24500-size(e))
    elif profile=='essential_over':
        e['strategic_intent']['explicit_constraints'].append('必須保留'*3000)
    if profile=='combined':system_bytes=21000
    return e,system_bytes


def assess(index,mode,profile):
    e,system_bytes=pressured(index,mode,profile);original=deepcopy(e)
    result=dict(index=index,printing=RECORDS[index]['card']['id'],bucket=RECORDS[index]['bucket'],
        effect_bytes=RECORDS[index]['mechanical_bytes'],mode=mode,profile=profile,before_bytes=size(e),system_bytes=system_bytes)
    limit=min(23000,32768-system_bytes)
    try:
        compacted=fit(e,limit);compacted['content_hash']='0'*64
    except RequiredContextOverflow as exc:
        safe=profile in ('essential_over','combined') and exc.diagnostics['required_bytes']>limit and exc.diagnostics['provider_called'] is False
        return dict(result,status='refused',diagnostics=exc.diagnostics,unexpected=not safe,unchanged=e==original)
    losses=[]
    for before,after in zip(e['candidate_sandbox']['candidates'],compacted['candidate_sandbox']['candidates'],strict=True):
        for key,value in before.items():
            if key not in ('rarity','ranking_provenance','presentation_provenance') and after.get(key)!=value:
                losses.append(dict(printing=before['printing_id'],field=key))
    keys=('selected','selected_core','strategic_intent','build_constraints','evidence','revision')
    # Presentation provenance may compact; the complete selected/deck facts may not.
    requirements_ok=all(compacted.get(k)==e[k] for k in keys)
    if mode!='new':requirements_ok &= all(compacted[k]==e[k] for k in ('current_generated_deck','pending_changes'))
    within=size(compacted)<=limit and size(compacted)+system_bytes<=32768
    return dict(result,status='fitted',after_bytes=size(compacted),losses=losses,requirements_ok=requirements_ok,
        within_limits=within,trims=compacted['context_budget']['trims'],unchanged=e==original,
        unexpected=bool(losses) or not requirements_ok or not within or profile=='essential_over')


def test_frozen_corpus_integrity_and_diversity():
    encoded=json.dumps(RECORDS,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    assert hashlib.sha256(encoded).hexdigest()==CORPUS['records_sha256']
    assert len(RECORDS)==48 and len({r['card']['id'] for r in RECORDS})==48
    assert len({r['bucket'] for r in RECORDS})==9
    assert all(any(label in r['labels'] for r in RECORDS) for label in ('energy_movement','damage_counters','evolution','discard_recovery','conditional','timing','multipart','targeting'))


@pytest.mark.parametrize('index',range(len(RECORDS)),ids=[r['card']['id'] for r in RECORDS])
@pytest.mark.parametrize('mode',MODES)
@pytest.mark.parametrize('profile',PROFILES)
def test_cross_card_preservation_and_limits(index,mode,profile):
    outcome=assess(index,mode,profile)
    assert outcome['unchanged'] and not outcome['unexpected'],outcome


@pytest.mark.parametrize('mode',MODES)
def test_extreme_mechanical_pressure_refuses_instead_of_erasing_effects(mode):
    e=packet(0,mode)
    e['candidate_sandbox']['candidates'][1]['effect']='Only before attacking; Benched target; discard first. '*1500
    before=deepcopy(e)
    with pytest.raises(RequiredContextOverflow):fit(e,23000)
    assert e==before


@pytest.mark.parametrize('mode',MODES)
@pytest.mark.parametrize('system_bytes',[5000,21000])
def test_exact_budget_boundary_including_hash_metadata_and_utf8(mode,system_bytes):
    limit=min(23000,32768-system_bytes)
    # Find the largest essential requirement that still fits, without relying
    # on character counts or an arbitrary headroom allowance.
    e=packet(0,mode);lo=0;hi=limit
    while lo<hi:
        mid=(lo+hi+1)//2;trial=deepcopy(e);trial['strategic_intent']['explicit_constraints'].append('x'*mid)
        try:fit(trial,limit);lo=mid
        except RequiredContextOverflow:hi=mid-1
    e['strategic_intent']['explicit_constraints'].append('x'*lo)
    final=fit(e,limit);final['content_hash']='0'*64
    assert size(final)<=limit and size(final)+system_bytes<=32768
    e['strategic_intent']['explicit_constraints'][-1]+='x'
    with pytest.raises(RequiredContextOverflow):fit(e,limit)
