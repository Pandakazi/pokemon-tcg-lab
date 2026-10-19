"""Controlled offline search-policy comparison. No model or strategic scoring."""
import argparse
from dataclasses import asdict
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import engine_discovery_benchmark as b
from pokelab.engine_discovery import SEARCH_APPROACHES,Limits,byte_size
from pokelab.mechanics_discovery import digest


def compare(repeats=3,final_holdout=False):
    limits=Limits(**b.SPEC['limits']);all_cases=[]
    spec=dict(b.SPEC)
    if final_holdout:spec.update(json.loads((ROOT/'tests/fixtures/engine_discovery_final_holdout.json').read_text(encoding='utf-8')))
    for case in b.challenges(spec):
        explorer,request,annotation=b.build(case)
        all_cases.append((case['id'],case['partition']['id'],explorer,request,annotation,None))
    for case in b.CORPUS['cases']:
        explorer,request=b.prepare(case)
        all_cases.append(('control/'+case['id'],'control',explorer,request,dict(expected=b.expected_printings(case),negative=bool(case.get('negative'))),case))
    rows=[]
    for i,(name,partition,explorer,request,annotation,control) in enumerate(all_cases):
        for approach in (*SEARCH_APPROACHES[i%4:],*SEARCH_APPROACHES[:i%4]):
            timings=[]
            for _ in range(repeats):
                start=time.perf_counter();result=explorer.discover(request,limits,approach=approach);timings.append((time.perf_counter()-start)*1000)
            tracemalloc.start();measured=explorer.discover(request,limits,approach=approach);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            complete=b.complete(result);errors=[];losses=0;valid=[]
            for h in complete:
                correct,reason=b.independently_check_sequence(control,h) if control else b.check_sequence(h,annotation)
                if not correct:errors.append(reason)
                else:valid.append(h)
            for eid,item in result['evidence'].items():
                original=explorer.entries[eid]
                if item['interpretation']!=asdict(original[4]) or item['printing']!=original[3].printing or item['functional_identity']!=original[0]:losses+=1
            found=any({c['printing'] for c in h['cards']}==annotation['expected'] for h in valid)
            source_hash=hashlib.sha256(json.dumps([(e[0],e[3].id,e[3].source_card_hash) for e in explorer.index.entries],sort_keys=True).encode()).hexdigest()
            rows.append(dict(case=name,partition=partition,approach=approach,negative=annotation['negative'],reference_found=found,
                valid_complete_combinations=len(valid),false_complete=bool(annotation['negative'] and complete),flow_errors=errors,source_losses=losses,
                context_bytes=byte_size(result),budget_violation=byte_size(result)>limits.evidence_bytes,
                median_runtime_ms=statistics.median(timings),traced_peak_bytes=peak,
                retrieval_calls=result['diagnostics'].get('retrieval_calls',0),expansions=result['diagnostics'].get('expansions',0),
                stops=result['stops'],source_fingerprint=source_hash,
                complete_printings=[[c['printing'] for c in h['cards']] for h in valid],
                returned_hypothesis_ids=[h['id'] for h in result['hypotheses']]))
    summaries=[]
    for mode in SEARCH_APPROACHES:
        subset=[r for r in rows if r['approach']==mode];positives=[r for r in subset if not r['negative']]
        heldout=[r for r in positives if r['partition'] in ('heldout','final-holdout')]
        summaries.append(dict(approach=mode,cases=len(subset),positive_cases=len(positives),
            reference_recall=sum(r['reference_found'] for r in positives)/len(positives),
            heldout_reference_recall=sum(r['reference_found'] for r in heldout)/len(heldout),
            objective_coverage=sum(r['valid_complete_combinations']>0 for r in positives)/len(positives),
            false_complete_negative_cases=sum(r['false_complete'] for r in subset),
            independent_flow_errors=sum(len(r['flow_errors']) for r in subset),source_losses=sum(r['source_losses'] for r in subset),
            budget_violations=sum(r['budget_violation'] for r in subset),
            complete_combinations=sum(r['valid_complete_combinations'] for r in subset),
            median_runtime_ms=statistics.median(r['median_runtime_ms'] for r in subset),
            p95_runtime_ms=sorted(r['median_runtime_ms'] for r in subset)[int(.95*len(subset))],
            max_traced_peak_bytes=max(r['traced_peak_bytes'] for r in subset),
            retrieval_calls=sum(r['retrieval_calls'] for r in subset),max_context_bytes=max(r['context_bytes'] for r in subset)))
    eligible=[s for s in summaries if not any(s[k] for k in ('false_complete_negative_cases','independent_flow_errors','source_losses','budget_violations'))]
    winner=max(eligible,key=lambda s:(s['heldout_reference_recall'],s['reference_recall'],s['complete_combinations'],-s['median_runtime_ms'],-s['max_traced_peak_bytes'])) if eligible else None
    return dict(version=1,spec_sha256=digest(spec),base_corpus_sha256=b.CORPUS['corpus_sha256'],
        benchmark_implementation_sha256=hashlib.sha256((ROOT/'tests/engine_discovery_benchmark.py').read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256((ROOT/'src/pokelab/engine_discovery.py').read_bytes()).hexdigest(),
        limits=asdict(limits),repeats=repeats,scenarios=len(all_cases),mode_runs=len(rows),
        protocol=b.SPEC['protocol'],selection_protocol=b.SPEC['selection'],summaries=summaries,
        selected_approach=winner['approach'] if winner else None,
        benchmark_review_notes=['Pilot negative counter-bridge labels accidentally enabled valid opponent-Bench decoy chains. Independent flow checks exposed this; corrected negatives use an unavailable opponent Active source. Pilot results retained separately.',
            'Initial development/heldout partitions were examined during refinement; only the separate final-holdout batch is a post-selection generalization check.'],
        limitations=['Finite synthetic source-based oracle plus 25 prior controls; not independent expert rules certification.',
            'Memory covers traced discovery allocations only; shared catalog/index construction excluded.',
            'No conclusion about strategic strength, consistency, legal deck construction or universal catalog recall.',
            'Returned full evidence is bounded; no mandatory source text is shortened.'],cases=rows)


def catalog_comparison(path):
    from pokelab.discovery_catalog import DiscoveryCatalog
    from pokelab.engine_discovery import EngineDiscovery,Request,resource,DEFAULT_APPROACH
    from validate_engine_discovery import process_memory
    before=process_memory();cache=DiscoveryCatalog();start=time.perf_counter();index=cache.get(path)
    cold=(time.perf_counter()-start)*1000;after=process_memory()
    start=time.perf_counter();same=cache.get(path);warm=(time.perf_counter()-start)*1000
    explorer=EngineDiscovery(index)
    requests=[Request(seed_printing='me01-025',available=(resource('energy_card','attached_to_this_pokemon',2,['Fire'],restrictions=['Basic']),)),
        Request(seed_printing='sv08.5-044',available=(resource('damage_counter','in_play',3),resource('energy_card','attached_to_this_pokemon',1,['Darkness']))),
        Request(seed_printing='me03-074',available=(resource('card','deck_top',2),))]
    rows=[];limits=Limits(retrieval_calls=8,expansions=32,seconds=5)
    for request in requests:
        for mode in SEARCH_APPROACHES:
            start=time.perf_counter();result=explorer.discover(request,limits,approach=mode)
            rows.append(dict(seed=request.seed_printing,approach=mode,runtime_ms=(time.perf_counter()-start)*1000,
                complete_hypotheses=len(b.complete(result)),context_bytes=byte_size(result),
                diagnostics=result['diagnostics'],stops=result['stops'],
                hypotheses=[dict(printings=[c['printing'] for c in h['cards']],flow_status=h['flow_status'],verification=h['verification']) for h in result['hypotheses']]))
            if mode==DEFAULT_APPROACH:rows[-1]['selected_discovery_packet']=result
    return dict(limitation='Feasibility/performance only; no catalog-wide relevance or rules-correctness oracle.',
        snapshot_hash=index.snapshot_hash,components=len(index.entries),cold_index_ms=cold,warm_index_ms=warm,
        cache_reused=same is index,index_builds=cache.builds,process_memory_before=before,process_memory_after=after,cases=rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--repeats',type=int,default=3);parser.add_argument('--final-holdout',action='store_true');parser.add_argument('--catalog-only',action='store_true');parser.add_argument('--db');args=parser.parse_args()
    if not 1<=args.repeats<=5:raise ValueError('Comparison repeats must be 1–5')
    if args.catalog_only and not args.db:raise ValueError('Catalog-only comparison requires a database')
    report=catalog_comparison(args.db) if args.catalog_only else compare(args.repeats,args.final_holdout)
    if args.db and not args.catalog_only:report['catalog_comparison']=catalog_comparison(args.db)
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('cases','limitations')},indent=2))
