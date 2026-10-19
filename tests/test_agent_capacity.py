"""Product capacity/contract qualification; no sockets or user-state writes."""
from copy import deepcopy
from dataclasses import replace
import json
import httpx
import pytest
from pokelab import agent_providers as providers
from pokelab.agent_capacity import STANDARD, DEEP, capacity, workload, provider_budget_error, MODEL_CAPACITIES
from pokelab.agent_context_budget import fit, size, RequiredContextOverflow
from pokelab.agent_hybrid import parse
from pokelab.agent_conversation import provider_contract
from pokelab.complementary_retrieval import evidence_packet
from pokelab.engine_discovery import discovery_packet, DEFAULT_APPROACH
from pokelab.engine_evaluation import evaluation_packet
from test_agent_cross_card_context import RECORDS, packet


def transport(text='Answer.',finish='stop',calls=None):
    def handle(request):
        if calls is not None:calls.append(json.loads(request.content))
        return httpx.Response(200,json=dict(choices=[dict(message=dict(content=text),finish_reason=finish)],
            usage=dict(prompt_tokens=100,completion_tokens=30)))
    return httpx.MockTransport(handle)


def selection(model='gemini-3.5-flash-lite'):
    return providers.Selection(provider='gemini',model=model)


def test_profile_selection_and_non_overridable_bounds():
    assert (STANDARD.context_bytes,STANDARD.input_bytes,STANDARD.output_tokens)==(131072,196608,8192)
    assert (DEEP.context_bytes,DEEP.input_bytes,DEEP.output_tokens)==(262144,393216,16384)
    for scope in ('conversation','selected_card_research','FINALIZE','RECOMMEND','EXPLORE'):
        assert workload(scope)==STANDARD
    for scope in ('active_deck_research','card_pool_research'):assert workload(scope)==DEEP
    for bad in ('unlimited',None,replace(DEEP,input_bytes=10**9)):
        with pytest.raises(ValueError):capacity(bad)
    assert DEFAULT_APPROACH=='closure_breadth'


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('delta',(-1,0,1))
def test_provider_input_and_output_token_boundaries(profile,delta):
    seen=[]
    result=providers.complete(selection(),'x'*(profile.input_bytes-1+delta),'u',
        transport=transport(calls=seen),max_output=profile.output_tokens,workload=profile.name)
    assert (result.status=='ok')==(delta<=0)
    assert len(seen)==int(delta<=0)
    if seen:assert seen[0]['max_tokens']==profile.output_tokens
    seen=[]
    result=providers.complete(selection(),'s','u',transport=transport(calls=seen),
        max_output=profile.output_tokens+delta,workload=profile.name)
    assert (result.status=='ok')==(delta<=0) and len(seen)==int(delta<=0)


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('delta',(-1,0,1))
def test_answer_bytes_include_utf8_and_wire_escaping(profile,delta):
    # Control characters expand sixfold on the wire, independent of token quota.
    text='界'+('\x01'*(profile.answer_bytes-3+delta))
    result=providers.complete(selection(),'s','u',transport=transport(text),max_output=profile.output_tokens,workload=profile.name)
    assert result.status==('ok' if delta<=0 else 'output_too_large')
    assert result.text==(text if delta<=0 else '')


def test_schema_overhead_qualification_and_provider_caps(monkeypatch):
    assert providers.complete(selection(),'x'*32769,'u',transport=transport()).status=='request_budget_exceeded'
    assert providers.complete(selection(),'s','u',max_output=8192,transport=transport()).status=='request_budget_exceeded'
    assert providers.complete(selection(),'s','u',max_output=8192,workload='unlimited',transport=transport()).status=='request_budget_exceeded'
    assert providers.complete(selection(),'s','u',max_output=8192,workload='standard',
        response_schema={'x':'a'*STANDARD.input_bytes},transport=transport()).status=='request_budget_exceeded'
    assert provider_budget_error(selection('future-model'),DEEP,10,16384)=='model_capacity_unverified'
    caps=MODEL_CAPACITIES[('gemini','gemini-3.5-flash-lite')]
    monkeypatch.setitem(MODEL_CAPACITIES,('gemini','small'),replace(caps,input_tokens=5000,output_tokens=100))
    assert provider_budget_error(selection('small'),STANDARD,10,101)=='model_output_budget_exceeded'
    assert provider_budget_error(selection('small'),STANDARD,4900,100)=='model_input_budget_exceeded'
    # A verified smaller model is enforced even by mocks.
    assert providers.complete(selection('small'),'s','u',max_output=8192,workload='standard',transport=transport()).status=='model_output_budget_exceeded'
    monkeypatch.delenv('POKELAB_7B_LIVE_AUTHORIZATION',raising=False)
    assert providers.complete(selection(),'s','u',max_output=8192,workload='standard').status=='live_not_authorized'
    assert providers.complete(selection('future-model'),'s','u',max_output=8192,workload='standard').status=='model_capacity_unverified'


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('index',range(48),ids=[r['card']['id'] for r in RECORDS])
@pytest.mark.parametrize('mode',('new','modify','followup'))
@pytest.mark.parametrize('pressure',('ordinary','near','essential_over','combined'))
def test_cross_card_new_capacity_preserves_full_evidence(profile,index,mode,pressure):
    source=packet(index,mode)
    if pressure!='ordinary':
        # Essential source text, not expendable padding in provenance/history.
        amount=profile.context_bytes-size(source)+(2000 if pressure=='essential_over' else -2000)
        source['candidate_sandbox']['candidates'][0]['effect']='x'*max(0,amount)
    before=deepcopy(source)
    system_bytes=profile.input_bytes-profile.context_bytes+4000 if pressure=='combined' else 5000
    limit=min(profile.context_bytes,profile.input_bytes-system_bytes)
    if pressure in ('essential_over','combined'):
        with pytest.raises(RequiredContextOverflow) as error:fit(source,limit)
        assert error.value.diagnostics['provider_called'] is False
    else:
        fitted=fit(source,limit)
        assert size(fitted)<=limit and size(fitted)+system_bytes<=profile.input_bytes
        for key in ('strategic_intent','selected_core','build_constraints','selected','evidence'):
            assert fitted[key]==source[key]
        for old,new in zip(source['candidate_sandbox']['candidates'],fitted['candidate_sandbox']['candidates'],strict=True):
            assert all(new.get(k)==v for k,v in old.items() if k not in ('rarity','ranking_provenance','presentation_provenance'))
        if mode!='new':
            assert fitted['current_generated_deck']==source['current_generated_deck']
            assert fitted['pending_changes']==source['pending_changes']
    assert source==before


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('export',(evidence_packet,discovery_packet,evaluation_packet))
def test_research_exports_all_or_refuse(profile,export):
    for delta in (-1,0,1):
        obj={'evidence':'x'*(profile.context_bytes-len('{"evidence":""}')+delta)}
        assert size(obj)==profile.context_bytes+delta
        before=deepcopy(obj)
        if delta>0:
            with pytest.raises(ValueError):export(obj,workload=profile.name)
        else:assert export(obj,workload=profile.name)
        assert obj==before
    obj={'essential':'complete'}
    assert export(obj,workload=profile.name,existing_input_bytes=profile.input_bytes-size(obj))
    with pytest.raises(ValueError):export(obj,workload=profile.name,existing_input_bytes=profile.input_bytes-size(obj)+1)


@pytest.mark.parametrize('payload,issue',[
    ({'name':'Deck','cards':[{'candidate_id':'exact','quantity':60}]},'action_discriminator_missing'),
    ({'changes':[{'action':'add','candidate_id':'exact','quantity':60}]},'action_discriminator_missing'),
    ({'type':'anything','cards':[]},'action_discriminator_invalid'),
    ({'type':'generated_deck','cards':{}},'action_summary_malformed'),
    ({'type':'generated_deck','cards':[{'candidate_id':'exact','quantity':True}]},'action_quantity_invalid'),
    ({'type':'generated_deck','cards':[{'candidate_id':'exact','quantity':0}]},'action_quantity_invalid'),
    ({'type':'generated_deck','cards':[{'candidate_id':'exact','quantity':'4'}]},'action_quantity_invalid'),
])
def test_malformed_actions_are_not_reinterpreted(payload,issue):
    prose,proposal,issues=parse('Explanation. <POKELAB_ACTIONS>'+json.dumps(payload)+'</POKELAB_ACTIONS>',False)
    assert issue in issues and proposal is None
    assert prose=='Explanation.'


def test_construction_contract_and_truncation_are_distinct():
    final,_=provider_contract('FINALIZE')
    ordinary,_=provider_contract('EXPLORE')
    assert 'Zero artifacts is normal.' not in final and 'Zero artifacts is normal.' in ordinary
    assert 'discriminator is mandatory' in final
    result=providers.complete(selection(),'s','u',transport=transport('Unfinished',finish='length'),
        max_output=8192,workload='standard')
    assert result.status=='incomplete_or_blocked_output' and result.finish_reason=='length' and not result.text
    assert result.output_tokens==30


def test_long_but_bounded_typed_artifact_is_not_a_truncation():
    # Valid field lengths can exceed the former 8-KiB block guard. Parsing this
    # shape does not establish catalog identity, legality or completion.
    from pokelab.agent_capacity import ACTION_BYTES
    value={'type':'generated_deck','name':'A complete-sized proposal','cards':[
        {'candidate_id':str(i).zfill(100),'card_name':str(i).zfill(100),'quantity':1} for i in range(60)]}
    encoded=json.dumps(value)
    assert 8192<len(encoded.encode())<ACTION_BYTES
    _,proposal,issues=parse('<POKELAB_ACTIONS>'+encoded+'</POKELAB_ACTIONS>',False)
    assert not issues and len(proposal.cards)==60 and sum(c.quantity for c in proposal.cards)==60
    value['rationale']='x'*ACTION_BYTES
    _,proposal,issues=parse('<POKELAB_ACTIONS>'+json.dumps(value)+'</POKELAB_ACTIONS>',False)
    assert proposal is None and issues==['action_summary_overflow']


def test_product_evidence_can_expand_without_raising_qualification_cap():
    from pokelab.agent_context import build
    from pokelab.agent_context_models import Request
    from datetime import date
    request=Request(question='Explain this card',printing='some-exact-card',as_of=date(2026,10,15))
    with pytest.raises(ValueError):build(request,None,cap_bytes=STANDARD.context_bytes)
    with pytest.raises(ValueError):build(request,None,cap_bytes=STANDARD.context_bytes+1,workload='standard')


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('delta',(-1,0,1))
def test_provider_context_bytes_are_separate_from_combined_bytes(profile,delta):
    seen=[]
    result=providers.complete(selection(),'s','x'*(profile.context_bytes+delta),
        transport=transport(calls=seen),max_output=profile.output_tokens,workload=profile.name)
    assert result.status==('ok' if delta<=0 else 'context_budget_exceeded')
    assert len(seen)==int(delta<=0)


@pytest.mark.parametrize('profile',(STANDARD,DEEP),ids=lambda p:p.name)
@pytest.mark.parametrize('delta',(0,1))
def test_wire_response_has_its_own_bound(profile,delta):
    wire={'choices':[{'message':{'content':'Answer.'},'finish_reason':'stop'}],'padding':''}
    raw=json.dumps(wire)
    wire['padding']='x'*(profile.response_bytes-len(raw.encode())+delta)
    raw=json.dumps(wire).encode()
    assert len(raw)==profile.response_bytes+delta
    result=providers.complete(selection(),'s','u',max_output=profile.output_tokens,workload=profile.name,
        transport=httpx.MockTransport(lambda request:httpx.Response(200,content=raw)))
    assert result.status==('ok' if delta==0 else 'response_too_large')


def test_large_unterminated_block_is_not_repaired_by_the_parser():
    prose,proposal,issues=parse('Explanation. <POKELAB_ACTIONS>'+(' '*DEEP.answer_bytes),False)
    assert prose=='Explanation.' and proposal is None and issues==['action_summary_malformed']
