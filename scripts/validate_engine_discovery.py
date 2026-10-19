"""Offline source-oracle quality/performance audit, never a provider call."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics
import time
import tracemalloc
from collections import Counter
from pokelab.discovery_catalog import DiscoveryCatalog
from pokelab.engine_discovery import EngineDiscovery,Request,Limits,resource,byte_size


def process_memory():
    try:
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD),*[(name,ctypes.c_size_t) for name in ('peak_working','working','peak_page','page','peak_nonpage','nonpage','pagefile','peak_pagefile')]]
        c=Counters();c.cb=ctypes.sizeof(c)
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        read=ctypes.windll.psapi.GetProcessMemoryInfo
        read.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD];read.restype=wintypes.BOOL
        if not read(current(),ctypes.byref(c),c.cb):raise OSError('Process memory reading unavailable')
        return dict(working_set=c.working,peak_working_set=c.peak_working)
    except (AttributeError,OSError):return None


def run(db=None):
    path=Path(__file__).resolve().parents[1]/'tests/test_engine_discovery.py'
    spec=importlib.util.spec_from_file_location('discovery_oracle',path);oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
    cases=[]
    for case in oracle.CORPUS['cases']:
        tracemalloc.start();start=time.perf_counter();explorer,request=oracle.prepare(case)
        result=explorer.discover(request);elapsed=(time.perf_counter()-start)*1000
        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        complete=oracle.complete(result);expected=oracle.expected_printings(case)
        found=any({c['printing'] for c in h['cards']}==expected for h in complete)
        violations=[oracle.independently_check_sequence(case,h)[1] for h in complete if not oracle.independently_check_sequence(case,h)[0]]
        cases.append(dict(id=case['id'],negative=bool(case.get('negative')),expected=sorted(expected),found=found,
            complete_chains=len(complete),independent_flow_violations=violations,
            hypothesis_count=len(result['hypotheses']),context_bytes=byte_size(result),
            source_preserved=all(e['interpretation']['raw_text']==explorer.entries[eid][3].raw_text
                and e['interpretation']['structured_json']==explorer.entries[eid][3].structured_json for eid,e in result['evidence'].items()),
            unresolved_requirements=sum(len(h['unresolved_requirements']) for h in result['hypotheses']),
            missing_resources=sum(len(h['missing_resources']) for h in result['hypotheses'])+len(result['diagnostics'].get('unresolved_resource_frontier',[])),
            runtime_with_tracing_ms=elapsed,traced_peak_bytes=peak,diagnostics=result['diagnostics'],stops=result['stops'],
            chains=[dict(cards=[c['printing'] for c in h['cards']],flow_status=h['flow_status'],classification=h['classification'],
                sequence=[s['printing'] for s in h['sequence']],blockers=h['blockers'],support_edges=h['potential_requirement_support']) for h in result['hypotheses']]))
    positive=[c for c in cases if not c['negative']];negative=[c for c in cases if c['negative']]
    out=dict(version=1,corpus_sha256=oracle.CORPUS['corpus_sha256'],review=oracle.CORPUS['review'],
        scenarios=len(cases),positive_scenarios=len(positive),negative_scenarios=len(negative),
        complete_chain_recall=sum(c['found'] for c in positive)/len(positive),
        false_complete_negative_cases=sum(c['complete_chains']>0 for c in negative),
        independently_checked_flow_violations=sum(len(c['independent_flow_violations']) for c in cases),
        evidence_losses=sum(not c['source_preserved'] for c in cases),
        complete_chain_card_counts=dict(Counter(len(h['cards']) for c in cases for h in c['chains'] if h['flow_status']=='complete_under_stated_conditions')),
        retrieval_calls_range=[min(c['diagnostics'].get('retrieval_calls',0) for c in cases),max(c['diagnostics'].get('retrieval_calls',0) for c in cases)],
        repeated_searches_avoided=sum(c['diagnostics'].get('repeated_searches_avoided',0) for c in cases),
        synthetic_source_cards=len(oracle.CORPUS['cards']),published_source_printings=len(oracle.CORPUS['actual_records']),
        context_bytes_range=[min(c['context_bytes'] for c in cases),max(c['context_bytes'] for c in cases)],
        traced_peak_bytes_range=[min(c['traced_peak_bytes'] for c in cases),max(c['traced_peak_bytes'] for c in cases)],
        runtime_with_tracing_ms_range=[min(c['runtime_with_tracing_ms'] for c in cases),max(c['runtime_with_tracing_ms'] for c in cases)],
        current_agent_prompt_bytes_added=0,model_calls=0,cases=cases)
    keys=['draw','discard','mill','top','recover']
    index=oracle.ComplementaryIndex([oracle.record(oracle.CORPUS['cards'][key]) for key in keys])
    varied=EngineDiscovery(index).discover(Request(objective=oracle.Q('produces','card',destination_zone='discard_pile'),available=(resource('card','deck'),)))
    out['diversity_probe']=dict(complete_combinations=len(oracle.complete(varied)),
        combinations=[[card['printing'] for card in h['cards']] for h in oracle.complete(varied)])
    if db:
        cache=DiscoveryCatalog();before=process_memory();start=time.perf_counter();index=cache.get(db)
        cold=(time.perf_counter()-start)*1000;after=process_memory()
        start=time.perf_counter();same=cache.get(db);warm=(time.perf_counter()-start)*1000
        request=Request(seed_printing='me01-025',available=(resource('energy_card','attached_to_this_pokemon',2,['Fire'],restrictions=['Basic']),))
        start=time.perf_counter();explorer=EngineDiscovery(index);prepare=(time.perf_counter()-start)*1000
        start=time.perf_counter();result=explorer.discover(request,Limits(retrieval_calls=12,expansions=32,branching=4,seconds=10))
        elapsed=(time.perf_counter()-start)*1000
        out['catalog_benchmark']=dict(printings=len({e[3].printing for e in index.entries}),components=len(index.entries),
            cold_index_ms=cold,warm_index_ms=warm,reused=same is index,builds=cache.builds,
            memory_before=before,memory_after=after,discovery_interface_setup_ms=prepare,discovery_ms=elapsed,context_bytes=byte_size(result),
            diagnostics=result['diagnostics'],stops=result['stops'],
            hypotheses=[dict(cards=[c['printing'] for c in h['cards']],flow_status=h['flow_status'],verification=h['verification']) for h in result['hypotheses']],
            limitation='Performance/feasibility sample only, not catalog-wide recall or precision validation. Working set includes Python process and allocator overhead.')
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--db');parser.add_argument('--output',required=True);args=parser.parse_args()
    report=run(args.db);Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('cases','catalog_benchmark')},indent=2))
    if 'catalog_benchmark' in report:print(json.dumps(report['catalog_benchmark'],indent=2))
