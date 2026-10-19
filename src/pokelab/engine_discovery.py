"""Bounded, opt-in dependency exploration over M2 semantics and M3 retrieval.

This is a hypothesis generator and a narrow symbolic resource-flow checker,
not a TCG rules executor, strategy evaluator, deck builder or provider pathway.
Source guards, target bindings and setup are never silently declared satisfied.
"""
from collections import deque
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import json
import time
from .complementary_retrieval import RelationshipQuery as Query, _operation_match
from .mechanical_interpretation import Flow, Quantity
from .mechanics_discovery import digest

from .agent_capacity import DEEP, capacity

VERSION='engine-discovery-v1'
SEARCH_APPROACHES=('legacy_breadth','depth_first','paged_breadth','closure_breadth')
DEFAULT_APPROACH='closure_breadth'


@dataclass(frozen=True)
class Limits:
    cards: int = 4
    hypotheses: int = 8
    retrieval_calls: int = 16
    branching: int = 4
    expansions: int = 64
    actions: int = 16
    seconds: float = 10
    evidence_bytes: int = DEEP.context_bytes
    retrieval_bytes: int = 2000000
    pages: int = 3

    def __post_init__(self):
        for field,maximum in [('cards',4),('hypotheses',32),('retrieval_calls',64),
                ('branching',20),('expansions',256),('actions',64),('evidence_bytes',DEEP.context_bytes),('retrieval_bytes',8000000),('pages',8)]:
            value=getattr(self,field)
            if type(value) is not int or not 1<=value<=maximum:raise ValueError('Invalid discovery bound: '+field)
        if self.cards<2 or type(self.seconds) not in (float,int) or not 0<self.seconds<=60:
            raise ValueError('Discovery requires 2–4 cards and a finite 0–60 second budget')


@dataclass(frozen=True)
class Request:
    seed_printing: str | None = None
    seed_effect_id: str | None = None
    objective: Query | None = None
    available: tuple[Flow,...] = ()
    quantity: int = 1
    include_research: bool = False
    strategic_intent: dict | None = None
    bind_seed_from_intent: bool = True

    def __post_init__(self):
        if type(self.bind_seed_from_intent) is not bool or not self.bind_seed_from_intent and self.objective is None:
            raise ValueError('Explicit objective required for dependency expansion without an implicit seed')
        if self.strategic_intent is not None:
            if not isinstance(self.strategic_intent,dict):raise TypeError('Strategic intent must be a captured intent object')
            object.__setattr__(self,'strategic_intent',deepcopy(self.strategic_intent))
            requested=self.strategic_intent.get('requested_cards',[])
            if not isinstance(requested,list) or any(not isinstance(c,dict) or not c.get('printing_id') for c in requested):
                raise ValueError('Strategic intent requires exact printing identities')
            if len(requested)>4:raise ValueError('Mandatory cores exceed discovery card bound')
            if self.seed_printing and requested and self.seed_printing not in {c['printing_id'] for c in requested}:
                raise ValueError('Seed conflicts with captured mandatory card identity')
            if self.bind_seed_from_intent and not self.seed_printing and not self.seed_effect_id and len(requested)==1:
                object.__setattr__(self,'seed_printing',requested[0]['printing_id'])
            if self.strategic_intent.get('format','standard').lower()!='standard':
                raise ValueError('Only existing Standard eligibility is supported')
        if not any((self.seed_printing,self.seed_effect_id,self.objective)):
            raise ValueError('A card, effect, or explicit mechanical objective is required')
        if type(self.quantity) is not int or not 1<=self.quantity<=1000:
            raise ValueError('Objective quantity must be 1–1000')
        if self.objective is not None and not isinstance(self.objective,Query):raise TypeError('Explicit mechanical query required')
        if len(self.available)>64:raise ValueError('Starting resources must be bounded')
        for f in self.available:
            if not isinstance(f,Flow) or f.quantity.mode!='exact' or type(f.quantity.value) is not int or not 0<=f.quantity.value<=1000:
                raise ValueError('Starting resources require exact bounded quantities')


def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'))
def byte_size(value):return len(encoded(value).encode('utf-8'))


def resource(resource,zone,amount=1,types=(),owner='controller',restrictions=()):
    """Explicit test/caller starting assumption, never catalog-inferred stock."""
    return Flow(resource,Quantity('exact',amount),tuple(types) or None,zone,owner,tuple(restrictions))


def _compatible(have,need):
    return (have.resource==need.resource and have.zone==need.zone and have.owner==need.owner
        and have.owner not in ('unknown','current_player')
        and have.zone not in ('unknown','unresolved_reference')
        and (not need.types or bool(have.types) and set(need.types)<=set(have.types))
        and set(need.restrictions)<=set(have.restrictions))


def _exact(flow):
    return (flow.quantity.mode=='exact' and type(flow.quantity.value) is int and flow.quantity.value>=0
            and flow.quantity_scope=='total' and flow.owner not in ('unknown','current_player')
            and flow.zone not in ('unknown','unresolved_reference')
            and not any(t.startswith('unknown:') for t in flow.types or ()))


def _pay(stock,need):
    left=need.quantity.value;taken=[]
    for i,(have,count) in enumerate(stock):
        if not _compatible(have,need):continue
        amount=min(count,left)
        if amount:taken.append((have,amount));stock[i]=(have,count-amount);left-=amount
        if not left:break
    return left,taken


def _run_component(entry,stock):
    """Atomic component; no interleaving an unresolved multi-part effect."""
    _,_,_,effect,interp=entry;trial=list(stock);missing=[];problems=[]
    if not interp.operations:return None,[],['effect_has_no_supported_operations'],False
    for op in interp.operations:
        if op.action=='shuffle_deck' and any(f.zone=='deck_top' and n for f,n in trial):
            return None,[],['shuffle_invalidates_known_top_deck_order'],False
        flows=(*op.consumed,*op.produced)
        if any(not _exact(f) for f in flows):
            return None,[],['variable_quantity_zone_owner_or_scope_requires_interpretation'],False
        paid=[]
        for f in op.consumed:
            left,taken=_pay(trial,f);paid.extend(taken)
            if left:missing.append(replace(f,quantity=Quantity('exact',left)))
        if missing:return None,missing,[],False
        # Transfers preserve known card class/type instead of losing Basic or
        # Special identity when the printed return clause simply says Energy.
        conserving=op.action in {'attach_energy','return_energy_to_hand','recover_cards','move_cards','discard','mill','move_damage_counters','search_and_attach_energy'}
        for f in op.produced:
            same=[(p,n) for p,n in paid if p.resource==f.resource]
            if conserving and len(op.produced)==1 and sum(n for _,n in same)==f.quantity.value:
                for previous,n in same:
                    trial.append((replace(f,types=f.types or previous.types,
                        restrictions=tuple(sorted(set(f.restrictions)|set(previous.restrictions)))),n))
            else:trial.append((f,f.quantity.value))
    return trial,[],problems,any(o.action=='end_turn' for o in interp.operations)


def _signature(stock):
    grouped={}
    for f,n in stock:
        if not n:continue
        key=encoded(dict(resource=f.resource,types=f.types,zone=f.zone,owner=f.owner,restrictions=sorted(f.restrictions)))
        grouped[key]=grouped.get(key,0)+n
    return sorted(grouped.items())


def _resources(simulation):
    return tuple(Flow(r['flow']['resource'],Quantity('exact',r['quantity']),
        tuple(r['flow']['types']) if r['flow']['types'] else None,r['flow']['zone'],r['flow']['owner'],
        tuple(r['flow']['restrictions']),r['flow']['quantity_scope']) for r in simulation['resulting_resources'])


def _goal_amount(entry,query):
    """Only count the chosen root's represented requested output/action."""
    interp=entry[4]
    if query.relation=='requirement':return 0
    amount=0
    for op in interp.operations:
        reasons=_operation_match(op,interp,query)
        if reasons is None or any(reason.endswith('_unresolved') or reason=='source_not_verified' for reason in reasons):continue
        if query.action and op.action!=query.action:continue
        if query.relation=='action':return 1
        flows=op.consumed if query.relation=='consumes' else op.produced
        for f in flows:
            zone=query.source_zone if query.relation=='consumes' else query.destination_zone
            if f.resource!=query.resource or zone and zone!=f.zone:continue
            if query.owner and query.owner!=f.owner:continue
            if query.types and (not f.types or not set(query.types)<=set(f.types)):continue
            if _exact(f):amount+=f.quantity.value
    return amount


def _simulate(nodes,stock,root,query,quantity,action_limit):
    stock=[(f,f.quantity.value) for f in stock];before=_signature(stock)
    counts={};sequence=[];missing=[];blockers=[];turn_ended=False
    for _ in range(action_limit):
        progress=False;missing=[];blockers=[]
        for entry in reversed(nodes):
            eid=entry[3].id;interp=entry[4];count=counts.get(eid,0)
            repeatable=any(u.scope=='repeatable_explicit' for u in interp.usage_limits)
            if count and not repeatable:continue
            caps=[u.maximum for u in interp.usage_limits if u.maximum is not None]
            if caps and count>=min(caps):continue
            shared_exhausted=False
            for usage in interp.usage_limits:
                if usage.maximum is None or not (usage.scope.startswith('shared_name:') or usage.scope=='named_effect'):continue
                used=sum(counts.get(other[3].id,0) for other in nodes if any(u.scope==usage.scope and u.window==usage.window
                    and (usage.scope!='named_effect' or other[3].component_name==entry[3].component_name) for u in other[4].usage_limits))
                if used>=usage.maximum:shared_exhausted=True
            if shared_exhausted:continue
            trial,deficits,problems,end=_run_component(entry,stock)
            if trial is None:missing.extend(deficits);blockers.extend(problems);continue
            if len(sequence)>=action_limit:blockers.append('action_budget');break
            stock=trial;counts[eid]=count+1;progress=True
            sequence.append(dict(effect_id=eid,printing=entry[3].printing,activation=count+1,
                operations=list(range(len(interp.operations)))))
            if end:turn_ended=True;blockers.append('turn_ended_before_other_effects');break
        if turn_ended:break
        if counts.get(root[3].id,0)*_goal_amount(root,query)>=quantity and all(counts.get(e[3].id,0) for e in nodes):break
        if not progress:break
    complete=counts.get(root[3].id,0)*_goal_amount(root,query)>=quantity and all(counts.get(e[3].id,0) for e in nodes)
    if complete and query.relation in ('produces','transfers'):
        complete=sum(n for f,n in stock if f.resource==query.resource
            and (not query.destination_zone or f.zone==query.destination_zone)
            and (not query.owner or f.owner==query.owner)
            and (not query.types or f.types and set(query.types)<=set(f.types))
            and set(query.resource_restrictions)<=set(f.restrictions))>=quantity
    # Returning to identical resource state is not automatically a useful loop.
    # Printed damage or board changes are retained as a possible objective.
    useful=any(e[4].printed_damage.state=='value' and isinstance(e[4].printed_damage.value,int) and e[4].printed_damage.value>0
               or any(o.board_changes for o in e[4].operations) for e in nodes)
    if complete and _signature(stock)==before and not useful:
        complete=False;blockers.append('cycle_without_observed_resource_or_board_change')
    if not complete and not missing and not blockers:blockers.append('goal_quantity_or_prerequisite_not_met')
    return dict(complete=complete,sequence=sequence,missing=missing,blockers=sorted(set(blockers)),
                resulting_resources=[dict(flow=asdict(f),quantity=n) for f,n in stock if n],actions=len(sequence))


class EngineDiscovery:
    def __init__(self,index):
        self.index=index
        self.entries={e[3].id:e for e in index.entries}
        self.card_rules={}
        for entry in index.entries:
            if json.loads(entry[3].structured_json).get('field')=='rules':
                self.card_rules.setdefault(entry[3].printing,[]).append(entry[4])

    def discover(self,request,limits=Limits(),*,approach=DEFAULT_APPROACH):
        if not isinstance(request,Request):raise TypeError('Discovery Request required')
        if approach not in SEARCH_APPROACHES:raise ValueError('Unknown discovery approach')
        start=time.perf_counter();cache={};queue=deque();seen=set();hypotheses=[];evidence={};stops=set();rejected=set()
        deferred=[];deferred_bytes=0
        stats=dict(retrieval_calls=0,repeated_searches_avoided=0,expansions=0,duplicate_states=0,
            evidence_refusals=0,single_card_solutions=0,model_calls=0,retrieval_payload_bytes=0,
            unresolved_single_effects=[],unresolved_resource_frontier=[],retrieval_pages=0,deferred_incomplete=0,deferred_budget_refusals=0)
        result=dict(version=VERSION,search_approach=approach,snapshot_hash=self.index.snapshot_hash,request=asdict(request),limits=asdict(limits),
            hypotheses=hypotheses,evidence=evidence,diagnostics=stats,stops=[],
            verification='No hypothesis is a verified working TCG engine. Flow checks are conditional on stated setup, target bindings and guards.')

        def expired():
            if time.perf_counter()-start>=limits.seconds:stops.add('time_budget');return True
            return False

        def retrieve(query):
            key=encoded(asdict(query))
            if key in cache:stats['repeated_searches_avoided']+=1;return cache[key]
            if expired():return []
            candidates=[]
            for page in range(limits.pages if approach in ('paged_breadth','closure_breadth') else 1):
                if expired():break
                if stats['retrieval_calls']>=limits.retrieval_calls:stops.add('retrieval_call_budget');break
                stats['retrieval_calls']+=1;stats['retrieval_pages']+=1
                found=self.index.search(query,limit=limits.branching,offset=page*limits.branching,include_research=request.include_research)
                size=byte_size(found);stats['retrieval_payload_bytes']+=size
                if size>limits.retrieval_bytes:
                    stops.add('retrieval_evidence_budget');break
                candidates.extend(self.entries[h['effect']['id']] for h in found['results'])
                if not found['truncated']:break
                stops.add('candidate_branch_budget')
            cache[key]=candidates
            return cache[key]

        def accept(h,source):
            fresh={eid:value for eid,value in source.items() if eid not in evidence}
            evidence.update(fresh);hypotheses.append(h)
            if byte_size(result)+2048>limits.evidence_bytes:
                hypotheses.pop()
                for eid in fresh:evidence.pop(eid)
                stats['evidence_refusals']+=1;stops.add('essential_evidence_budget')

        def push(nodes,root,query,stock,quantity,assumptions,prefix=(),support_edges=()):
            key=(tuple(sorted((e[0],e[3].component,e[3].component_index) for e in nodes)),encoded(asdict(query)),encoded([asdict(f) for f in stock]))
            if key in seen:stats['duplicate_states']+=1;return
            seen.add(key);queue.append((nodes,root,query,stock,quantity,assumptions,prefix,support_edges))

        seeds=[e for e in self.index.entries if (not request.seed_printing or e[3].printing==request.seed_printing)
            and (not request.seed_effect_id or e[3].id==request.seed_effect_id)] if request.seed_printing or request.seed_effect_id else []
        if (request.seed_printing or request.seed_effect_id) and not seeds:raise ValueError('Unknown exact seed card/effect')
        strategic=request.strategic_intent or {}
        cores={c['printing_id'] for c in strategic.get('requested_cards',[])}
        mechanics={c.get('name') for c in strategic.get('requested_mechanics',[]) if isinstance(c,dict) and c.get('name')}
        if mechanics and seeds:
            seeds=[e for e in seeds if e[3].component_name in mechanics]
            if not seeds:raise ValueError('Captured printed mechanic is unavailable on the exact seed')
        for c in strategic.get('requested_cards',[]):
            known={e[0] for e in self.index.entries if e[3].printing==c['printing_id']}
            if not known or c.get('candidate_id') not in (None,'unresolved',*known):
                raise ValueError('Captured mandatory functional identity is unavailable')
        if len(seeds)>limits.branching:stops.add('seed_effect_branch_budget')
        for seed in seeds[:limits.branching]:
            if expired():break
            if not request.include_research and seed[1]!=1:
                stops.add('seed_not_standard_playable');continue
            dependencies=[(i,j,d) for i,o in enumerate(seed[4].operations) for j,d in enumerate(o.dependencies) if d.kind=='potential_reattachment']
            if dependencies and request.objective is None:
                for i,j,dep in dependencies:
                    q=Query.for_dependency(seed[4],i,j);stock=tuple(request.available);assumptions=[]
                    if not stock:
                        stock=tuple(f for o in seed[4].operations for f in o.consumed if _exact(f))
                        assumptions.append(dict(kind='assumed_seed_setup',verified=False,resources=[asdict(f) for f in stock]))
                    simulation=_simulate([seed],stock,seed,Query('produces',dep.resource,dep.types or (),destination_zone=dep.source_zone,owner='controller'),
                        dep.quantity.value if dep.quantity.mode=='exact' else 1,limits.actions)
                    if not simulation['complete']:
                        stops.add('seed_setup_not_executable');continue
                    after=_resources(simulation)
                    eligible=[f for f in after if f.resource==q.resource and f.zone==q.source_zone
                        and (not q.types or f.types and set(q.types)<=set(f.types))]
                    if eligible:
                        shared=set(eligible[0].restrictions)
                        for f in eligible[1:]:shared.intersection_update(f.restrictions)
                        if shared:q=replace(q,resource_restrictions=tuple(sorted(shared)))
                    for candidate in retrieve(q):
                        if candidate[0]==seed[0]:continue
                        push((seed,candidate),candidate,q,after,dep.quantity.value if dep.quantity.mode=='exact' else 1,
                            assumptions,tuple(simulation['sequence']))
            elif request.objective:
                for candidate in retrieve(request.objective):
                    if candidate[3].id!=seed[3].id:
                        related=any(_compatible(produced,consumed) for producer,consumer in ((seed,candidate),(candidate,seed))
                            for op in producer[4].operations for produced in op.produced
                            for other in consumer[4].operations for consumed in other.consumed)
                        if not related:
                            stops.add('seed_objective_relationship_unresolved');continue
                    # A supplying seed acts before the objective effect where
                    # possible; two independently executable cards alone are
                    # not enough evidence of a complementary relationship.
                    nodes=(seed,) if candidate[3].id==seed[3].id else (candidate,seed)
                    if len({e[0] for e in nodes})!=len(nodes):continue
                    push(nodes,candidate,request.objective,request.available,request.quantity,[])
            else:
                expanded_seed=False
                for op in seed[4].operations:
                    for f in op.produced:
                        expanded_seed=True
                        q=Query('produces',f.resource,f.types or (),destination_zone=f.zone,owner=f.owner)
                        push((seed,),seed,q,request.available,request.quantity,[])
                        # Investigate consumers of outputs as well as suppliers
                        # of missing inputs. Both directions use the same M3
                        # interface, without a card-specific engine template.
                        stock=tuple(request.available);assumptions=[]
                        if not stock:
                            stock=tuple(before for operation in seed[4].operations for before in operation.consumed if _exact(before))
                            if stock:assumptions=[dict(kind='assumed_seed_setup',verified=False,resources=[asdict(before) for before in stock])]
                        simulation=_simulate([seed],stock,seed,q,f.quantity.value if _exact(f) else request.quantity,limits.actions)
                        if simulation['complete'] and _exact(f):
                            consumer_query=Query('consumes',f.resource,f.types or (),source_zone=f.zone,owner=f.owner)
                            for candidate in retrieve(consumer_query):
                                if candidate[0]==seed[0]:continue
                                push((seed,candidate),candidate,consumer_query,_resources(simulation),1,assumptions,tuple(simulation['sequence']))
                if not expanded_seed:stops.add('seed_has_no_expandable_supported_output')
        if not seeds and request.objective:
            for candidate in retrieve(request.objective):push((candidate,),candidate,request.objective,request.available,request.quantity,[])
            if not queue:stops.add('no_candidate_for_objective')

        while queue and len(hypotheses)<limits.hypotheses and not expired():
            if stats['expansions']>=limits.expansions:stops.add('expansion_budget');break
            nodes,root,query,stock,quantity,assumptions,prefix,support_edges=(queue.pop() if approach=='depth_first' else queue.popleft());stats['expansions']+=1
            # Auto seed prefixes have already executed; do not pay them twice.
            active=[e for e in nodes if not any(s['effect_id']==e[3].id for s in prefix)]
            simulation=_simulate(active,stock,root,query,quantity,limits.actions-len(prefix))
            if prefix and simulation['complete']:
                initial=tuple(request.available) or tuple(Flow(**{**f,'quantity':Quantity(**f['quantity'])})
                    for assumption in assumptions for f in assumption.get('resources',[]))
                initial_signature=_signature([(f,f.quantity.value) for f in initial])
                final_signature=_signature([(f,f.quantity.value) for f in _resources(simulation)])
                useful=any(isinstance(e[4].printed_damage.value,int) and e[4].printed_damage.value>0
                    or any(o.board_changes for o in e[4].operations) for e in nodes)
                if initial_signature==final_signature and not useful:
                    simulation['complete']=False;simulation['blockers'].append('cycle_without_observed_resource_or_board_change')
            if simulation['complete'] and len(nodes)==1:
                stats['single_card_solutions']+=1;continue
            expanded=False
            if not simulation['complete'] and len(nodes)<limits.cards:
                deficiencies={encoded(asdict(f)):f for f in simulation['missing']}
                # The simulator lists the deepest blocked component first.
                # Satisfy one necessary leaf at a time instead of branching on
                # downstream demands that selected producers already address.
                # Every input still has to pass the same full flow checker.
                frontier=list(deficiencies.values())
                if approach=='closure_breadth':frontier=frontier[:1]
                for missing in frontier:
                    q=Query('produces',missing.resource,missing.types or (),destination_zone=missing.zone,owner=missing.owner)
                    for candidate in retrieve(q):
                        if candidate[0] in {e[0] for e in nodes}:stats['duplicate_states']+=1;continue
                        push((*nodes,candidate),root,query,stock,quantity,assumptions,prefix,support_edges);expanded=True
            # Setup/trigger support is explored separately from resource-flow
            # completion. A matching helper never certifies a guard or target
            # binding, and the requirement stays explicitly unverified.
            if len(nodes)<limits.cards:
                addressed={(edge['effect_id'],edge['requirement_kind']) for edge in support_edges}
                for e in nodes:
                    for req in e[4].requirements:
                        if (e[3].id,req.kind) in addressed:continue
                        support=None
                        if req.kind in ('requires_attached_energy','attached_from_hand_trigger'):
                            support=Query('produces','energy_card',req.types or (),destination_zone='attached_pokemon',owner='controller')
                        elif req.kind=='evolution_predecessor':
                            support=Query('action',action='evolve',evidence_terms=('evolve',))
                        if support is None:continue
                        for candidate in retrieve(support):
                            if candidate[0] in {n[0] for n in nodes}:continue
                            edge=dict(effect_id=e[3].id,requirement_kind=req.kind,support_effect_id=candidate[3].id,
                                status='potential_support_requires_target_timing_and_setup_validation')
                            push((*nodes,candidate),root,query,stock,quantity,assumptions,prefix,(*support_edges,edge))
            terminal=simulation['complete'] or len(nodes)>=limits.cards or not expanded
            if terminal and not simulation['complete'] and simulation['missing']:stops.add('unresolved_resource_dependency')
            if terminal and len(nodes)==1:
                if len(stats['unresolved_single_effects'])<8:
                    stats['unresolved_single_effects'].append(root[3].id)
                stats['unresolved_resource_frontier']=[asdict(f) for f in simulation['missing'][:4]]
            if terminal and len(nodes)>=2:
                if not cores<={e[3].printing for e in nodes}:
                    stops.add('mandatory_core_not_in_hypothesis');continue
                key=tuple(sorted((e[0],e[3].component,e[3].component_index) for e in nodes))
                if key not in rejected:
                    uncertainties=[];requirements=[];costs=[]
                    for e in nodes:
                        interp=e[4]
                        uncertainties.extend(dict(effect_id=e[3].id,reason=r) for r in interp.uncertainties)
                        requirements.extend(dict(effect_id=e[3].id,requirement=asdict(r),satisfied='not_verified') for r in interp.requirements)
                        costs.extend(dict(effect_id=e[3].id,operation=j) for j,o in enumerate(interp.operations) if o.role=='activation_cost')
                        if interp.unresolved_spans:uncertainties.append(dict(effect_id=e[3].id,reason='unparsed_source_clauses'))
                        if interp.operations and any(o.targets for o in interp.operations):
                            uncertainties.append(dict(effect_id=e[3].id,reason='individual_target_binding_requires_validation'))
                    h=dict(id=digest(key),cards=[dict(printing=e[3].printing,functional_identity=e[0],name=e[2],
                        eligibility='playable' if e[1]==1 else 'research_only' if e[1]==0 else 'legality_unknown',effect_id=e[3].id) for e in nodes],
                        objective=asdict(query),quantity=quantity,
                        flow_status='complete_under_stated_conditions' if simulation['complete'] else 'incomplete',
                        verification='unverified',classification='speculative' if uncertainties or requirements or not simulation['complete'] else 'connected_resource_flow',
                        starting_resources=[asdict(f) for f in request.available],starting_assumptions=assumptions,
                        setup_conditions=['Constituent cards and eligible targets must be available in their printed play/attachment/evolution positions.'],
                        sequence=[*prefix,*simulation['sequence']],missing_resources=[asdict(f) for f in simulation['missing']],
                        unresolved_requirements=requirements,mechanical_uncertainties=uncertainties,
                        potential_requirement_support=list(support_edges),
                        activation_costs=costs,blockers=simulation['blockers'],resulting_resources=simulation['resulting_resources'],
                        evaluation_inputs=dict(distinct_cards=len(nodes),actions=len(prefix)+simulation['actions'],
                            effects=[e[3].id for e in nodes],strategic_score=None,consistency=None,opportunity_cost=None))
                    if request.strategic_intent:h['strategic_intent_status']='retained_without_reinterpretation; free-text constraints require subsequent validation'
                    additions={e[3].id:dict(printing=e[3].printing,functional_identity=e[0],name=e[2],
                        component=e[3].component,component_name=e[3].component_name,interpretation=asdict(e[4]),
                        card_rules=[asdict(rule) for rule in self.card_rules.get(e[3].printing,[])]) for e in nodes if e[3].id not in evidence}
                    if approach=='closure_breadth' and not simulation['complete']:
                        needed=byte_size(h)+byte_size(additions)
                        if len(deferred)<limits.hypotheses and deferred_bytes+needed<=limits.retrieval_bytes:
                            deferred.append((h,additions));deferred_bytes+=needed;stats['deferred_incomplete']+=1
                        else:stats['deferred_budget_refusals']+=1;stops.add('deferred_hypothesis_budget')
                    else:accept(h,additions)
                    rejected.add(key)
            if not simulation['complete'] and len(nodes)>=limits.cards:stops.add('card_depth_budget')
        if queue and len(hypotheses)>=limits.hypotheses:stops.add('hypothesis_budget')
        for h,source in deferred:
            if len(hypotheses)>=limits.hypotheses:break
            accept(h,source)
        stats['elapsed_ms']=round((time.perf_counter()-start)*1000,3)
        stats['unexplored_hypotheses']=len(queue)
        result['stops']=sorted(stops);stats['evidence_bytes']=0
        for _ in range(3):stats['evidence_bytes']=byte_size(result)
        # Very large caller-supplied request evidence is refused as a whole.
        if byte_size(result)>limits.evidence_bytes:
            return dict(version=VERSION,hypotheses=[],evidence={},stops=['essential_request_evidence_budget'],
                diagnostics=dict(evidence_refusals=stats['evidence_refusals']+1),verification='No engine claimed.')
        return result


def discovery_packet(result,*,existing_input_bytes=0,workload="deep"):
    profile=capacity(workload)
    if type(existing_input_bytes) is not int or existing_input_bytes<0:raise ValueError('Invalid existing input bytes')
    raw=encoded(result);size=len(raw.encode())
    if size>profile.context_bytes or size+existing_input_bytes>profile.input_bytes:raise ValueError('Essential discovery evidence exceeds context/combined input budget')
    return raw
