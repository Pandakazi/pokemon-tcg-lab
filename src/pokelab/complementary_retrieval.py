"""Opt-in source-anchored relationship retrieval, never an engine/rules proof.

No provider, workspace, ownership, ranking or construction dependency. Queries
are explicit typed requirements, suitable for a later caller's expansion step.
"""
from collections import defaultdict, deque
from contextlib import closing
from dataclasses import asdict, dataclass
from copy import deepcopy
import json
from pathlib import Path
import re
import sqlite3

from .functional_index import require_current
from .mechanics_discovery import components, represent, normalize, digest, load_taxonomy

VERSION = 'complementary-retrieval-v1'


@dataclass(frozen=True)
class RelationshipQuery:
    relation: str  # produces, consumes, transfers, action, requirement
    resource: str | None = None
    types: tuple[str, ...] = ()
    source_zone: str | None = None
    destination_zone: str | None = None
    owner: str | None = None
    action: str | None = None
    target_owner: str | None = None
    target_zone: str | None = None
    selector: str | None = None
    maximum_per_window: int | None = None
    window: str | None = None
    requirement_kind: str | None = None
    minimum_quantity: int | None = None
    # Explicit source phrases can discover unsupported mechanics without making
    # them typed facts. All terms must occur in a single source component.
    evidence_terms: tuple[str, ...] = ()
    origin_effect_id: str | None = None
    resource_restrictions: tuple[str, ...] = ()
    target_types: tuple[str, ...] = ()
    target_entity: str | None = None

    def __post_init__(self):
        if self.relation not in {'produces','consumes','transfers','action','requirement'}:
            raise ValueError('Unknown relationship')
        if self.relation in {'produces','consumes','transfers'} and not self.resource:
            raise ValueError('Flow queries require a resource')
        if self.relation == 'action' and not self.action:
            raise ValueError('Action queries require an action')
        if self.relation == 'requirement' and not self.requirement_kind:
            raise ValueError('Requirement queries require a kind')
        if self.relation == 'produces' and self.source_zone or self.relation == 'consumes' and self.destination_zone:
            raise ValueError('Use transfers to constrain both zones')
        if self.relation == 'action' and any((self.resource,self.types,self.source_zone,self.destination_zone,self.owner,self.minimum_quantity,self.resource_restrictions)):
            raise ValueError('Use a flow query to constrain resources')
        if self.relation != 'requirement' and self.requirement_kind:
            raise ValueError('Requirement kind is only valid for requirement lookup')
        if self.relation == 'requirement' and any((self.resource,self.types,self.source_zone,self.destination_zone,self.owner,self.minimum_quantity,self.resource_restrictions,self.action,self.target_owner,self.target_zone,self.target_types,self.target_entity,self.selector,self.window)):
            raise ValueError('Requirement lookup only accepts a requirement kind; inspect its source evidence')
        if self.minimum_quantity is not None and (type(self.minimum_quantity) is not int or self.minimum_quantity < 1):
            raise ValueError('Minimum quantity must be positive')
        if self.maximum_per_window is not None and (type(self.maximum_per_window) is not int or self.maximum_per_window < 1 or not self.window):
            raise ValueError('A positive usage limit requires a window')
        if sum(len(t) for t in self.evidence_terms) > 1000 or any(not t.strip() for t in self.evidence_terms):
            raise ValueError('Evidence phrases must be nonempty and bounded')

    @classmethod
    def for_dependency(cls, interpretation, operation_index, dependency_index=0):
        """One explicit expansion request. No automatic recursive discovery."""
        dep = interpretation.operations[operation_index].dependencies[dependency_index]
        if dep.kind == 'potential_reattachment':
            return cls('transfers', dep.resource, dep.types or (), dep.source_zone,
                       dep.destination_zone, owner='controller', origin_effect_id=interpretation.effect_id)
        if dep.kind == 'requires_available_energy_cards':
            return cls('produces', dep.resource, dep.types or (), destination_zone=dep.source_zone,
                       owner='controller', origin_effect_id=interpretation.effect_id)
        raise ValueError('Dependency requires an explicit caller-supplied query')


def _compare(actual, wanted, reasons, label):
    if wanted is None:return True
    if actual in (None, 'unknown', 'unresolved_reference'):
        reasons.append(label + '_unresolved');return True
    return actual == wanted


def _flow(flow, q, zone, reasons):
    if flow.resource != q.resource:return False
    if not _compare(flow.zone, zone, reasons, 'zone'):return False
    if not _compare(flow.owner, q.owner, reasons, 'owner'):return False
    if q.types:
        if not flow.types or any(t.startswith('unknown:') for t in flow.types):reasons.append('resource_type_unresolved')
        elif not set(q.types) <= set(flow.types):return False
    if q.minimum_quantity is not None:
        if flow.quantity.mode != 'exact' or flow.quantity_scope != 'total':reasons.append('quantity_capacity_unresolved')
        elif flow.quantity.value < q.minimum_quantity:return False
    # Basic-only, named-card and other restrictions are not automatically
    # satisfied by a shared resource type. Preserve them and request review.
    if not set(q.resource_restrictions) <= set(flow.restrictions):return False
    if set(flow.restrictions) - set(q.resource_restrictions):reasons.append('resource_restrictions_require_review')
    return True


def _operation_match(op, interpretation, q):
    reasons=[]
    if q.action and op.action != q.action:return None
    if q.relation == 'action':pass
    elif q.relation == 'requirement':
        requirements=[r for r in op.requirements if r.kind == q.requirement_kind]
        if not requirements:return None
        if any(r.status != 'supported' for r in requirements):reasons.append('requirement_unresolved')
    else:
        pairs = ([(None,f) for f in op.produced] if q.relation == 'produces' else
                 [(f,None) for f in op.consumed] if q.relation == 'consumes' else
                 [(a,b) for a in op.consumed for b in op.produced])
        choices=[]
        for before,after in pairs:
            pending=[]
            if before and not _flow(before,q,q.source_zone,pending):continue
            if after and not _flow(after,q,q.destination_zone,pending):continue
            choices.append(pending)
        if not choices:return None
        reasons.extend(min(choices,key=len))
    if q.target_types or any(v is not None for v in (q.target_owner,q.target_zone,q.selector,q.target_entity)):
        choices=[]
        for t in op.targets:
            pending=[]
            if all((_compare(t.entity,q.target_entity,pending,'target_entity'),
                    _compare(t.owner,q.target_owner,pending,'target_owner'),
                    _compare(t.zone,q.target_zone,pending,'target_zone'),
                    _compare(t.selector,q.selector,pending,'selector'))):
                if q.target_types:
                    if not t.types:pending.append('target_types_unresolved')
                    elif not set(q.target_types)<=set(t.types):continue
                choices.append(pending)
        if not choices:return None
        reasons.extend(min(choices,key=len))
    if q.window:
        limits=[u for u in interpretation.usage_limits if u.window == q.window]
        if not limits:reasons.append('usage_window_unresolved')
        elif q.maximum_per_window is not None and not any(u.maximum == q.maximum_per_window for u in limits):return None
    if op.status != 'supported' or op.uncertainties:reasons.append('operation_partial')
    if interpretation.source_verification != 'card_hash_and_component':reasons.append('source_not_verified')
    return tuple(sorted(set(reasons)))


# Only seeds for source review; these patterns never certify a match. Resource
# and verb must coexist; clauses, negation and target binding remain unresolved.
RESOURCE_TEXT={'energy_card':r'\benergy\b','energy_unit':r'\benergy\b',
    'damage_counter':r'damage counters?','damage':r'\bdamage\b',
    'pokemon_card':r'pok[eé]mon','card':r'\bcards?\b'}
ACTION_TEXT={'attach_energy':r'attach','search_and_attach_energy':r'attach',
    'return_energy_to_hand':r'(?:put|return).*(?:hand)',
    'recover_cards':r'(?:put|shuffle|return).*(?:discard pile)',
    'move_damage_counters':r'\bmove\b.*damage counters?',
    'place_damage_counters':r'\b(?:put|place)\b.*damage counters?',
    'heal_damage':r'\bheal\b','evolve':r'\bevolv', 'discard':r'\bdiscard\b',
    'draw':r'\bdraw\b','mill':r'discard.*top','provide_energy':r'provides?'}
ZONE_TEXT={'hand':r'\bhand\b','discard_pile':r'discard pile','deck':r'\bdeck\b',
    'attached_pokemon':r'attach','attached_to_this_pokemon':r'attached to this pok[eé]mon',
    'bench':r'bench','active':r'active','deck_top':r'top.*deck'}


def _text_lead(interp,q):
    return any(_text_span(span.text,q) for span in interp.unresolved_spans)


def _text_span(raw,q):
    text=normalize(raw)
    if not text:return False
    if q.evidence_terms:return all(normalize(t) in text for t in q.evidence_terms)
    if q.relation == 'requirement':return False
    actions=([q.action] if q.action else {
        'energy_card':['attach_energy','return_energy_to_hand','recover_cards','discard'],
        'energy_unit':['provide_energy'],
        'damage_counter':['move_damage_counters'] + ([] if q.relation=='consumes' else ['place_damage_counters']),
        'damage':['heal_damage'],
        'pokemon_card':['recover_cards','discard'],
        'card':['draw','recover_cards','mill','discard'],
    }.get(q.resource,[]))
    patterns=[ACTION_TEXT.get(a,'(?!)') for a in actions]
    if not patterns or not any(re.search(p,text) for p in patterns):return False
    if q.resource and not re.search(RESOURCE_TEXT.get(q.resource,'(?!)'),text):return False
    for z in (q.source_zone,q.destination_zone):
        if z in ZONE_TEXT and not re.search(ZONE_TEXT[z],text):return False
    # Missing types can be generic Energy, but an explicit incompatible printed
    # symbol must not become a plausible typed resource relationship.
    from .mechanical_interpretation import energy_types
    types=energy_types(text)
    if q.types and types and not set(q.types) <= set(types):return False
    return True


class ComplementaryIndex:
    """Immutable source snapshot; caller explicitly chooses query and result cap.

    A verified_match means the requested represented fields match. It is never
    proof guards, setup costs, legality in a board state, or a full engine work.
    """
    def __init__(self, records):
        self.entries=[];self.by_action=defaultdict(set);self.by_resource=defaultdict(set)
        self.card_sources={};metadata_only=[]
        taxonomy=load_taxonomy()
        seen=set()
        for record in records:
            card=deepcopy(record['card']);printing=card['id']
            if printing in seen:raise ValueError('Duplicate exact printing')
            seen.add(printing)
            if not record.get('functional_identity'):raise ValueError('Existing functional identity required')
            self.card_sources[printing]=dict(functional_identity=record['functional_identity'],source_card_hash=digest(card))
            before=len(self.entries)
            for kind,index,data in components(card):
                effect=represent(card,kind,index,data,record.get('checked_at',''),taxonomy=taxonomy)
                interp=effect.interpret(source_card=card)
                n=len(self.entries)
                self.entries.append((record['functional_identity'],record.get('standard'),card['name'],effect,interp))
                for op in interp.operations:
                    self.by_action[op.action].add(n)
                    for flow in (*op.consumed,*op.produced):self.by_resource[flow.resource].add(n)
            if len(self.entries)==before:metadata_only.append((record['functional_identity'],printing,'metadata-only',digest(card),record.get('standard')))
        self.snapshot_hash=digest(sorted([*((f,e.printing,e.id,e.source_card_hash,legal) for f,legal,_,e,_ in self.entries),*metadata_only]))

    @classmethod
    def from_database(cls,path):
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            require_current(db)
            rows=db.execute('''SELECT c.raw,c.checked_at,p.functional_id,p.standard
                FROM cards c JOIN gameplay_printings p ON p.printing_id=c.id
                WHERE c.game='tcg' ORDER BY c.id''').fetchall()
        return cls(dict(card=json.loads(r['raw']),checked_at=r['checked_at'],
                        functional_identity=r['functional_id'],standard=r['standard']) for r in rows)

    def search(self,query,*,limit=20,offset=0,include_research=True):
        if not isinstance(query,RelationshipQuery):raise TypeError('Explicit RelationshipQuery required')
        if type(limit) is not int or not 1 <= limit <= 100:raise ValueError('Limit must be 1–100')
        if type(offset) is not int or offset<0:raise ValueError('Offset must be a nonnegative integer')
        hits=[]
        candidates=(self.by_action.get(query.action,set()) if query.action else
                    self.by_resource.get(query.resource,set()) if query.resource else range(len(self.entries)))
        structured=set(candidates)
        # Partial effects remain eligible even when absent from every typed index.
        for i,(fid,legal,name,effect,interp) in enumerate(self.entries):
            if not include_research and legal != 1:continue
            if effect.id == query.origin_effect_id:continue
            matched=[]
            if query.relation == 'requirement':
                requirements=[r for r in interp.requirements if r.kind == query.requirement_kind]
                if requirements:
                    matched.append((-1,() if all(r.status == 'supported' for r in requirements) else ('requirement_unresolved',)))
            if i in structured:
                for j,op in enumerate(interp.operations):
                    reasons=_operation_match(op,interp,query)
                    if reasons is not None:matched.append((j,reasons))
            # Explicit incompatible structured operations cannot be rehabilitated
            # by their own source text. A different unresolved clause can be a lead.
            text_lead=not matched and _text_lead(interp,query)
            if not matched and not text_lead:continue
            verified=[j for j,r in matched if not r]
            status='verified_match' if verified else 'requires_interpretation'
            indices=verified or [j for j,_ in matched]
            approach=(interp.operations[indices[0]].action if indices and indices[0]>=0 else
                      'requirement' if indices else 'source_text')
            hits.append(dict(functional_identity=fid,printing=effect.printing,name=name,
                format='Standard',eligibility='playable' if legal == 1 else 'research_only' if legal == 0 else 'legality_unknown',
                status=status,path='structured' if verified else 'evidence_assisted',approach=approach,
                relationship_scope='represented_fields_only',conditions_satisfied='not_evaluated',
                operation_indices=indices,unresolved=sorted({r for _,rs in matched for r in rs}) or ([] if verified else ['source_text_requires_interpretation']),
                effect=asdict(effect),interpretation=asdict(interp)))
        # Round-robin distinct action approaches within confidence/eligibility
        # tiers. No popularity, evolution stage, or changed candidate scoring.
        buckets=defaultdict(list)
        for h in sorted(hits,key=lambda h:(h['functional_identity'],h['printing'],h['effect']['id'])):
            buckets[(h['status']!='verified_match',h['eligibility']!='playable')].append(h)
        ordered=[];seen={}
        for tier in sorted(buckets):
            groups=defaultdict(deque)
            for h in buckets[tier]:groups[h['approach']].append(h)
            while any(groups.values()):
                for action in sorted(groups):
                    if not groups[action]:continue
                    h=groups[action].popleft()
                    # Keep equivalent printings as evidence, without multiplying
                    # capped functional candidate slots.
                    key=h['functional_identity']
                    if key in seen:
                        seen[key]['additional_evidence'].append(h);continue
                    h['additional_evidence']=[]
                    seen[key]=h;ordered.append(h)
        return dict(version=VERSION,snapshot_hash=self.snapshot_hash,query=asdict(query),
                    total_candidates=len(ordered),offset=offset,truncated=len(ordered)>offset+limit,
                    results=ordered[offset:offset+limit],
                    limitations=['Mechanical relationship matches are not engine or board-state proofs.',
                                 'Only Standard eligibility is currently indexed; other formats are not inferred.'])


def evidence_packet(result,*,max_bytes=None,existing_input_bytes=0,workload="deep"):
    """Explicit opt-in export. Never truncate essential text to satisfy a budget.

    Production callers must still apply their combined-input budget. Nothing in
    the current Agent calls this interface or adds default prompt bytes.
    """
    from .agent_capacity import capacity
    profile=capacity(workload)
    if max_bytes is None:max_bytes=profile.context_bytes
    if type(max_bytes) is not int or not 1<=max_bytes<=profile.context_bytes:
        raise ValueError('Retrieval export cannot raise the selected context limit')
    if type(existing_input_bytes) is not int or existing_input_bytes<0:
        raise ValueError('Existing input size must be a nonnegative byte count')
    packet=json.dumps(result,ensure_ascii=False,separators=(',',':'))
    size=len(packet.encode('utf-8'))
    if size > max_bytes:raise ValueError(f'Essential retrieval evidence exceeds budget: {size} > {max_bytes} bytes')
    if size + existing_input_bytes > profile.input_bytes:
        raise ValueError(f'Combined retrieval input exceeds budget: {size + existing_input_bytes} > {profile.input_bytes} bytes')
    return packet
