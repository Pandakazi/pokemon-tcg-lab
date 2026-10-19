"""Reproducible offline relationship audit; no provider or workspace writes."""
import argparse
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time
from pokelab.complementary_retrieval import ComplementaryIndex,evidence_packet


def run(database=None):
    test=Path(__file__).resolve().parents[1]/'tests/test_complementary_retrieval.py'
    spec=importlib.util.spec_from_file_location('retrieval_oracle',test)
    oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
    rows=oracle.records();started=time.perf_counter();index=ComplementaryIndex(rows)
    build_ms=(time.perf_counter()-started)*1000
    measures=[];durations=[];packets=[]
    for name,q,positive,negative in oracle.ORACLE:
        for _ in range(5):
            start=time.perf_counter();result=index.search(q,limit=100)
            durations.append((time.perf_counter()-start)*1000)
        ids=oracle.printed(result);expected={oracle.resolve(x) for x in positive};excluded={oracle.resolve(x) for x in negative}
        size=len(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode())
        packets.append(size)
        measures.append(dict(query=name,relevant=len(expected),retrieved_relevant=len(ids&expected),
            labeled_negatives=len(excluded),false_positives=len(ids&excluded),
            unadjudicated_printings=sorted(ids-expected-excluded),context_bytes=size,
            results=[dict(printing=h['printing'],name=h['name'],status=h['status'],path=h['path'],eligibility=h['eligibility']) for h in result['results']]))
    positive=sum(m['relevant'] for m in measures);negative=sum(m['labeled_negatives'] for m in measures)
    out=dict(version=1,oracle='Independent source-text annotations; not an external rules-expert review.',
        corpus_cards=len(rows),corpus_components=len(index.entries),queries=len(measures),
        snapshot_hash=index.snapshot_hash,positive_pairs=positive,labeled_negative_pairs=negative,
        recall=sum(m['retrieved_relevant'] for m in measures)/positive,
        false_positive_rate=sum(m['false_positives'] for m in measures)/negative,
        unadjudicated_results='Listed separately; these are neither measured true positives nor measured false positives.',
        build_ms=build_ms,search_median_ms=statistics.median(durations),search_p95_ms=sorted(durations)[int(len(durations)*.95)],
        export_bytes_min=min(packets),export_bytes_max=max(packets),default_agent_context_added_bytes=0,
        budget='Opt-in full-source export refuses overflow; combined production input guards remain required and unchanged.',
        cases=measures)
    if database:
        start=time.perf_counter();local=ComplementaryIndex.from_database(database)
        elapsed=(time.perf_counter()-start)*1000
        queries=[oracle.ORACLE[i][1] for i in (0,4,12,9,16)]
        times=[];examples=[]
        for q in queries:
            start=time.perf_counter();r=local.search(q,limit=20);times.append((time.perf_counter()-start)*1000)
            examples.append(dict(query=asdict(q),total_candidates=r['total_candidates'],
                packet_bytes=len(json.dumps(r,ensure_ascii=False,separators=(',',':')).encode()),
                results=[dict(printing=h['printing'],name=h['name'],status=h['status'],eligibility=h['eligibility']) for h in r['results']]))
        out['local_catalog']=dict(printings=len({e.printing for _,_,_,e,_ in local.entries}),components=len(local.entries),
            snapshot_hash=local.snapshot_hash,build_ms=elapsed,query_ms=times,examples=examples)
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--db');parser.add_argument('--output',required=True)
    args=parser.parse_args();report=run(args.db)
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('cases','local_catalog')},indent=2))
    if 'local_catalog' in report:print(json.dumps({k:v for k,v in report['local_catalog'].items() if k!='examples'},indent=2))
