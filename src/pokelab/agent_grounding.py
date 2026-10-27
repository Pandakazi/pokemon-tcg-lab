"""Narrow factual guards; no claim of general semantic entailment or rules validation."""
import json
import re


def grounding_issue(text, envelope):
    # Set identity alone cannot make a card strategically incompatible.
    if re.search(r'\boff[- ]print\b|\bset[- ]mismatch\b', text, re.I) or (
        re.search(r'\b(?:set|prints?|printing)\b',text,re.I)
        and re.search(r'\b(?:awkward|incompatible|doesn.t fit|mismatch|out.of.place)\b',text,re.I)):
        return 'printing_judgment_withheld'
    if not re.search(r'\bheal(?:s|ing)?\b|recover[^.!?]*damage',text,re.I): return None
    if re.search(r'\b(?:not|never|cannot|can.t|doesn.t|no)\b[^.!?]{0,45}\bheal',text,re.I):return None
    cards=[]
    for item in envelope.get('evidence',[]):
        if item.get('printing'): cards.append(item.get('value',{}))
        if item.get('id')=='active-deck':cards.extend(r.get('card',{}) for r in item.get('value',{}).get('printed_cards',[]))
    named=[c for c in cards if c.get('name') and re.search(r'(?<!\w)'+re.escape(c['name'])+r'(?!\w)',text,re.I)]
    if named and all(not re.search(r'\bheal(?:s|ing)?\b|remove[^.!?]*(?:damage|counters)',
        json.dumps({k:c.get(k) for k in ('effect','attacks','abilities','rules')},ensure_ascii=False),re.I) for c in named):
        return 'unsupported_healing_withheld'
    return None
