"""Opt-in M5 evaluation. No catalog search, deck writes, provider or Agent hooks.

The replay establishes a narrow resource ledger, not full TCG legality. Benefits
are counted once in that ledger; all six views reference it. Unknown package and
board facts block dominance rather than receiving invented numerical penalties.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass
from itertools import combinations
import json
import time

from .engine_discovery import _run_component, _signature, byte_size
from .mechanical_interpretation import Flow, Quantity
from .mechanics_discovery import digest

APPROACHES = ('dimensional', 'strict_gate', 'dependency_pareto')
DEFAULT_APPROACH = 'dependency_pareto'
VERSION = 'engine-evaluation-v1'


@dataclass(frozen=True)
class EvaluationLimits:
    candidates: int = 16
    actions: int = 64
    package_cards: int = 16
    input_bytes: int = 1000000
    output_bytes: int = 2000000

    def __post_init__(self):
        for key, maximum in [('candidates', 32), ('actions', 64), ('package_cards', 32),
                             ('input_bytes', 2000000), ('output_bytes', 4000000)]:
            if type(getattr(self, key)) is not int or not 1 <= getattr(self, key) <= maximum:
                raise ValueError('Invalid evaluation bound: ' + key)


def _flow(value):
    q = value['quantity']
    return Flow(value['resource'], Quantity(**q), tuple(value['types']) if value.get('types') else None,
                value['zone'], value['owner'], tuple(value.get('restrictions', ())),
                value.get('quantity_scope', 'total'))


def _ledger(stock):
    result = Counter()
    for f, n in stock:
        # Deliberately retain target-specific zones and class restrictions.
        key = (f.resource, f.zone, f.owner, tuple(f.types or ()), tuple(sorted(f.restrictions)))
        result[key] += n
    return result


class EngineEvaluator:
    """Validate M4 evidence against the existing M3 snapshot, then compare.

    source_records optionally supplies exact, hash-checked card metadata for
    package accounting. packages maps hypothesis IDs to explicitly supplied
    support printings, not recommended counts or generated evolution lines.
    """
    def __init__(self, index, source_records=()):
        self.index = index
        self.entries = {e[3].id: e for e in index.entries}
        self.facts = {}
        by_printing = {}
        self.rules = {}
        for entry in index.entries:
            by_printing.setdefault(entry[3].printing, entry)
            if json.loads(entry[3].structured_json).get('field') == 'rules':
                self.rules.setdefault(entry[3].printing, []).append(asdict(entry[4]))
        for row in source_records:
            card = row['card']; printing = card['id']; entry = by_printing.get(printing)
            # An evolution predecessor/Basic Energy may have no effect body.
            # Validate its original source anchor without inventing mechanics.
            if entry is None and getattr(index,'card_sources',{}).get(printing)==dict(functional_identity=row['functional_identity'],source_card_hash=digest(card)):
                self.facts[printing]=deepcopy(card)
                continue
            if entry is None or digest(card) != entry[3].source_card_hash or row['functional_identity'] != entry[0]:
                raise ValueError('Package metadata must match indexed source and identity')
            self.facts[printing] = deepcopy(card)

    def evaluate(self, discovery, *, packages=None, approach=DEFAULT_APPROACH, limits=EvaluationLimits()):
        if approach not in APPROACHES:
            raise ValueError('Unknown evaluation approach')
        if byte_size(discovery) > limits.input_bytes:
            raise ValueError('Evaluation input bound; mandatory evidence was not truncated')
        if discovery.get('snapshot_hash') != self.index.snapshot_hash:
            raise ValueError('Discovery/index snapshot mismatch')
        hypotheses = discovery.get('hypotheses', [])
        if len(hypotheses) > limits.candidates:
            raise ValueError('Candidate bound; select an explicit input set')
        ids = [h['id'] for h in hypotheses]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate hypothesis identity')
        packages = packages or {}
        if set(packages) - set(ids):
            raise ValueError('Support package has no hypothesis')
        start = time.perf_counter()
        assessments = [self._assess(h, discovery, packages.get(h['id'], ()), limits) for h in hypotheses]
        comparisons = [self._compare(a, b, approach) for a, b in combinations(assessments, 2)]
        for a in assessments:
            # Comparison signature is a temporary index of fields already kept
            # in the hypothesis/evidence and dimensional views, not new evidence.
            del a['comparison_signature']
            a['decision'] = 'retain_for_investigation'
            a['decision_reasons'] = []
            if a['intent_alignment'] != 'aligned':
                a['decision'] = 'outside_mandatory_objective'
            elif a['mechanical_status'] == 'contradicted':
                a['decision'] = 'reject_claim_keep_evidence'
            elif a['eligibility'] != 'standard_playable':
                a['decision'] = 'research_only_not_standard_playable'
            elif approach == 'strict_gate' and a['mechanical_status'] != 'supported_resource_sequence':
                a['decision'] = 'needs_interpretation_before_comparison'
            for comparison in comparisons:
                if comparison.get('dominated') == a['id']:
                    a['decision'] = 'less_efficient_on_known_facts'
                    a['decision_reasons'].append(comparison)
        result = dict(version=VERSION, approach=approach, snapshot_hash=self.index.snapshot_hash,
                      request=deepcopy(discovery.get('request')), assessments=assessments,
                      comparisons=comparisons, hypotheses=deepcopy(hypotheses),
                      evidence=deepcopy(discovery.get('evidence', {})),
                      diagnostics=dict(candidates=len(assessments), comparisons=len(comparisons), model_calls=0,
                                       elapsed_ms=(time.perf_counter()-start)*1000),
                      scope='Conditional resource analysis and strategic plausibility; no competitive performance measured.')
        if byte_size(result) > limits.output_bytes:
            raise ValueError('Evaluation output bound; mandatory evidence was not truncated')
        return result

    def _assess(self, h, packet, support, limits):
        if len(support) > limits.package_cards or len(set(support)) != len(support):
            raise ValueError('Invalid explicit support package')
        if len(h.get('sequence', [])) > limits.actions or len(h.get('cards', [])) > 4:
            raise ValueError('Hypothesis action/card bound')
        problems = []; unknown = []; nodes = {}; printings = set()
        for card in h['cards']:
            eid = card['effect_id']; entry = self.entries.get(eid)
            if eid in nodes or card['printing'] in printings or any(n[0]==card['functional_identity'] for n in nodes.values()):
                problems.append('duplicate_engine_identity:' + eid)
            evidence = packet.get('evidence', {}).get(eid, {})
            if (entry is None or card['printing'] != entry[3].printing or card['functional_identity'] != entry[0]
                    or evidence.get('printing') != entry[3].printing
                    or evidence.get('functional_identity') != entry[0]
                    or digest(evidence.get('interpretation')) != digest(asdict(entry[4]))
                    or digest(evidence.get('card_rules', [])) != digest(self.rules.get(entry[3].printing, []))):
                problems.append('source_or_identity_mismatch:' + eid)
                continue
            nodes[eid] = entry; printings.add(card['printing'])
            if entry[4].source_verification != 'card_hash_and_component':
                unknown.append('source_not_fully_verified:' + eid)
            if not entry[1]: unknown.append('not_standard_playable:' + eid)
            if entry[4].status != 'supported' or entry[4].unresolved_spans or entry[4].uncertainties:
                unknown.append('partial_interpretation:' + eid)
            if entry[4].requirements or entry[4].attack_energy_requirements:
                unknown.append('prerequisites_require_board_validation:' + eid)
            if any(op.targets for op in entry[4].operations):
                unknown.append('target_binding_requires_board_validation:' + eid)
        conditions = dict(setup=deepcopy(h.get('setup_conditions', [])),
                          requirements=deepcopy(h.get('unresolved_requirements', [])),
                          uncertainties=deepcopy(h.get('mechanical_uncertainties', [])),
                          missing_resources=deepcopy(h.get('missing_resources', [])),
                          assumptions=deepcopy(h.get('starting_assumptions', [])),
                          blockers=deepcopy(h.get('blockers', [])))
        conditions['source_prerequisites'] = [dict(effect_id=eid, requirements=asdict(e[4])['requirements'],
            operation_requirements=[asdict(r) for o in e[4].operations for r in o.requirements],
            attack_energy_requirements=asdict(e[4])['attack_energy_requirements'],
            usage_limits=asdict(e[4])['usage_limits']) for eid,e in nodes.items()
            if e[4].requirements or e[4].attack_energy_requirements or e[4].usage_limits
            or any(o.requirements for o in e[4].operations)]
        if any(conditions[k] for k in ('requirements', 'uncertainties', 'missing_resources')):
            unknown.append('discovery_requirements_not_verified')
        intent = packet.get('request', {}).get('strategic_intent') or {}
        mandatory = intent.get('requested_cards', [])
        aligned = all(any(c['printing'] == required['printing_id'] and
                         (required.get('candidate_id') in (None, 'unresolved', c['functional_identity']))
                         and (required.get('functional_identity') in (None, c['functional_identity']))
                         for c in h['cards']) for required in mandatory)
        seed = packet.get('request', {}).get('seed_printing')
        if seed and seed not in printings: aligned = False
        seed_effect = packet.get('request', {}).get('seed_effect_id')
        if seed_effect and seed_effect not in nodes: aligned = False
        mechanics = {m['name'] for m in intent.get('requested_mechanics', []) if isinstance(m, dict) and m.get('name')}
        core_printings={c['printing_id'] for c in mandatory} or ({seed} if seed else set())
        if mechanics and not mechanics <= {e[3].component_name for e in nodes.values()
                                           if not core_printings or e[3].printing in core_printings}: aligned = False
        objective = packet.get('request', {}).get('objective')
        if objective and digest(objective) != digest(h.get('objective')): aligned = False
        if objective and packet['request'].get('quantity') != h.get('quantity'): aligned = False
        if digest(h.get('starting_resources', [])) != digest(packet.get('request', {}).get('available', [])):
            problems.append('starting_resources_differ_from_authoritative_request')
        # Do not infer that arbitrary natural-language constraints were satisfied.
        if intent: unknown.append('natural_language_objective_constraints_retained_not_proven')
        stock = []
        starting = h.get('starting_resources', [])
        if not starting:
            starting = [raw for assumption in h.get('starting_assumptions', [])
                        if assumption.get('kind') == 'assumed_seed_setup' for raw in assumption.get('resources', [])]
            if starting: unknown.append('seed_setup_assumed_not_verified')
        if len(starting) > 64: raise ValueError('Starting resource bound')
        for raw in starting:
            f = _flow(raw)
            if f.quantity.mode != 'exact' or type(f.quantity.value) is not int or not 0 <= f.quantity.value <= 1000:
                raise ValueError('Invalid starting resource')
            stock.append((f, f.quantity.value))
        initial = list(stock); origins = [None]*len(stock); links = []; used = Counter(); ended = False; replay_failed = False
        for step in h.get('sequence', []):
            eid = step['effect_id']; entry = nodes.get(eid)
            if entry is None:
                problems.append('sequence_effect_not_in_verified_cards:' + eid); break
            interp = entry[4]
            if step.get('printing') != entry[3].printing or step.get('operations') != list(range(len(interp.operations))):
                problems.append('sequence_component_scope_mismatch'); break
            if ended: problems.append('action_after_end_turn'); break
            repeat = any(u.scope == 'repeatable_explicit' for u in interp.usage_limits)
            if used[eid] and not repeat:
                problems.append('unproven_repeated_activation'); break
            exhausted = False
            for usage in interp.usage_limits:
                count = used[eid]
                if usage.scope.startswith('shared_name:') or usage.scope == 'named_effect':
                    count = sum(n for other, n in used.items() if any(u.scope == usage.scope and u.window == usage.window
                        and (usage.scope != 'named_effect' or nodes[other][3].component_name == entry[3].component_name)
                        for u in nodes[other][4].usage_limits))
                if usage.maximum is not None and count >= usage.maximum: exhausted = True
            if exhausted: problems.append('printed_usage_limit_exceeded'); break
            trial, missing, issues, ended = _run_component(entry, stock)
            if trial is None:
                unknown.extend(issues or ['resource_deficit']); replay_failed = True; break
            for i, (f, count) in enumerate(stock):
                spent = count-trial[i][1]
                if spent and origins[i] and origins[i] != eid:
                    links.append(dict(producer=origins[i], consumer=eid, resource=asdict(f), quantity=spent,
                                      status='resource_compatible_target_and_guards_conditional'))
            origins.extend([eid]*(len(trial)-len(stock))); stock = trial; used[eid] += 1
        if set(nodes)-set(used): unknown.append('not_all_components_executed')
        if not h.get('sequence'): unknown.append('no_executable_sequence')
        benefits = []; before = _ledger(initial); after = _ledger(stock)
        if not problems and not replay_failed and not (set(nodes)-set(used)):
            for key, amount in sorted(after.items()):
                gain = amount-before[key]
                resource, zone, owner, types, restrictions = key
                kind = None
                if resource in ('card', 'pokemon_card', 'energy_card') and zone == 'hand' and owner == 'controller':
                    kind = 'net_resource_access'
                if resource == 'damage_counter' and owner == 'opponent': kind = 'net_opponent_damage_counters'
                # Attached zones are NOT unified: board binding still unknown.
                if resource == 'energy_card' and zone.startswith('attached') and owner == 'controller':
                    total_gain = sum(n for k,n in after.items() if k[0] == resource and k[1].startswith('attached') and k[2:] == key[2:]) - sum(n for k,n in before.items() if k[0] == resource and k[1].startswith('attached') and k[2:] == key[2:])
                    if total_gain > 0: kind = 'net_attachment_potential'
                    gain = min(gain, total_gain)
                if kind and gain > 0:
                    benefits.append(dict(id='benefit-' + str(len(benefits)+1), kind=kind, resource=resource,
                                         zone=zone, owner=owner, types=list(types), restrictions=list(restrictions),
                                         quantity=gain, confidence='conditional_resource_ledger',
                                         evidence=sorted(used)))
            # Removal of damage is distinct from damage-counter transfer; no
            # implicit conversion, KO threshold or additional damage is inferred.
            for key, amount in sorted(before.items()):
                if key[0] == 'damage' and key[2] == 'controller' and amount > after[key]:
                    benefits.append(dict(id='benefit-' + str(len(benefits)+1), kind='own_damage_removed',
                                         resource=key[0],zone=key[1],owner=key[2],types=list(key[3]),
                                         restrictions=list(key[4]),quantity=amount-after[key],
                                         confidence='conditional_resource_ledger',evidence=sorted(used)))
        damage = [dict(effect_id=eid, printed_damage=entry[4].printed_damage.value,
                       status='printed_base_only_not_actual_damage_or_KO') for eid,entry in nodes.items()
                  if entry[4].printed_damage.state == 'value']
        package = printings | set(support)
        if set(support) - set(self.facts):
            raise ValueError('Explicit support printings require source-verified metadata')
        metadata_missing = sorted(p for p in package if p not in self.facts)
        evolution = []
        for printing in sorted(package):
            fact = self.facts.get(printing)
            if not fact: continue
            if fact.get('category') == 'Trainer' and not fact.get('trainerType'):
                metadata_missing.append(printing + ':trainer_type')
            predecessor = fact.get('evolveFrom')
            if fact.get('stage') not in (None, 'Basic') and not predecessor:
                metadata_missing.append(printing + ':evolution_predecessor')
            if predecessor:
                matches = sorted(p for p in package if self.facts.get(p, {}).get('name') == predecessor)
                evolution.append(dict(printing=printing, predecessor=predecessor, supplied=matches,
                                      status='named_predecessor_supplied_timing_unverified' if matches else 'support_not_supplied_or_alternative_required'))
        package_complete = not metadata_missing and all(e['supplied'] for e in evolution)
        support_actions = sum(n for eid,n in used.items() if self.facts.get(nodes[eid][3].printing, {}).get('trainerType') == 'Supporter')
        attachments = sum(n*sum(o.action in ('attach_energy', 'search_and_attach_energy') for o in nodes[eid][4].operations) for eid,n in used.items())
        costs = dict(distinct_engine_printings=len(printings), declared_package_printings=len(package),
                     minimum_one_copy_slots=len(package) if package_complete else None,
                     actions=sum(used.values()), supporter_activations=support_actions if not metadata_missing else None,
                     effect_attachments=attachments, evolution=evolution, missing_metadata=metadata_missing,
                     package_complete=package_complete, starting_resources=deepcopy(h.get('starting_resources', [])),
                     activation_costs=[dict(effect_id=eid,operation=asdict(o),activations=used[eid])
                                       for eid,e in nodes.items() for o in e[4].operations if o.role=='activation_cost'],
                     net_resource_spend=[dict(resource=k[0],zone=k[1],owner=k[2],types=list(k[3]),
                                              restrictions=list(k[4]),quantity=n-after[k])
                                         for k,n in sorted(before.items()) if n>after[k]],
                     attack_energy_requirements=[dict(effect_id=eid, requirements=asdict(entry[4])['attack_energy_requirements'])
                                                 for eid,entry in nodes.items() if entry[4].attack_energy_requirements],
                     setup_turns=None, bench_occupancy=None, manual_attachments=None,
                     unknowns=['Copy counts, search access, prize exposure, disruption, board occupancy and competing deck functions require deck/state evidence.'])
        restored = _signature(initial) == _signature(stock)
        all_repeat = bool(used) and all(any(u.scope == 'repeatable_explicit' for u in nodes[eid][4].usage_limits) for eid in used)
        engine = ('incomplete' if set(nodes)-set(used) or problems or replay_failed else
                  'conditional_repeatable_resource_cycle' if restored and all_repeat else
                  'one_supported_sequence_with_finite_inputs')
        status = 'contradicted' if problems else 'conditional_or_unresolved' if unknown else 'supported_resource_sequence'
        return dict(id=h['id'], intent_alignment='aligned' if aligned else 'outside_objective',
                    eligibility='standard_playable' if nodes and all(e[1]==1 for e in nodes.values()) else 'research_only',
                    objective=deepcopy(h.get('objective')), mechanical_status=status,
                    confidence=dict(problems=sorted(set(problems)), unresolved=sorted(set(unknown)),
                                    competitive_evidence='not_measured'), benefits=benefits,
                    dimensions=dict(direct_synergy=dict(links=links, scope='Typed resource edges; board legality not proven'),
                                    engine_synergy=dict(sequence_kind=engine, state_restored=restored,
                                                        useful_observed_net_gain=bool(benefits), benefit_ids=[b['id'] for b in benefits]),
                                    conditional_synergy=conditions,
                                    strategic_synergy=dict(benefit_ids=[b['id'] for b in benefits], printed_damage=damage,
                                                          unsupported=['KO thresholds', 'Prize mapping', 'win rate', 'matchup advantage']),
                                    consistency=dict(qualitative='setup_requirements_only',
                                                     package_evidence_path='dimensions.opportunity_cost',
                                                     factors=['Required pieces and starting resources', 'Evolution support',
                                                              'Draw/recovery links in direct_synergy',
                                                              'Search access, redundancy, prizes and disruption unmeasured'],
                                                     numerical_setup_odds=None, evidence='No deck-count or draw simulation provided'),
                                    opportunity_cost=costs),
                    comparison_signature=dict(objective=h.get('objective'), starting=starting,
                                              conditions=conditions,
                                              unresolved=sorted(set(s.split(':')[0] for s in unknown)),
                                              nonledger_effects=[dict(damage=e[4].printed_damage.value,
                                                  actions=[o.action for o in e[4].operations if o.board_changes],
                                                  rules=self.rules.get(e[3].printing, []))
                                                  for e in nodes.values() if e[4].printed_damage.state=='value'
                                                  or any(o.board_changes for o in e[4].operations)]),
                    inherited_flow_status=h.get('flow_status'))

    @staticmethod
    def _compare(a, b, approach):
        result = dict(left=a['id'], right=b['id'], relation='retain_tradeoff_or_unresolved', reasons=[])
        if a['intent_alignment'] != 'aligned' or b['intent_alignment'] != 'aligned':
            result.update(relation='outside_objective', reasons=['Mandatory core/objective differs']); return result
        if a['mechanical_status'] == 'contradicted' or b['mechanical_status'] == 'contradicted':
            result.update(relation='unsupported_claim', reasons=['Contradicted evidence is not comparable']); return result
        if a['eligibility'] != b['eligibility']:
            result.update(relation='different_format_eligibility',reasons=['Research evidence cannot replace a Standard-playable recommendation']); return result
        if digest(a['objective']) != digest(b['objective']):
            result['relation'] = 'different_objectives'; return result
        if approach == 'dimensional':
            result['relation'] = 'descriptive_only'; return result
        if approach == 'strict_gate' and any(x['mechanical_status'] != 'supported_resource_sequence' for x in (a,b)):
            result['relation'] = 'interpretation_gate'; return result
        ca = a['dimensions']['opportunity_cost']; cb = b['dimensions']['opportunity_cost']
        result['known_cost_differences'] = {k:dict(left=ca[k],right=cb[k]) for k in ('declared_package_printings','actions','effect_attachments','supporter_activations') if ca[k] != cb[k]}
        if digest(a['comparison_signature']) != digest(b['comparison_signature']) or not all(c['package_complete'] for c in (ca,cb)):
            result['reasons'].append('Different assumptions or incomplete package prevent dominance'); return result
        def benefit_map(x):
            return {(b['kind'], b['resource'], b['zone'], b['owner'], tuple(b['types']),tuple(b['restrictions'])):b['quantity'] for b in x['benefits']}
        va,vb = benefit_map(a),benefit_map(b)
        def dominates(x,y,cx,cy):
            keys=set(x)|set(y)
            costs=('minimum_one_copy_slots','actions','effect_attachments','supporter_activations')
            # Only compare supported net resource benefit, never printed damage.
            return bool(keys) and all(x.get(k,0)>=y.get(k,0) for k in keys) and all(cx[k]<=cy[k] for k in costs) and (any(x.get(k,0)>y.get(k,0) for k in keys) or any(cx[k]<cy[k] for k in costs))
        if dominates(va,vb,ca,cb) or dominates(vb,va,cb,ca):
            winner,loser=(a,b) if dominates(va,vb,ca,cb) else (b,a)
            result.update(relation='known_resource_efficiency', preferred=winner['id'], dominated=loser['id'],
                          reasons=['Same stated assumptions; no worse measured net benefits and package/action costs. Full-game dominance is not claimed.'])
        return result


def evaluation_packet(result, *, existing_input_bytes=0, workload="deep"):
    """All-or-refuse export: no truncation of intent, candidates or source text."""
    if type(existing_input_bytes) is not int or existing_input_bytes < 0:
        raise ValueError('Existing input size must be nonnegative bytes')
    size = byte_size(result)
    from .agent_capacity import capacity
    profile=capacity(workload)
    if size > profile.context_bytes or size + existing_input_bytes > profile.input_bytes:
        raise ValueError('Required evaluation evidence exceeds context budget')
    return deepcopy(result)
