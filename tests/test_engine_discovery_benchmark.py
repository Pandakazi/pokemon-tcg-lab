"""Challenging mechanical search regression, not strategic engine evaluation."""
from dataclasses import asdict
import json
from pathlib import Path
import pytest
import engine_discovery_benchmark as b
from pokelab.engine_discovery import EngineDiscovery,Request,Limits,DEFAULT_APPROACH,byte_size,resource
from pokelab.complementary_retrieval import ComplementaryIndex,RelationshipQuery as Q

CASES=list(b.challenges())
FINAL=dict(b.SPEC)
FINAL.update(json.loads((Path(__file__).parent/'fixtures/engine_discovery_final_holdout.json').read_text(encoding='utf-8')))
FINAL_CASES=list(b.challenges(FINAL))


@pytest.mark.parametrize('case',[*CASES,*FINAL_CASES],ids=lambda c:c['id'])
def test_selected_policy_complete_chains_and_strict_false_relationship_checks(case):
    explorer,request,annotation=b.build(case)
    result=explorer.discover(request,Limits(**b.SPEC['limits']))
    complete=b.complete(result)
    if case['negative']:assert not complete,result
    else:assert any({c['printing'] for c in h['cards']}==annotation['expected'] for h in complete),result
    for h in complete:assert b.check_sequence(h,annotation)==(True,None)
    for eid,item in result['evidence'].items():
        assert item['interpretation']==asdict(explorer.entries[eid][4])
        assert item['functional_identity']==explorer.entries[eid][0]
    assert byte_size(result)<=262144
    assert result['diagnostics']['retrieval_calls']<=16
    assert result['diagnostics']['expansions']<=64
    assert result['diagnostics']['deferred_incomplete']<=8
    assert result['diagnostics']['model_calls']==0


@pytest.mark.parametrize('family',['counter-pair','counter-bridge','energy-bridge','card-four'])
def test_winner_reaches_support_functions_beyond_original_shortlist(family):
    case=next(c for c in CASES if c['partition']['id']=='heldout' and c['family']['id']==family and c['variant']['id']=='water-two' and not c['negative'])
    explorer,request,annotation=b.build(case)
    baseline=explorer.discover(request,approach='legacy_breadth')
    selected=explorer.discover(request)
    assert not b.complete(baseline)
    assert any({c['printing'] for c in h['cards']}==annotation['expected'] for h in b.complete(selected))
    assert selected['diagnostics']['retrieval_pages']>baseline['diagnostics']['retrieval_pages']
    assert DEFAULT_APPROACH=='closure_breadth'


def test_multiple_necessary_dependencies_survive_leaf_focused_expansion():
    keys=['discard','cost-draw','return']
    cards=[b.record(b.CORPUS['cards'][key]) for key in keys]
    cards.append(b.record(dict(id='deck-source',name='Synthetic Deck Source',category='Trainer',trainerType='Item',
        effect='Put 1 card from your discard pile into your deck.')))
    explorer=EngineDiscovery(ComplementaryIndex(cards))
    result=explorer.discover(Request(objective=Q('transfers','card',source_zone='hand',destination_zone='discard_pile'),
        available=(resource('card','discard_pile'),resource('energy_card','attached_to_this_pokemon',types=('Fire',)))))
    expected={'engine-discard','engine-cost-draw','engine-return','deck-source'}
    assert any({c['printing'] for c in h['cards']}==expected for h in b.complete(result)),result


def test_independent_checker_never_accepts_unknown_or_unexecuted_sources():
    case=next(c for c in CASES if not c['negative']);explorer,request,annotation=b.build(case)
    h=b.complete(explorer.discover(request))[0]
    altered={**h,'sequence':[dict(printing='unknown')]}
    assert b.check_sequence(altered,annotation)[0] is False
    altered={**h,'cards':[*h['cards'],dict(printing='not-executed')]}
    assert b.check_sequence(altered,annotation)[0] is False


@pytest.mark.parametrize('kwargs',[dict(pages=0),dict(pages=9)])
def test_page_bound_validated(kwargs):
    with pytest.raises(ValueError):Limits(**kwargs)
