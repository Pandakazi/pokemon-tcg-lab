"""M5 source-authored comparison oracle, independent of evaluator conclusions.

Synthetic cards are explicit test instruments, not official or expert-reviewed
TCG rulings. Holdout parameters are frozen separately from development cases.
"""
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from pokelab.complementary_retrieval import ComplementaryIndex, RelationshipQuery as Q
from pokelab.engine_discovery import EngineDiscovery, Request, Limits, resource
from pokelab.functional_index import gameplay_signature

CORPUS = json.loads((Path(__file__).parent/'fixtures/engine_discovery_corpus.json').read_text(encoding='utf-8'))


def record(card):
    return dict(card=deepcopy(card), functional_identity='gameplay:'+hashlib.sha256(gameplay_signature(card).encode()).hexdigest()[:32],
                standard=1, checked_at='M5-synthetic-source-oracle')


def comparison_case(quantity=1, *, conditional=False, stage=False, payoff=False, supporter=False, prefix='dev'):
    """Two paths, same stock and objective: recover to hand vs recover to deck+draw.

    Source oracle: both yield q hand cards; 2 vs 3 effect activations. Never
    assert setup speed, probability, KO or full-game superiority.
    """
    q=quantity; word='card' if q==1 else 'cards'; large=q+1 if payoff else q
    def card(key,text):
        return dict(id=prefix+'-'+key,name=prefix+' '+key,category='Trainer',trainerType='Item',effect=text)
    texts=[('mill', f'Discard the top {large} cards of your deck.'),
           ('direct', f'Put {q} {word} from your discard pile into your hand.'),
           ('bridge', f'Put {large} cards from your discard pile into your deck.'),
           ('draw', f'Draw {large} cards.')]
    cards=[card(k,t) for k,t in texts]
    if supporter: cards[1]['trainerType']='Supporter'
    if conditional:
        cards[1]['effect']='If your opponent has exactly 3 Prize cards remaining, '+cards[1]['effect'][0].lower()+cards[1]['effect'][1:]
    if stage:
        cards[3]=dict(id=prefix+'-draw',name=prefix+' draw',category='Pokemon',stage='Stage2',evolveFrom=prefix+' middle',
                      abilities=[dict(name='Access',effect=texts[3][1])])
        cards += [dict(id=prefix+'-middle',name=prefix+' middle',category='Pokemon',stage='Stage1',evolveFrom=prefix+' base',
                       abilities=[dict(effect='Heal 10 damage from this Pokémon.')]),
                  dict(id=prefix+'-base',name=prefix+' base',category='Pokemon',stage='Basic',abilities=[dict(effect='Heal 20 damage from this Pokémon.')])]
    rows=[record(c) for c in cards]
    index=ComplementaryIndex(rows)
    # Actual M4 output: no evaluator-authored sequence/interpretation.
    packet=EngineDiscovery(index).discover(Request(objective=Q('produces','card',destination_zone='hand',owner='controller'),
                        available=(resource('card','deck_top',large),),quantity=q),Limits(hypotheses=16,expansions=128))
    desired=[{prefix+'-mill',prefix+'-direct'}, {prefix+'-mill',prefix+'-bridge',prefix+'-draw'}]
    hs=[]
    for wanted in desired:
        matches=[h for h in packet['hypotheses'] if {c['printing'] for c in h['cards']}==wanted]
        if matches: hs.append(matches[0])
    packet['hypotheses']=hs
    used={c['effect_id'] for h in hs for c in h['cards']}
    packet['evidence']={k:v for k,v in packet['evidence'].items() if k in used}
    return index,rows,packet


def corpus_case(case):
    rows=[deepcopy(r) for r in CORPUS['actual_records'] if r['card']['id'] in case.get('actual_printings',[])] if case.get('actual') else []
    rows += [record(CORPUS['cards'][k]) for k in case.get('cards',[])]
    index=ComplementaryIndex(rows)
    request=Request(seed_printing=(case['seed'] if case.get('actual') else 'engine-'+case['seed']) if case.get('seed') else None,
                    objective=Q(**case['objective']) if 'objective' in case else None,
                    available=tuple(resource(**r) for r in case['available']))
    return index,rows,EngineDiscovery(index).discover(request)


DEVELOPMENT = [dict(quantity=q, conditional=conditional, stage=stage, prefix=f'dev-{q}-{conditional}-{stage}')
               for q in (1,2,3) for conditional,stage in ((False,False),(True,False),(False,True))]
DEVELOPMENT += [dict(quantity=q, payoff=True, prefix=f'dev-payoff-{q}') for q in (1,2,3)]
DEVELOPMENT += [dict(quantity=q, supporter=True, prefix=f'dev-supporter-{q}') for q in (1,2,3)]
HOLDOUT = [dict(quantity=q, conditional=conditional, stage=stage, prefix=f'holdout-{q}-{conditional}-{stage}')
           for q in (4,5,7) for conditional,stage in ((False,False),(True,False),(False,True))]
HOLDOUT += [dict(quantity=q, payoff=True, prefix=f'holdout-payoff-{q}') for q in (4,5,7)]
HOLDOUT += [dict(quantity=q, supporter=True, prefix=f'holdout-supporter-{q}') for q in (4,5,7)]
