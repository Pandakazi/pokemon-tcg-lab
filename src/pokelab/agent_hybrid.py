"""Small, optional action-intent bridge. Never infer actions from prose."""
import json
import re
from .agent_deck_proposals import Candidate, Proposal
from .agent_capacity import ACTION_BYTES

INSTRUCTIONS = '''
Respond in natural prose, not a JSON answer envelope. Zero artifacts is normal.
The type discriminator is mandatory in every new action block.
For a full deck, append exactly one structured block (never a prose deck list):
<POKELAB_ACTIONS>{"type":"generated_deck","name":"Deck concept","cards":[{"card_name":"Card name","quantity":1}]}</POKELAB_ACTIONS>
For changes to the active deck use:
<POKELAB_ACTIONS>{"type":"proposed_deck_changes","changes":[{"action":"add","card_name":"Card name","quantity":1}]}</POKELAB_ACTIONS>
These examples show shape, not a complete deck. FINALIZE requires exact cards totaling
60; no "or similar". A generated deck stays separate even when an active deck exists.
When candidate_sandbox is supplied, each generated_deck card must select its exact
candidate_id and quantity, for example {"candidate_id":"<exact supplied candidate_id>","quantity":3}.
card_name is optional but must agree with that candidate. Do not use a bare ambiguous name.
Printing is derived by PokéLab, not model authority. Select at most one ACE SPEC copy;
group ordinary copies by copy_limit_name (maximum 4); Basic Energy is exempt.
A draft may use role instead of card_name for an unresolved slot. Optional printing_id
must be an actual supplied printing, never invented. Positive integer quantities only.
Maximum 60 entries, 8192 bytes per block. Optional rationale is your tradeoff explanation;
optional fact_ids selects up to 12 exact evidence IDs for source display.
PokéLab owns quantities, subtotals, legality and validation; never claim a list passed.
When additions need space, propose balancing cuts in this same response. Preserve core
concept cards; prefer situational/redundant slots and explain the sacrifice. Never cut
an addition to cancel the user's requested increase. An explicit user cut owns the cut;
if impossible, explain it and discuss alternatives separately, not as accepted changes.
For 'those three', explicitly name the cards from recent structured artifacts/context.
If materially ambiguous, ask one concise question and emit no actions. No deck writes.
'''
INSTRUCTIONS=INSTRUCTIONS.replace('8192 bytes',f'{ACTION_BYTES} bytes')


def normalize_legacy_construction(text, sandbox):
    """Only called for an authorized fresh FINALIZE, never infer an operation.

    Accept the old all-add exact-candidate wire shape atomically. This changes
    serialization only; resolution, construction requirements and legality still
    run through the ordinary typed proposal workflow.
    """
    opening='<POKELAB_ACTIONS>';closing='</POKELAB_ACTIONS>'
    start=text.find(opening);end=text.find(closing,start+len(opening))
    if start<0 or end<0 or text.count('<POKELAB_ACTIONS')!=1 or text.count(closing)!=1:return text
    block=text[start+len(opening):end]
    if len(block.encode())>ACTION_BYTES:return text
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate field')
            result[key]=value
        return result
    try:
        data=json.loads(block,object_pairs_hook=unique)
        if not isinstance(data,dict) or 'type' in data or set(data)-{'name','changes','rationale','fact_ids'}:return text
        rows=data.get('changes')
        if not isinstance(rows,list) or not 1<=len(rows)<=60:return text
        known={c['candidate_id'] for c in sandbox['candidates']};seen=set()
        for row in rows:
            if not isinstance(row,dict) or set(row)-{'action','candidate_id','quantity','card_name','printing_id'}:return text
            key=row.get('candidate_id')
            if not isinstance(key,str) or key not in known or key in seen or row.get('action')!='add':return text
            seen.add(key)
        typed=dict(data,type='generated_deck',cards=[{k:v for k,v in row.items() if k!='action'} for row in rows])
        typed.pop('changes')
        encoded=json.dumps(typed,ensure_ascii=False,separators=(',',':'))
        normalized=text[:start]+opening+encoded+closing+text[end+len(closing):]
        _,proposal,issues=parse(normalized,False)
        if proposal is None or issues:return text
        return normalized
    except (ValueError,TypeError,KeyError):return text


def parse(text, active, metadata=None):
    """Salvage independent entries; ambiguous/multiple blocks are never merged."""
    start=text.find('<POKELAB_ACTIONS')
    prose=text if start<0 else text[:start]
    proposal=None;issues=[]
    if start<0:return prose.strip(),None,[]
    opening='<POKELAB_ACTIONS>';closing='</POKELAB_ACTIONS>'
    end=text.find(closing,start+len(opening))
    if not text.startswith(opening,start) or end<0 or text.count('<POKELAB_ACTIONS')!=1:
        return prose.strip(),None,['action_summary_malformed']
    # Delimiter scanning is linear even for an unterminated, whitespace-heavy
    # block at the expanded answer ceiling. Never repair a missing closing tag.
    block=text[start+len(opening):end].strip()
    try:
        if len(block.encode())>ACTION_BYTES:return prose.strip(),None,['action_summary_overflow']
        data=json.loads(block)
        if not isinstance(data,dict):raise ValueError()
        kind=data.get('type')
        # Read the established untyped changes wire format only for an existing
        # deck. Never infer a new deck from an untyped cards/changes object.
        if kind is None and ('cards' in data or not active):
            return prose.strip(),None,['action_discriminator_missing']
        if kind is not None and kind not in ('generated_deck','proposed_deck_changes'):
            return prose.strip(),None,['action_discriminator_invalid']
        if kind=='generated_deck':
            active=False
            if not isinstance(data.get('cards'),list):raise ValueError()
            data['changes']=[dict(item,action='add') if isinstance(item,dict) else item for item in data['cards']]
        if kind=='proposed_deck_changes' and not active:raise ValueError()
        if not isinstance(data.get('changes'),list):raise ValueError()
    except (ValueError,TypeError):return prose.strip(),None,['action_summary_malformed']
    if metadata is not None:
        refs=data.get('fact_ids',[])
        metadata['fact_ids']=[ref for ref in refs[:12] if isinstance(ref,str) and len(ref)<=160] if isinstance(refs,list) else []
    adds=[];removes=[]
    if len(data['changes'])>60:issues.append('action_summary_overflow')
    for index,item in enumerate(data['changes'][:60]):
        try:
            if not isinstance(item,dict) or item.get('action') not in ('add','remove'):raise ValueError()
            if not active and item['action']=='remove':raise ValueError()
            candidate=Candidate(name=item.get('card_name',item.get('name','')),candidate_id=item.get('candidate_id'),printing_id=item.get('printing_id'),role=item.get('role',''),quantity=item.get('quantity'))
            if not candidate.name.strip() and not candidate.role.strip() and not candidate.candidate_id:raise ValueError()
            (adds if item['action']=='add' else removes).append(candidate)
        except (ValueError,TypeError):
            issues.append(f'action_{index+1}_unresolved')
            if not isinstance(item,dict) or item.get('action') not in ('add','remove'):
                issues.append('action_structure_invalid')
            if isinstance(item,dict) and (type(item.get('quantity')) is not int or not 1<=item['quantity']<=999):
                issues.append('action_quantity_invalid')
    rationale=data.get('rationale','')
    if not isinstance(rationale,str):rationale=''
    if adds or removes:
        name=data.get('name','Experimental concept')
        if not isinstance(name,str) or len(name)>100:
            issues.append('artifact_name_invalid');name='Experimental concept'
        proposal=Proposal(kind='diff' if active else 'list',name=name,adds=tuple(adds) if active else (),
            removes=tuple(removes),cards=tuple(adds) if not active else (),rationale=rationale[:1000])
    else:issues.append('no_resolved_action_intent')
    return prose.strip(),proposal,issues


def explicit_cut(question):
    """Only a direct user cut command, never model prose or a hypothetical."""
    match=re.match(r"^\s*(?:please\s+)?(?:cut|remove)\s+(?:(\d+)\s+)?(.+?)(?=\s+and\s+|[.!?]|$)",question,re.I)
    if not match:return None
    try:return Candidate(name=match[2].strip(),quantity=int(match[1] or 1))
    except ValueError:return None
