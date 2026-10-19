"""Local context projection only; saved artifacts and retrieval order never change."""
from copy import deepcopy
from .agent_research import canonical, ResearchUnavailable


class RequiredContextOverflow(ResearchUnavailable):
    def __init__(self, diagnostics):
        super().__init__('budget_exceeded')
        self.diagnostics = diagnostics


def size(value):
    return len(canonical(value).encode())


# These sentences repeat the hybrid contract verbatim in meaning. Keep the
# sandbox's unique ranking, evolution, evidence and cache guidance.
REPEATED_CONSTRUCTION_INSTRUCTIONS = (
    'Choose only supplied candidate_id values for generated_deck entries, with exact positive integer quantities.',
    'Do not reselect ambiguous cards by bare name.',
    'Names are optional but must match the selected candidate; printing is backend-derived.',
    'Total quantity must equal 60.',
    'Sum of quantities with ace_spec=true must be <=1.',
    'Group by copy_limit_name for the ordinary maximum of 4, except basic_energy=true.',
)
REPEATED_CUSTOM_GENERATION_INSTRUCTION = (
    'This is a CUSTOM Standard build, not an established tournament consensus. '
    'Preserve the requested legal core. Use the supplied candidate_id sandbox and construction constraints; '
    'label strategic choices as judgment. Do not claim a recent tournament shell or consensus without supplied evidence.'
)


def fit(envelope, limit):
    """Shed support, never task/identity/counts/constraints/pending proposals.

    All candidate identities remain available in the original retrieval order.
    All supplied candidates keep complete mechanics, even for follow-ups at
    the floor. Missing text must never be presented as a complete card context.
    Resolution/legality still reads the local database, not this projection.
    """
    e = deepcopy(envelope)
    before = size(e)
    e.pop('content_hash', None)
    e.pop('context_budget', None)
    steps = []
    fresh_custom = bool(e.get('new_build') and e.get('generation', {}).get('build_mode') == 'custom')
    mechanics_required = bool(e.get('candidate_sandbox'))
    # Include actual bounded accounting/hash overhead; do not refuse merely to
    # leave arbitrary headroom when the required packet still fits.
    def bounded():
        return dict(e, content_hash='0'*64, context_budget=dict(budget_bytes=limit,
            before_bytes=before, compacted_bytes=size(e), trims=steps))
    def over(): return size(bounded()) > limit
    def note(code):
        if code not in steps: steps.append(code)
    if over():
        # Tier 4: presentation provenance and repeated evidence IDs.
        seen = set(); evidence = []
        for item in e['evidence']:
            if item['id'] in seen: continue
            seen.add(item['id'])
            evidence.append({k:v for k,v in item.items() if k not in ('url','checked_at','references')})
        e['evidence'] = evidence
        note('deduplicate_provenance')
        if e.get('current_generated_deck'):
            e['artifacts'].pop('generated_deck', None)
            # The current exact artifact and pending proposal are explicit below;
            # this old raw proposal is a duplicate, not pending change authority.
            e['previous_proposal'] = None
            note('duplicate_generated_artifact')
    if over() and mechanics_required:
        # Tier 3: repeated baseline/card annotations; retain baseline quantities.
        sandbox = e.get('candidate_sandbox', {})
        c = sandbox.get('consensus')
        if c:
            sandbox['consensus'] = {k:v for k,v in c.items() if k in (
                'status','label','source','event_ids','sample_size','placement_band',
                'placement_weights','shape','energy','cards')}
            sandbox['consensus']['cards'] = [{k:r[k] for k in ('candidate_id','quantity') if k in r} for r in c.get('cards',[])]
        if mechanics_required:
            # Preserve ranking guidance and ALL mechanical/unknown fields, not
            # an allowlist that could silently omit complex card restrictions.
            sandbox['candidates'] = [{k:v for k,v in r.items() if k not in (
                'rarity','ranking_provenance','presentation_provenance')}
                for r in sandbox.get('candidates',[])]
            if 'instruction' in sandbox:
                instruction = sandbox['instruction']
                for sentence in REPEATED_CONSTRUCTION_INSTRUCTIONS:
                    instruction = instruction.replace(sentence, '')
                sandbox['instruction'] = ' '.join(instruction.split())
            selected_core = sandbox.get('core_resolution', {}).get('selected_core')
            if selected_core and all(e.get('selected_core', {}).get(k) == v for k,v in selected_core.items()):
                sandbox['core_resolution'].pop('selected_core')
            if fresh_custom and e.get('generation_instruction') == REPEATED_CUSTOM_GENERATION_INSTRUCTION:
                # The custom FINALIZE system contract already states the build
                # mode, core preservation, candidate usage and evidence policy.
                e.pop('generation_instruction', None)
        note('compact_candidate_support')
    if over():
        # Tier 3: selected card and active snapshot stay; other printed data is
        # already available through candidates/local fact review/on-demand proof.
        selected = (e.get('selected') or {}).get('printing')
        e['evidence'] = [r for r in e['evidence'] if not r.get('printing') or r['printing']==selected]
        note('optional_card_evidence')
    while over() and e['history']:
        e['history'] = e['history'][1:]
        note('older_conversation')
    if over():
        # Tier 2 is optional before refusing Tier 1. No complete proof graph is
        # mandatory for strategic judgment. Active/selected facts stay authority.
        e['evidence'] = [r for r in e['evidence'] if r['id']=='active-deck' or
            r.get('printing') and r['printing']==(e.get('selected') or {}).get('printing')]
        if e.get('generated_intent'):
            for k in ('consensus','competitive_prior','limitations'):
                e.get('candidate_sandbox',{}).pop(k,None)
        note('optional_competitive_support')
    if over():
        # Other historical artifacts are optional when a current deck is explicit;
        # pending proposal state is kept separately, including source ID/hash.
        if e.get('current_generated_deck'):e['artifacts'] = {}
        note('other_historical_artifacts')
    if over():
        raise RequiredContextOverflow(dict(condition='required_context_overflow',
            budget_bytes=limit, required_bytes=size(bounded()), provider_called=False))
    e['context_budget'] = dict(budget_bytes=limit, before_bytes=before,
        compacted_bytes=size(e), trims=steps)
    return e
