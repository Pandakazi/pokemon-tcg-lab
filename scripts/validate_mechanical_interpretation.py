"""Offline M2 oracle/coverage audit. Never calls a model or mutates source data."""
import argparse
from collections import Counter
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Optional JSON evidence destination')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(root/'src'),str(root/'tests')]
    spec=importlib.util.spec_from_file_location('mechanics_oracle_tests',root/'tests/test_mechanical_interpretation.py')
    oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
    from pokelab.mechanics_discovery import components,represent
    rows=[oracle.evaluate_case(case)[1] for case in oracle.GOLD['cases']]
    checks=[check for row in rows for check in row['checks']]
    actual=[r for r in rows if r['origin']=='actual']
    summary=dict(version='pokelab-m2-validation-v1',corpus_sha256=oracle.GOLD['corpus_sha256'],
        oracle_method=oracle.GOLD['oracle'],annotated_cases=len(rows),actual_cases=len(actual),
        synthetic_cases=len(rows)-len(actual),actual_cards=len(oracle.GOLD['cards']),
        annotated_field_checks=len(checks),correct_annotated_fields=sum(c['correct'] for c in checks),
        action_sequence_errors=sum(not r['action_claims_correct'] for r in rows),
        annotated_action_claims=sum(r['operation_count'] for r in rows),
        missing_uncertainty_flags=sum(not r['uncertainty_ok'] for r in rows),
        source_preservation_failures=sum(not r['source_preserved'] for r in rows),
        status_counts=dict(Counter(r['status'] for r in rows)),actual_status_counts=dict(Counter(r['status'] for r in actual)),
        cases_with_unresolved_clauses=sum(r['unresolved_clauses']>0 for r in rows),
        unresolved_clause_count=sum(r['unresolved_clauses'] for r in rows))
    # Independent broad source-preservation/coverage audit: these 48 cards have
    # no automatic semantic accuracy labels. Do not count them as a gold score.
    cross=json.loads((root/'tests/fixtures/construction_context_cross_card.json').read_text(encoding='utf-8'))
    effects=[];failures=[];timings=[];sizes=[];base_sizes=[]
    for record in cross['records']:
        card=record['card']
        for kind,index,data in components(card):effects.append((card,represent(card,kind,index,data,'frozen-context-corpus')))
    statuses=Counter()
    for card,effect in effects:
        before=asdict(effect);result=effect.interpret(source_card=card);statuses[result.status]+=1
        if result.raw_text!=effect.raw_text or result.structured_json!=effect.structured_json or asdict(effect)!=before:
            failures.append(effect.id)
        sizes.append(len(json.dumps(asdict(result),ensure_ascii=False,separators=(',',':')).encode()))
        base_sizes.append(len(json.dumps(before,ensure_ascii=False,separators=(',',':')).encode()))
    for iteration in range(3):
        for card,effect in effects:
            start=time.perf_counter();effect.interpret(source_card=card);timings.append((time.perf_counter()-start)*1000)
    ordered=sorted(timings)
    summary['broad_source_audit']=dict(cards=len(cross['records']),components=len(effects),source_or_legacy_mutation_failures=len(failures),
        status_counts=dict(statuses),semantic_accuracy_scored=False,
        interpretation_ms_median=round(statistics.median(timings),4),interpretation_ms_p95=round(ordered[int(.95*(len(ordered)-1))],4),
        timing_samples=len(timings),legacy_json_bytes_mean=round(statistics.mean(base_sizes)),
        opt_in_json_bytes_mean=round(statistics.mean(sizes)),default_conversation_added_bytes=0)
    output=dict(summary=summary,cases=rows)
    if args.output:args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return int(summary['correct_annotated_fields']!=len(checks) or summary['action_sequence_errors'] or summary['missing_uncertainty_flags'] or summary['source_preservation_failures'] or failures!=[])


if __name__=='__main__':raise SystemExit(main())
