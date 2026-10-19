"""Network-free frozen-corpus audit. Run from any directory with the dev venv."""
import argparse
import collections
import importlib.util
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Optional complete JSON evidence file')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'src'))
    spec=importlib.util.spec_from_file_location('cross_card_context_tests',root/'tests/test_agent_cross_card_context.py')
    tests=importlib.util.module_from_spec(spec);spec.loader.exec_module(tests)
    rows=[tests.assess(i,mode,profile) for i in range(len(tests.RECORDS)) for mode in tests.MODES for profile in tests.PROFILES]
    def counts(group):
        return dict(cases=len(group),failures=sum(r['unexpected'] for r in group),safe_refusals=sum(r['status']=='refused' for r in group))
    summary=dict(corpus_sha256=tests.CORPUS['records_sha256'],cards=len(tests.RECORDS),**counts(rows),
        by_mode={mode:counts([r for r in rows if r['mode']==mode]) for mode in tests.MODES},
        by_profile={},complexity_tertiles={},
        lost_fields=dict(collections.Counter(loss['field'] for r in rows for loss in r.get('losses',[]))))
    for profile in tests.PROFILES:
        group=[r for r in rows if r['profile']==profile];fitted=[r for r in group if r['status']=='fitted']
        summary['by_profile'][profile]=dict(**counts(group),before_min=min(r['before_bytes'] for r in group),before_max=max(r['before_bytes'] for r in group),
            after_min=min((r['after_bytes'] for r in fitted),default=None),after_max=max((r['after_bytes'] for r in fitted),default=None))
    ordered=sorted(range(len(tests.RECORDS)),key=lambda i:(tests.RECORDS[i]['mechanical_bytes'],i))
    for label,start in [('short',0),('medium',16),('long',32)]:
        indices=set(ordered[start:start+16]);group=[r for r in rows if r['index'] in indices]
        summary['complexity_tertiles'][label]=dict(cards=len(indices),**counts(group),combined=counts([r for r in group if r['profile']=='combined']))
    if args.output:args.output.write_text(json.dumps(dict(summary=summary,cases=rows),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return int(bool(summary['failures']))


if __name__=='__main__':raise SystemExit(main())
