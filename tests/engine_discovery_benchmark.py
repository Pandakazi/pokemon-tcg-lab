"""Deterministic discovery challenges and independent source-flow checks.

The adversarial identity sort deliberately exposes shortlist starvation. Text,
zone, owner and quantity oracle fields are declared without using M2 output.
Development and heldout identity salts are disjoint; no card-name recipes.
"""
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
from pokelab.complementary_retrieval import ComplementaryIndex,RelationshipQuery as Q
from pokelab.engine_discovery import EngineDiscovery,Request,resource
from test_engine_discovery import CORPUS,record,prepare,expected_printings,complete,independently_check_sequence

SPEC=json.loads((Path(__file__).parent/'fixtures/engine_discovery_benchmark.json').read_text(encoding='utf-8'))


def _change(value,variant):
    if isinstance(value,str):
        return value.replace('{R}','{'+variant['symbol']+'}').replace('Fire',variant['type'])
    if isinstance(value,list):return [_change(x,variant) for x in value]
    if isinstance(value,dict):return {k:_change(v,variant) for k,v in value.items()}
    return value


def challenges(spec=None):
    spec=spec or SPEC
    for partition in spec['partitions']:
        for family in spec['families']:
            for variant in spec['variants']:
                for negative in (False,True):
                    yield dict(id='/'.join([partition['id'],family['id'],variant['id'],'negative' if negative else 'positive']),
                        partition=partition,family=family,variant=variant,negative=negative)


def build(case):
    family=case['family'];variant=case['variant'];salt=case['partition']['salt'];n=variant['scale']
    base=next(c for c in CORPUS['cases'] if c['id']==family['base'])
    cards={key:_change(deepcopy(CORPUS['cards'][key]),variant) for key in base['cards']}
    oracle={card['id']:_change(deepcopy(CORPUS['flow_oracle'][key]),variant) for key,card in cards.items()}
    # Scale all source counts uniformly, independently in text and annotations.
    for key,card in cards.items():
        def scale_text(value):
            if isinstance(value,str):return re.sub(r'\b(Draw|Put|Discard|Attach|Place|Move|top) (\d+)',lambda m:m[1]+' '+str(int(m[2])*n),value,flags=re.I)
            if isinstance(value,list):return [scale_text(x) for x in value]
            if isinstance(value,dict):return {k:scale_text(v) if k in ('effect','abilities') else v for k,v in value.items()}
            return value
        cards[key]=scale_text(card)
        for flow in oracle[card['id']]:flow['quantity']*=n
    available=_change(deepcopy(base['available']),variant)
    for s in available:s['amount']=s.get('amount',1)*n
    # Correct helper is late in opaque gameplay-ID order. This changes only
    # synthetic names, not mechanics, and exposes both pagination and starvation.
    helper=cards[family['helper']]
    if n==3:
        helper.update(category='Pokemon',stage='Stage2',evolveFrom='Unfamiliar Intermediate')
    for i in range(1000):
        helper['name']=f"Source helper {salt} {variant['id']} {family['id']} {i}"
        if record(helper)['functional_identity'].split(':')[-1]>'c0000000000000000000000000000000':break
    boundary=record(helper)['functional_identity'];distractors=[];attempt=0
    while len(distractors)<case['partition']['distractors']:
        attempt+=1
        if attempt>10000:raise AssertionError('Opaque-order corpus generation exceeded its bound')
        key=f"distractor-{salt}-{family['id']}-{variant['id']}-{attempt}"
        candidate=dict(id=key,name=key,category='Pokemon',stage='Basic')
        effect=helper.get('effect')
        flows=deepcopy(oracle[helper['id']])
        if family['kind']=='unpaid_counter_cost':
            effect='Discard 1 {R} Energy card from your hand in order to use this Ability. '+effect
            flows.insert(0,dict(resource='energy_card',quantity=1,source='hand',destination='discard_pile',types=['Fire'],source_owner='controller',destination_owner='controller'))
        elif family['kind']=='opponent_source':
            effect=effect.replace('from 1 of your Benched','from 1 of your opponent\'s Benched')
            flows[0]['source_owner']='opponent'
        else:
            effect=re.sub(r'\b'+str(n)+r'\b',str(n+1),effect)
            flows[0]['quantity']=n+1
        candidate['abilities']=[dict(name='Source function',effect=effect)]
        if record(candidate)['functional_identity']>=boundary:continue
        distractors.append(candidate);oracle[key]=flows
    if case['negative']:
        if family['id']=='counter-pair':
            text=helper.pop('effect')
            helper['abilities']=[dict(effect='Discard 1 {R} Energy card from your hand in order to use this Ability. '+text)]
            oracle[helper['id']].insert(0,dict(resource='energy_card',quantity=1,source='hand',destination='discard_pile',types=['Fire'],source_owner='controller',destination_owner='controller'))
        elif family['id']=='counter-bridge':
            placement=cards['place-bench'];placement['effect']=placement['effect'].replace('your Benched',"your opponent's Active")
            oracle[placement['id']][0]['destination_owner']='opponent'
            oracle[placement['id']][0]['destination']='active'
        else:
            for s in available:s['amount']=max(0,s['amount']-1)
    rows=[record(c) for c in [*cards.values(),*distractors]]
    query=Q(**_change(deepcopy(base['objective']),variant))
    request=Request(objective=query,available=tuple(resource(**s) for s in available))
    expected={c['id'] for c in cards.values()}
    return EngineDiscovery(ComplementaryIndex(rows)),request,dict(expected=expected,oracle=oracle,
        available=available,source_rows=rows,negative=case['negative'],goal=asdict(query),root=cards[base['expected'][-1]]['id'])


def check_sequence(h,annotation):
    """Strict independently annotated ledger: unknown sources are errors."""
    stock={};counts={}
    for s in annotation['available']:
        key=(s['resource'],s['zone'],'controller',tuple(s.get('types',())))
        stock[key]=stock.get(key,0)+s['amount']
    for step in h['sequence']:
        printing=step['printing'];counts[printing]=counts.get(printing,0)+1
        if counts[printing]>1:return False,'unprinted_repetition'
        if printing not in annotation['oracle']:return False,'unknown_source_card'
        for flow in annotation['oracle'][printing]:
            n=flow['quantity'];types=tuple(flow['types'])
            if flow['source']:
                key=(flow['resource'],flow['source'],flow['source_owner'],types)
                if stock.get(key,0)<n:return False,dict(reason='unavailable_resource',key=key,required=n,available=stock.get(key,0))
                stock[key]-=n
            if flow['destination']:
                key=(flow['resource'],flow['destination'],flow['destination_owner'],types)
                stock[key]=stock.get(key,0)+n
    executed=set(counts)
    if executed!={c['printing'] for c in h['cards']}:return False,'unexecuted_constituent'
    root=annotation['root'];query=annotation['goal']
    if root not in executed:return False,'objective_effect_not_executed'
    if query['relation']!='action':
        matched=False
        for flow in annotation['oracle'][root]:
            if flow['resource']!=query['resource']:continue
            if query['source_zone'] and flow['source']!=query['source_zone']:continue
            if query['destination_zone'] and flow['destination']!=query['destination_zone']:continue
            if query['types'] and not set(query['types'])<=set(flow['types']):continue
            owner=flow['source_owner'] if query['relation']=='consumes' else flow['destination_owner']
            if query['owner'] and owner!=query['owner']:continue
            matched=True
        if not matched:return False,'objective_relationship_not_in_source_oracle'
    return True,None


def source_fingerprint(annotation):
    return hashlib.sha256(json.dumps(annotation['source_rows'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
