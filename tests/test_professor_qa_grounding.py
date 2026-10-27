"""Narrow QA regressions use local fixtures and fake output, never live models."""
from copy import deepcopy
from types import SimpleNamespace
import json
from pokelab.agent_grounding import grounding_issue
from pokelab.agent_artifacts import present
from pokelab.agent_conversation import Answer,context
from test_agent_conversation import sources,setup,research,offline,request
from pokelab.agent_context_sources import Sources


def envelope():
    return dict(lifecycle='EXPLORE',artifacts={},evidence=[dict(id='active-deck',title='Active deck',value=dict(printed_cards=[
        dict(printing='fixture-stadium',card=dict(name='Festival Grounds',effect="Each Pokemon with Energy recovers from Special Conditions."))]))])


def test_unsupported_healing_and_set_only_criticism_are_withheld():
    e=envelope()
    assert grounding_issue('Festival Grounds offers passive healing each turn.',e)=='unsupported_healing_withheld'
    assert grounding_issue('Goldeen is an awkward off-print slot because its set differs.',e)=='printing_judgment_withheld'
    assert grounding_issue('Festival Grounds does not heal damage.',e) is None
    assert grounding_issue('Compare the actual attacks and evolution requirements of these Goldeen printings.',e) is None
    parsed=Answer(version='pokelab-conversation-answer-v1',paragraphs=[dict(text='placeholder')])
    answer,_=present('Festival Grounds offers passive healing each turn. Test the draw consistency.',parsed,None,set(),[],e,None,SimpleNamespace())
    assert [p['text'] for p in answer['paragraphs']]==['Test the draw consistency.']
    assert 'unsupported_healing_withheld' in answer['notices']


def test_active_allocations_include_exact_complete_printed_text(sources):
    before={k:p.read_bytes() for k,p in sources.paths.items()}
    e=context(request('Explain the current deck.',include_deck=True,revision=7,primary_context='active_deck'),
        Sources(**sources.paths),dict(turns=[],printings=[],artifacts={}))
    active=next(v for v in e['evidence'] if v['id']=='active-deck')['value']
    assert active['printed_cards']
    import sqlite3
    with sqlite3.connect(sources.paths['cards']) as db:
        for allocation in active['printed_cards']:
            raw=json.loads(db.execute('SELECT raw FROM cards WHERE id=?',(allocation['printing'],)).fetchone()[0])
            for key in ('attacks','abilities','effect'):
                if key in raw:assert allocation['card'][key]==raw[key]
    assert before=={k:p.read_bytes() for k,p in sources.paths.items()}
