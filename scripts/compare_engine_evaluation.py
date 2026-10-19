"""Offline, reproducible M5 architecture comparison; writes only requested JSON."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from engine_evaluation_benchmark import comparison_case,corpus_case,CORPUS,DEVELOPMENT,HOLDOUT
from pokelab.engine_evaluation import EngineEvaluator,APPROACHES,evaluation_packet
from pokelab.engine_discovery import byte_size,Limits
import engine_discovery_benchmark as db
from test_engine_discovery_benchmark import CASES,FINAL_CASES


def catalog_probe(path):
    import sqlite3
    from contextlib import closing
    from pokelab.discovery_catalog import DiscoveryCatalog,fingerprint
    from pokelab.engine_discovery import EngineDiscovery,Request,resource
    from validate_engine_discovery import process_memory
    path=Path(path).resolve();before=fingerprint(path);cache=DiscoveryCatalog()
    start=time.perf_counter();index=cache.get(path);cold=(time.perf_counter()-start)*1000
    samples=[]
    for printing in ('me01-025','sv08.5-044','sv07-136'):
        request=Request(seed_printing=printing,available=(resource('energy_card','attached_to_this_pokemon',2,['Fire'],restrictions=['Basic']),) if printing=='me01-025' else ())
        packet=EngineDiscovery(index).discover(request,Limits(retrieval_calls=12,expansions=32))
        ids=sorted({c['printing'] for h in packet['hypotheses'] for c in h['cards']})
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            found=db.execute('SELECT c.raw,c.checked_at,p.functional_id,p.standard FROM cards c JOIN gameplay_printings p ON p.printing_id=c.id WHERE c.id IN ('+','.join('?' for _ in ids)+')',ids).fetchall() if ids else []
        rows=[dict(card=json.loads(r[0]),checked_at=r[1],functional_identity=r[2],standard=r[3]) for r in found]
        mem_before=process_memory();start=time.perf_counter();evaluator=EngineEvaluator(index,rows)
        setup=(time.perf_counter()-start)*1000;mem_after=process_memory()
        start=time.perf_counter();result=evaluator.evaluate(packet);elapsed=(time.perf_counter()-start)*1000
        samples.append(dict(printing=printing,hypotheses=len(result['hypotheses']),index_interface_setup_ms=setup,
                            evaluation_ms=elapsed,input_bytes=byte_size(packet),output_bytes=byte_size(result),
                            memory_before=mem_before,memory_after=mem_after,
                            assessments=result['assessments']))
    return dict(components=len(index.entries),printings=len({e[3].printing for e in index.entries}),
                cold_shared_index_ms=cold,samples=samples,catalog_bytes_unchanged=before==fingerprint(path),
                limitation='Three feasibility samples; no catalog-wide strategic accuracy or recall claim.')


def run(database_path=None):
    cases=[]
    for partition,specs in [('development',DEVELOPMENT),('holdout',HOLDOUT)]:
        for spec in specs:
            index,rows,p=comparison_case(**spec)
            assert len(p['hypotheses'])==2
            expected='known_resource_efficiency' if not any(spec.get(k) for k in ('conditional','stage','payoff','supporter')) else 'retain_tradeoff_or_unresolved'
            cases.append((partition,spec['prefix'],index,rows,p,expected))
    for case in CORPUS['cases']:
        index,rows,p=corpus_case(case)
        cases.append(('cross_mechanics',case['id'],index,rows,p,None))
    for case in [*CASES,*FINAL_CASES]:
        explorer,request,annotation=db.build(case)
        p=explorer.discover(request,Limits(**db.SPEC['limits']))
        cases.append(('discovery_transfer',case['id'],explorer.index,annotation['source_rows'],p,None))
    report=dict(scope='Deterministic source-ledger and comparison oracle, not competitive validation.',
                corpus_sha256=hashlib.sha256(json.dumps(DEVELOPMENT+HOLDOUT,sort_keys=True).encode()).hexdigest(),
                case_count=len(cases),comparative_cases=len(DEVELOPMENT)+len(HOLDOUT),architectures={})
    for approach in APPROACHES:
        measurements=[];counts=dict(comparisons=0,correct_comparison_decisions=0,cost_explanations=0,
                                   retained_hypotheses=0,source_preservation_failures=0,unexpected_contradictions=0,
                                   numerical_odds_claims=0,export_refusals=0,model_calls=0)
        timings=[];peaks=[];sizes=[]
        for partition,name,index,rows,p,expected in cases:
            evaluator=EngineEvaluator(index,rows)
            tracemalloc.start();start=time.perf_counter()
            r=evaluator.evaluate(p,approach=approach)
            elapsed=(time.perf_counter()-start)*1000;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            # Separate warm runtime from the tracing instrumentation overhead.
            warm=[]
            for _ in range(3):
                start=time.perf_counter();evaluator.evaluate(p,approach=approach);warm.append((time.perf_counter()-start)*1000)
            elapsed=statistics.median(warm)
            size=byte_size(r);timings.append(elapsed);peaks.append(peak);sizes.append(size)
            counts['retained_hypotheses']+=len(r['hypotheses'])
            counts['source_preservation_failures']+=int(r['evidence']!=p['evidence'] or r['hypotheses']!=p['hypotheses'] or r['request']!=p['request'])
            counts['unexpected_contradictions']+=sum(a['mechanical_status']=='contradicted' for a in r['assessments'])
            counts['numerical_odds_claims']+=sum(a['dimensions']['consistency']['numerical_setup_odds'] is not None for a in r['assessments'])
            if expected:
                counts['comparisons']+=1
                relation=r['comparisons'][0]['relation']
                # Abstention by a baseline is not a false claim, but does not answer the comparison oracle.
                counts['correct_comparison_decisions']+=int(relation==expected)
                counts['cost_explanations']+=int(bool(r['comparisons'][0].get('known_cost_differences')))
            else:relation=None
            try:evaluation_packet(r)
            except ValueError:counts['export_refusals']+=1
            measurements.append(dict(partition=partition,id=name,input_bytes=byte_size(p),output_bytes=size,
                                     hypotheses=len(r['hypotheses']),relation=relation,expected=expected,
                                     elapsed_ms=elapsed,peak_incremental_bytes=peak))
        report['architectures'][approach]=dict(counts=counts,median_ms=statistics.median(timings),max_ms=max(timings),
                                             max_incremental_bytes=max(peaks),max_output_bytes=max(sizes),cases=measurements)
    report['selection']=dict(approach='dependency_pareto',rationale=[
        'Source-verified ledger shared with all views, no scalar or tournament signal.',
        'Answers narrow efficiency comparisons and explains tradeoffs while retaining every hypothesis.',
        'Strict gating abstains on conditional candidates before presenting measured cost differences.',
        'Independent dimensional baseline is useful description but provides no comparison decision.',
        'No measured competitive quality, global TCG legality or numerical setup reliability claimed.'])
    if database_path:report['catalog_probe']=catalog_probe(database_path)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--db');args=parser.parse_args()
    report=run(args.db);Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('architectures','catalog_probe')},indent=2))
    print(json.dumps({k:{n:v for n,v in r.items() if n!='cases'} for k,r in report['architectures'].items()},indent=2))
