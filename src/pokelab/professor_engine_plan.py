"""M6 orchestration over M2–M5, with session-local source evidence and no writes.

Legality, a represented resource sequence, and repeatable gameplay are separate
claims. No model response can upgrade the locally computed verification status.
"""
from collections import OrderedDict, Counter
from copy import deepcopy
from dataclasses import asdict,replace
import json
from pathlib import Path
import re
import sqlite3
from time import monotonic, perf_counter

from .complementary_retrieval import ComplementaryIndex,RelationshipQuery
from .engine_discovery import EngineDiscovery, Request, Limits, byte_size
from .engine_evaluation import EngineEvaluator
from .functional_index import require_current
from .engine import normalized_name
from .mechanics_discovery import digest
from .agent_capacity import DEEP

VERSION='professor-engine-plan-v1'
MAX_SOURCE_BYTES=32*1024*1024
MAX_SOURCE_CARDS=20000
MAX_PACKAGE=16
MAX_ADMITTED=80
MAX_EVIDENCE_BYTES=8*1024*1024

INSTRUCTIONS='''Use engine_plan as the captured construction objective, not as a proven gameplay engine.
Include every engine_plan.required_components minimum and its evolution setup.
Use the selected M5 hypothesis and supplied complete card text to explain strategic
identity, chosen interactions, setup, recurring inputs, weaknesses and alternatives.
Preserve exact requested cards and constraints through every repair. Do not replace
the plan with an unrelated archetype. Respect unknown targets, guards and timing;
do not claim verified gameplay, sustainable loops, setup odds or win rates from a
conditional resource sequence. Engine verification is computed locally, separately
from exact60 legality. If required support cannot fit, return an honest limitation.
'''


def requested(envelope):
    """Construction routing only; the source interpreter decides mechanics."""
    if envelope.get('lifecycle')!='FINALIZE' or not envelope.get('artifact_mutation_allowed',True):return False
    intent=envelope.get('strategic_intent') or {}
    return bool(intent.get('engine_objective') or
        envelope.get('selected_core') and re.search(r'\b(?:engine|mechanic|loop|combo|combination|interaction|experimental)\b',envelope.get('user_question',envelope['question']),re.I))


class EvidenceStore:
    """Bounded by bytes, count and conversation-length TTL. Never durable memory."""
    def __init__(self):self.items=OrderedDict();self.catalog=None

    def retain(self,key,value):
        now=monotonic()
        for old in list(self.items):
            if now-self.items[old][0]>1800:del self.items[old]
        size=byte_size(value)
        if size>MAX_EVIDENCE_BYTES:raise ValueError('engine_evidence_budget')
        self.items[key]=(now,deepcopy(value),size);self.items.move_to_end(key)
        while len(self.items)>8 or sum(v[2] for v in self.items.values())>MAX_EVIDENCE_BYTES:self.items.popitem(last=False)

    def get(self,key):
        item=self.items.get(key)
        if not item or monotonic()-item[0]>1800:return None
        return item[1]

    def expand(self,key,effect_ids):
        """Targeted local source expansion; never arbitrary model-supplied text."""
        value=self.get(key)
        if value is None:raise ValueError('engine_evidence_expired')
        ids=set(effect_ids);available={**value.get('seed_evidence',{}),**value['discovery']['evidence']}
        if len(ids)>8 or not ids<=set(available):raise ValueError('unknown_engine_evidence')
        result={i:available[i] for i in sorted(ids)}
        if byte_size(result)>DEEP.context_bytes:raise ValueError('engine_expansion_budget')
        return deepcopy(result)

    def index(self,path,required_printings=()):
        path=Path(path);stat=path.stat();wal=Path(str(path)+'-wal')
        stamp=(str(path.resolve()),tuple(sorted(required_printings)),stat.st_mtime_ns,stat.st_size,
               (wal.stat().st_mtime_ns,wal.stat().st_size) if wal.exists() else None)
        if self.catalog and self.catalog[0]==stamp:return self.catalog[1:]
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN');require_current(db)
            # Search every Standard-eligible gameplay identity, avoiding duplicate
            # art. M3 research retrieval still supports historical evidence; this
            # construction path may only select playable Standard components.
            source=db.execute('SELECT c.raw,c.checked_at,f.id,f.standard FROM gameplay_functions f JOIN cards c ON c.id=f.canonical_printing WHERE c.game=\'tcg\' AND f.standard=1 ORDER BY f.id LIMIT ?', (MAX_SOURCE_CARDS+1,)).fetchall()
            seen={json.loads(r[0])['id'] for r in source}
            for printing in required_printings:
                if printing not in seen:
                    row=db.execute('SELECT c.raw,c.checked_at,p.functional_id,p.standard FROM cards c JOIN gameplay_printings p ON p.printing_id=c.id WHERE c.game=\'tcg\' AND c.id=?',(printing,)).fetchone()
                    if row:source.append(row);seen.add(printing)
        if len(source)>MAX_SOURCE_CARDS or sum(len(r[0].encode()) for r in source)>MAX_SOURCE_BYTES:raise ValueError('engine_catalog_budget')
        records=[dict(card=json.loads(raw),checked_at=checked,functional_identity=fid,standard=legal) for raw,checked,fid,legal in source]
        index=ComplementaryIndex(records)
        self.catalog=(stamp,index,records)
        return index,records


def store(service):
    if not hasattr(service,'professor_evidence'):service.professor_evidence=EvidenceStore()
    return service.professor_evidence


def _package(hypothesis,records):
    """Close a complete selected package, never drop Stage2s or intermediates."""
    by_printing={r['card']['id']:r for r in records}
    by_name={}
    for r in records:
        if r['standard']==1:by_name.setdefault(normalized_name(r['card']['name']),[]).append(r)
    chosen={};missing=[];visiting=set()
    def add(printing):
        if printing in chosen:return
        if printing in visiting:raise ValueError('cyclic_evolution_metadata')
        row=by_printing.get(printing)
        if row is None or row['standard']!=1:raise ValueError('engine_component_not_standard')
        if len(chosen)+len(visiting)>=MAX_PACKAGE:raise ValueError('engine_package_budget')
        visiting.add(printing)
        raw=row['card'];parent=raw.get('evolveFrom')
        if parent:
            parents=sorted(by_name.get(normalized_name(parent),[]),key=lambda r:r['card']['id'])
            if not parents:missing.append('evolution predecessor: '+parent)
            else:add(parents[0]['card']['id'])
        elif raw.get('stage') in ('Stage1','Stage2'):missing.append('missing evolution metadata: '+raw['name'])
        chosen[printing]=row;visiting.remove(printing)
    for card in hypothesis.get('cards',[]):add(card['printing'])
    return list(chosen.values()),missing


def _requirements(rows,mandatory):
    result={}
    for row in rows:
        key=row['functional_identity']
        result.setdefault(key,dict(candidate_id=key,printing_id=row['card']['id'],name=row['card']['name'],minimum=1,exact_printing=False))
    for card in mandatory:
        result[card['candidate_id']]=dict(candidate_id=card['candidate_id'],printing_id=card['printing_id'],name=card['name'],minimum=1,exact_printing=True)
    return list(result.values())


CONSTRUCTION_LIMITS=Limits(hypotheses=16,retrieval_calls=64,branching=12,expansions=256,actions=32,pages=6,seconds=10)


def seed_setup(index,records,intent):
    """Explicit hypothetical starting stock, never a claim about a live board.

    A construction can choose Basic typed Energy for a printed generic Energy
    input. Anchor that choice in existing legal catalog identities so a later
    dependency can retain Basic-vs-Special restrictions instead of guessing.
    """
    names={r['name'] for r in intent.get('requested_mechanics',[]) if r.get('name')}
    printing=intent['requested_cards'][0]['printing_id']
    effects=[e for e in index.entries if e[3].printing==printing and (not names or e[3].component_name in names) and e[4].operations]
    if len(effects)!=1:return (),[]
    entries=[];requirements=[]
    basic={r['functional_identity'].lower() for r in records if r['standard']==1}
    for operation in effects[0][4].operations:
        for flow in operation.consumed:
            if flow.quantity.mode!='exact' or type(flow.quantity.value) is not int or flow.owner!='controller':continue
            if flow.resource=='energy_card' and flow.types and all('deck-basic-energy:'+t.lower() in basic for t in flow.types):
                flow=replace(flow,restrictions=tuple(sorted(set(flow.restrictions)|{'Basic'})))
            entries.append(flow)
            requirements.append(dict(effect_id=effects[0][3].id,kind='construction_starting_stock_assumption',verified=False,resource=asdict(flow)))
    return tuple(entries),requirements


def create(index,records,intent,*,limits=CONSTRUCTION_LIMITS):
    """Reusable deterministic integration boundary for independent fixture tests."""
    start=perf_counter();mandatory=deepcopy(intent['requested_cards'])
    seed=mandatory[0]['printing_id']
    available,setup=seed_setup(index,records,intent)
    discovery=EngineDiscovery(index).discover(Request(seed_printing=seed,strategic_intent=intent,available=available),limits)
    prior_discovery=None;additional_discovery=None;passes=1
    # A direct reattachment search can miss a required discard/recovery bridge.
    # Ask the existing M4 planner to close that explicit output dependency while
    # retaining its mandatory-core gate. No new graph search or ranking is added.
    if not any(h['flow_status']=='complete_under_stated_conditions' for h in discovery.get('hypotheses',[])):
        dependencies=[d for e in index.entries if e[3].printing==seed for o in e[4].operations for d in o.dependencies if d.kind=='potential_reattachment']
        if dependencies:
            dependency=dependencies[0]
            objective=RelationshipQuery('produces',dependency.resource,dependency.types or (),destination_zone=dependency.destination_zone,owner='controller')
            expanded=EngineDiscovery(index).discover(Request(objective=objective,strategic_intent=intent,available=available,
                quantity=dependency.quantity.value if dependency.quantity.mode=='exact' else 1,bind_seed_from_intent=False),limits)
            passes=2
            if any(h['flow_status']=='complete_under_stated_conditions' for h in expanded.get('hypotheses',[])):
                prior_discovery=discovery;discovery=expanded
            else:additional_discovery=expanded
    hypotheses=discovery.get('hypotheses',[])
    packages={};package_errors={}
    for h in hypotheses:
        try:
            rows,missing=_package(h,records)
            packages[h['id']]=[r['card']['id'] for r in rows if r['card']['id'] not in {c['printing'] for c in h['cards']}]
            package_errors[h['id']]=missing
        except ValueError as exc:package_errors[h['id']]=[str(exc)]
    evaluation=EngineEvaluator(index,records).evaluate(discovery,packages=packages)
    eligible=[a for a in evaluation['assessments'] if a['intent_alignment']=='aligned' and a['eligibility']=='standard_playable'
        and a['mechanical_status']!='contradicted' and a['decision'] not in ('less_efficient_on_known_facts','reject_claim_keep_evidence')
        and not package_errors.get(a['id']) and by_flow_complete(discovery,a['id'])]
    # M5 owns comparisons; prefer a retained executable hypothesis over a partial
    # lead. Stable IDs only break otherwise undecided choices, not popularity.
    by_id={h['id']:h for h in hypotheses}
    eligible.sort(key=lambda a:(a['mechanical_status']!='supported_resource_sequence',
        len(a['confidence']['unresolved']),a['dimensions']['opportunity_cost']['minimum_one_copy_slots'],
        a['dimensions']['opportunity_cost']['actions'],a['id']))
    assessment=eligible[0] if eligible else None
    h=by_id[assessment['id']] if assessment else None
    selected_rows,_=_package(h,records) if h else ([],[])
    source={r['card']['id']:r for r in records}
    for c in mandatory:
        if c['printing_id'] not in source:raise ValueError('mandatory_engine_source_missing')
        if source[c['printing_id']]['functional_identity']!=c['candidate_id']:raise ValueError('mandatory_engine_identity_mismatch')
    if not selected_rows:
        selected_rows,missing=_package(dict(cards=[dict(printing=c['printing_id']) for c in mandatory]),records)
    else:missing=[]
    energy_minima={};attack_costs=[];seed_evidence={}
    selected_effects={c['effect_id'] for c in h['cards']} if h else {e[3].id for e in index.entries if e[3].printing==seed and (not intent.get('requested_mechanics') or e[3].component_name in {c['name'] for c in intent['requested_mechanics']})}
    for entry in index.entries:
        if entry[3].id not in selected_effects:continue
        if entry[3].printing==seed:
            seed_evidence[entry[3].id]=dict(printing=entry[3].printing,functional_identity=entry[0],name=entry[2],component=entry[3].component,component_name=entry[3].component_name,interpretation=asdict(entry[4]))
        for requirement in entry[4].requirements:
            if requirement.kind=='requires_attached_energy' and requirement.status=='supported' and requirement.quantity.mode in ('exact','at_least'):
                for kind in requirement.types or ():
                    if kind not in ('any_energy_type','Colorless'):energy_minima[kind]=max(energy_minima.get(kind,0),requirement.quantity.value)
        costs=dict(entry[4].attack_energy_requirements)
        if costs:
            attack_costs.append(dict(effect_id=entry[3].id,requirements=list(costs.items()),source='printed attack cost'))
            colored={k:v for k,v in costs.items() if k!='Colorless'}
            if colored:
                first=sorted(colored)[0];colored[first]+=costs.get('Colorless',0)
                for kind,n in colored.items():energy_minima[kind]=max(energy_minima.get(kind,0),n)
    for flow in available:
        if flow.resource=='energy_card' and flow.types and len(flow.types)==1:
            kind=flow.types[0];energy_minima[kind]=max(energy_minima.get(kind,0),flow.quantity.value)
    energies=[]
    for kind,n in sorted(energy_minima.items()):
        row=next((r for r in records if r['functional_identity'].lower()=='deck-basic-energy:'+kind.lower() and r['standard']==1),None)
        if row:
            energies.append(dict(candidate_id=row['functional_identity'],quantity=n,type=kind))
            if row not in selected_rows:selected_rows.append(row)
        else:missing.append('Unresolved Energy supply: '+kind)
    required=_requirements(selected_rows,mandatory)
    for resource in energies:
        next(r for r in required if r['candidate_id']==resource['candidate_id'])['minimum']=resource['quantity']
    plan=dict(version=VERSION,requested_objective=deepcopy(intent),mandatory_cards=mandatory,
        selected_hypothesis_id=h['id'] if h else None,
        required_components=required,attack_costs=attack_costs,planned_energy_supply=energies,
        mechanical_effects=[dict(effect_id=c['effect_id'],printing=c['printing'],name=discovery['evidence'][c['effect_id']]['component_name'] or c['name']) for c in h['cards']] if h else [dict(effect_id=key,printing=value['printing'],name=value['component_name'] or value['name']) for key,value in seed_evidence.items()],
        gameplay_sequence=deepcopy(h['sequence']) if h else [],
        setup_requirements=deepcopy([*setup,*h['setup_conditions'],*h['starting_assumptions']]) if h else [*setup,*missing],
        recurring_resources=dict(starting=deepcopy(h['starting_resources']),resulting=deepcopy(h['resulting_resources']),assessment=deepcopy(assessment['dimensions']['engine_synergy'])) if h else {},
        dependencies=deepcopy(h['unresolved_requirements']+h['missing_resources']) if h else [dict(effect_id=key,requirement=r,satisfied='not_verified') for key,value in seed_evidence.items() for r in value['interpretation']['requirements']],
        uncertainties=deepcopy([*h['mechanical_uncertainties'],*missing]) if h else ['No supported multi-card hypothesis was found within the bounded search.',*missing],
        tradeoffs=deepcopy(assessment['dimensions']) if assessment else {},
        alternatives=[dict(id=a['id'],decision=a['decision'],mechanical_status=a['mechanical_status'],components=[c['name'] for c in by_id[a['id']]['cards']],evidence_ref=a['id']) for a in evaluation['assessments'] if not h or a['id']!=h['id']],
        assumed_starting_stock=bool(setup),recovery_after_attacker_loss='not_verified',
        selection_policy='M5 non-dominated complete sequences; prefer fewer unresolved assumptions, then known package slots/actions. This is a conservative construction choice, not a competitive ranking.',
        timing_scope='A symbolic sequence is not a same-turn play order. An attack ends the turn; later effects require their next legal printed timing window.',
        scope='Bounded resource interpretation; no full gameplay simulation or competitive viability claim.')
    # One JSON-portable contract locally and across serialization repairs.
    plan=json.loads(json.dumps(plan,ensure_ascii=False))
    plan['id']=digest(plan)
    plan['evidence_ref']=plan['id']
    bundle=dict(plan=deepcopy(plan),discovery=discovery,seed_evidence=seed_evidence,prior_discovery=prior_discovery,additional_discovery=additional_discovery,evaluation=evaluation,source_records=[deepcopy(r) for r in selected_rows],package_errors=package_errors,
        diagnostics=dict(elapsed_ms=round((perf_counter()-start)*1000,3),source_cards=len(records),hypotheses=len(hypotheses),discovery_passes=passes))
    bundle['diagnostics']['retained_bytes']=byte_size(bundle)
    return plan,bundle


def by_flow_complete(discovery,key):
    return any(h['id']==key and h['flow_status']=='complete_under_stated_conditions' for h in discovery['hypotheses'])


def admit(sandbox,plan,bundle):
    """Expand admission only; existing candidate scores and ordering are unchanged."""
    result=deepcopy(sandbox);candidates=result['candidates'];by_id={r['candidate_id']:r for r in candidates}
    required={r['candidate_id'] for r in plan['required_components']}
    for row in bundle['source_records']:
        key=row['functional_identity'];raw=row['card']
        if key in by_id:continue
        value=dict(candidate_id=key,printing_id=raw['id'],role='engine-component',requested_core=False,
            ace_spec='ACE SPEC' in raw.get('rarity','').upper(),basic_energy=key.startswith('deck-basic-energy:'),
            copy_limit_name=normalized_name(raw['name']),predecessor_candidate_ids=[],**deepcopy(raw))
        candidates.append(value);by_id[key]=value
    if len(candidates)>MAX_ADMITTED:raise ValueError('engine_candidate_budget')
    for row in candidates:
        if row['candidate_id'] in required:
            row['engine_required']=True
            row['predecessor_candidate_ids']=[c['candidate_id'] for c in candidates if normalized_name(c.get('name',''))==normalized_name(row.get('evolveFrom',''))] if row.get('evolveFrom') else []
    return result


def attach(service,envelope,requirements=None,history=None):
    """Run after conventional dispatch; restore the same plan for repairs/changes."""
    prior=(requirements or {}).get('engine_plan')
    if prior is None and not envelope.get('new_build') and envelope.get('generated_intent'):
        prior=((history or {}).get('artifacts',{}).get('generated_deck',{}).get('report',{}).get('engine_plan'))
    if prior:
        envelope['engine_plan']=deepcopy(prior)
        bundle=store(service).get(prior['evidence_ref'])
        if bundle:
            index,_=store(service).index(service.paths['cards'],[c['printing_id'] for c in prior['mandatory_cards']])
            if index.snapshot_hash!=bundle['discovery']['snapshot_hash']:raise ValueError('engine_source_snapshot_changed')
            envelope['candidate_sandbox']=admit(envelope['candidate_sandbox'],prior,bundle)
        return
    if not requested(envelope) or envelope.get('generation',{}).get('build_mode')!='custom':return
    intent=deepcopy(envelope.get('strategic_intent'))
    if not intent:
        core=envelope['selected_core'];candidate=next(r for r in envelope['candidate_sandbox']['candidates'] if r['candidate_id']==core['candidate_id'])
        intent=dict(objective=envelope.get('user_question',envelope['question']),format='standard',requested_cards=[dict(candidate_id=core['candidate_id'],printing_id=core.get('printing_id') or candidate['printing_id'],name=candidate['name'])],requested_mechanics=[],explicit_constraints=[envelope.get('user_question',envelope['question'])],engine_objective=True)
    evidence=store(service);index,records=evidence.index(service.paths['cards'],[c['printing_id'] for c in intent['requested_cards']])
    plan,bundle=create(index,records,intent)
    evidence.retain(plan['id'],bundle)
    envelope['candidate_sandbox']=admit(envelope['candidate_sandbox'],plan,bundle)
    envelope['engine_plan']=plan
    envelope['engine_diagnostics']=bundle['diagnostics']


def enforce(report,plan):
    """Required package is a construction constraint, not a model assertion."""
    if not plan or report.get('kind')!='list':return
    report['engine_plan']=deepcopy(plan)
    counts=Counter()
    for row in report['cards']:counts[row.get('candidate_id')]+=row['quantity']
    missing=[r for r in plan['required_components'] if counts[r['candidate_id']]<r['minimum']]
    for required in plan['required_components']:
        if required.get('exact_printing') and any(r.get('candidate_id')==required['candidate_id'] and r.get('printing_id')!=required['printing_id'] for r in report['cards']):
            if required not in missing:missing.append(required)
    report['engine_missing_components']=deepcopy(missing)
    if missing:
        report['hard_validation'].append('Required engine components are missing: '+', '.join(r['name'] for r in missing))
        report['validation_status']='NEEDS_REPAIR'
    report['engine_verification']=dict(status='not_verified',missing_components=[r['candidate_id'] for r in missing],reason='Final engine replay pending; legality alone does not verify the engine.')


def verify(service,report,plan):
    bundle=store(service).get(plan['evidence_ref'])
    status='not_verified';reasons=[]
    assessment=None
    if report.get('engine_missing_components'):reasons.append('Required engine package is incomplete.')
    elif report.get('validation_status')!='VALIDATED':reasons.append('The final deck has not passed construction validation.')
    elif bundle is None or bundle['plan']!=plan:reasons.append('Source-linked engine evidence is unavailable or changed; a fresh investigation is required.')
    elif not plan['selected_hypothesis_id']:reasons.append('No supporting hypothesis was selected from the bounded discovery.')
    else:
        assessment=next(a for a in bundle['evaluation']['assessments'] if a['id']==plan['selected_hypothesis_id'])
        hypothesis=next(h for h in bundle['discovery']['hypotheses'] if h['id']==assessment['id'])
        if assessment['mechanical_status']!='contradicted' and hypothesis['flow_status']=='complete_under_stated_conditions':
            status='conditionally_supported'
            if (assessment['mechanical_status']=='supported_resource_sequence' and not hypothesis['unresolved_requirements']
                and not hypothesis['mechanical_uncertainties'] and not hypothesis['starting_assumptions'] and not plan.get('assumed_starting_stock')):status='mechanically_verified'
            reasons.append('Represented resource sequence is supported under the recorded setup, target and timing conditions.')
        else:reasons.append('The selected hypothesis has unresolved mechanics or an incomplete resource sequence.')
    recovery=[]
    if bundle:
        ids={r.get('candidate_id') for r in report.get('cards',[])}
        index,_=store(service).index(service.paths['cards'],[c['printing_id'] for c in plan['mandatory_cards']]) if hasattr(service,'paths') else (None,None)
        for entry in index.entries if index else ():
            if entry[0] not in ids:continue
            for op in entry[4].operations:
                if op.action=='recover_cards' and any(f.resource=='pokemon_card' and f.owner=='controller' and f.zone in ('hand','deck') for f in op.produced):
                    recovery.append(dict(candidate_id=entry[0],printing=entry[3].printing,effect_id=entry[3].id,status='potential_recovery_requires_eligibility_and_rebuild_validation'))
    result=dict(status=status,scope='Implemented resource rules only; no full gameplay simulation.',reasons=reasons,
        recurring_sustainability=(assessment or {}).get('dimensions',{}).get('engine_synergy',{}),
        recovery_after_attacker_loss='not_verified',recovery_evidence=recovery,
        objective_constraints='retained; arbitrary natural-language requirements are not all mechanically provable',
        competitive_viability='not_measured',evidence_ref=plan['evidence_ref'])
    report['engine_verification']=result
    return result


def explain(answer,report,plan):
    """Server-owned labels prevent a model from upgrading mechanical certainty."""
    verification=report['engine_verification']
    names=', '.join(c['name'] for c in plan['required_components'])
    effect_names={c['effect_id']:c['name'] for c in plan['mechanical_effects']}
    sequence=' → '.join(effect_names.get(s['effect_id'],'recorded effect') for s in plan['gameplay_sequence'])
    texts=['Engine plan: '+names+'.',
        ('The supporting cards were chosen to connect effects to the requested mechanic. The plan keeps other investigated approaches and their unresolved requirements available for review.' if plan['selected_hypothesis_id'] else 'The requested core is retained, but this search did not establish a supporting engine. Treat the deck as a proposal for review; the original strategy is still unverified.'),
        'Resource sequence: '+(sequence or 'No executable supporting sequence has been established')+'. '+plan['timing_scope'],
        'Engine verification: '+verification['status'].replace('_',' ')+'. '+' '.join(verification['reasons']),
        'Setup priorities: establish the required evolution lines and eligible targets before the recorded effect sequence. Recurring inputs must satisfy the printed costs and usage limits.',
        'Attacker-loss recovery and competitive viability have not been verified. Setup odds, matchup advantages and win rates are not measured.']
    if plan['planned_energy_supply']:texts.append('Planned recurring Energy supply: '+', '.join(str(r['quantity'])+' '+r['type']+' Basic Energy minimum in the list' for r in plan['planned_energy_supply'])+'. These counts preserve represented costs; they are not setup-probability estimates.')
    if plan['alternatives']:texts.append('Other investigated approaches: '+'; '.join(', '.join(a['components'])+' ('+a['mechanical_status'].replace('_',' ')+')' for a in plan['alternatives'][:3])+'.')
    answer['paragraphs'].extend(dict(text=text,evidence=[]) for text in texts)
    answer['engine_plan']=deepcopy(plan);answer['engine_verification']=deepcopy(verification)
