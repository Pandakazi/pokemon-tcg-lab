"""Conservative, source-anchored semantics layered on mechanics_discovery.Effect.

No rules execution, cross-card matching, ranking, providers or persistence. An
operation describes a possible printed effect, never proof its guard is satisfied.
Unknown clauses and scope remain explicit rather than guessed from shared words.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, replace
import json
import re
from .mechanics_discovery import Span, digest

VERSION='pokelab-mechanical-interpretation-v1'
MAX_INTERPRET_CHARS=16000
ENERGY_TYPES=dict(G='Grass',R='Fire',W='Water',L='Lightning',P='Psychic',F='Fighting',D='Darkness',M='Metal',C='Colorless',N='Dragon',Y='Fairy')


@dataclass(frozen=True)
class Observed:
    state: str  # missing, empty, null, invalid, value, unknown
    value: object = None
    source_field: str = ''


@dataclass(frozen=True)
class Quantity:
    mode: str = 'unknown'  # exact, up_to, all, each, expression, unknown
    value: int | None = None
    raw: str | None = None


@dataclass(frozen=True)
class Target:
    entity: str
    owner: str = 'unknown'
    zone: str = 'unknown'
    selector: str = 'unknown'
    quantity: Quantity = Quantity()
    restrictions: tuple[str,...] = ()
    selection_basis: str = 'not_resolved'
    types: tuple[str,...] | None = None


@dataclass(frozen=True)
class Flow:
    resource: str
    quantity: Quantity
    types: tuple[str,...] | None
    zone: str
    owner: str
    restrictions: tuple[str,...] = ()
    quantity_scope: str = 'total'


@dataclass(frozen=True)
class Requirement:
    kind: str
    text: str
    evidence: Span
    scope: str
    status: str = 'unresolved'
    resource: str | None = None
    types: tuple[str,...] | None = None
    quantity: Quantity = Quantity()
    source_zone: str = 'unknown'
    destination_zone: str = 'unknown'


@dataclass(frozen=True)
class Usage:
    maximum: int | None
    window: str
    scope: str
    evidence: Span


@dataclass(frozen=True)
class Dependency:
    kind: str
    resource: str
    types: tuple[str,...] | None
    source_zone: str
    destination_zone: str
    status: str = 'potential_not_satisfied'
    quantity: Quantity = Quantity()


@dataclass(frozen=True)
class Operation:
    action: str
    evidence: Span
    actor: str
    consumed: tuple[Flow,...] = ()
    produced: tuple[Flow,...] = ()
    targets: tuple[Target,...] = ()
    role: str = 'effect'
    optionality: str = 'mandatory'
    requirements: tuple[Requirement,...] = ()
    board_changes: tuple[str,...] = ()
    dependencies: tuple[Dependency,...] = ()
    status: str = 'supported'
    uncertainties: tuple[str,...] = ()
    depends_on: tuple[int,...] = ()


@dataclass(frozen=True)
class Interpretation:
    version: str
    effect_id: str
    printing: str
    functional_identity: str
    source_url: str
    source_card_hash: str
    checked_at: str
    source_verification: str
    raw_text: str | None
    structured_json: str
    effect_field: Observed
    attack_cost: Observed
    printed_damage: Observed
    evolution_predecessor: Observed
    attack_energy_requirements: tuple[tuple[str,int],...]
    operations: tuple[Operation,...]
    requirements: tuple[Requirement,...]
    usage_limits: tuple[Usage,...]
    unresolved_spans: tuple[Span,...]
    uncertainties: tuple[str,...]
    status: str


@dataclass(frozen=True)
class Verification:
    status: str  # supported, contradicted, unresolved
    path: str
    supplied: object
    observed: object
    reason: str
    evidence: Span | None = None
    requirements: tuple[Requirement,...] = ()
    activation_costs: tuple[Operation,...] = ()
    source_effect_id: str = ''
    source_card_hash: str = ''


def verify_claim(interpretation,path,value):
    """Verify one typed leaf, never an unconditional execution or synergy claim.

    Branch/activation requirements accompany successful comparisons. This does
    not parse model prose, execute a game, or conclude that requirements are met.
    """
    def result(status,observed,reason,evidence=None,requirements=()):
        costs=()
        if path.startswith('operations.'):
            try:costs=tuple(interpretation.operations[i] for i in interpretation.operations[int(path.split('.')[1])].depends_on)
            except (ValueError,IndexError):pass
        return Verification(status,path,deepcopy(value),deepcopy(observed),reason,evidence,requirements,costs,
            interpretation.effect_id,interpretation.source_card_hash)
    if interpretation.source_verification!='card_hash_and_component':
        return result('unresolved',None,'source_card_not_reverified')
    parts=path.split('.')
    allowed=('operations','attack_cost','printed_damage','evolution_predecessor','attack_energy_requirements','usage_limits','requirements')
    if parts[0] not in allowed or any(p.startswith('_') for p in parts):return result('unresolved',None,'unsupported_claim_path')
    root=getattr(interpretation,parts[0]);evidence=None;conditions=()
    if isinstance(root,Observed) and root.state not in ('value','empty') and parts[-1]!='state':
        return result('unresolved',None,'source_field_not_usable')
    if parts[0]=='attack_energy_requirements' and interpretation.attack_cost.state not in ('value','empty'):
        return result('unresolved',None,'attack_cost_not_supplied')
    if parts[0]=='attack_energy_requirements' and any(t not in ENERGY_TYPES.values() for t,n in interpretation.attack_energy_requirements):
        return result('unresolved',None,'attack_energy_type_unresolved')
    if parts[0]=='usage_limits' and not root:return result('unresolved',None,'no_printed_limit_is_not_unlimited')
    if parts[0]=='printed_damage' and parts[-1]=='value' and type(interpretation.printed_damage.value) is not int:
        return result('unresolved',interpretation.printed_damage.value,'damage_expression_not_evaluated')
    try:
        actual=interpretation
        for part in parts:actual=actual[int(part)] if isinstance(actual,(tuple,list)) else getattr(actual,part)
        if parts[0]=='operations':
            operation=interpretation.operations[int(parts[1])];evidence=operation.evidence;conditions=operation.requirements
    except (AttributeError,IndexError,ValueError,TypeError):return result('unresolved',None,'claim_field_not_represented')
    if actual is None or isinstance(actual,str) and actual in ('unknown','unresolved','unresolved_reference'):
        return result('unresolved',actual,'field_unresolved',evidence,conditions)
    if isinstance(actual,(tuple,list)) and any(isinstance(v,str) and v.startswith('unknown:') for v in actual):
        return result('unresolved',actual,'energy_symbol_unresolved',evidence,conditions)
    try:
        # JSON-equivalent tuples/lists are the same wire-level field value.
        same=json.dumps(actual,sort_keys=True)==json.dumps(value,sort_keys=True)
    except (TypeError,ValueError):return result('unresolved',None,'leaf_field_required')
    return result('supported' if same else 'contradicted',actual,'field_comparison_only_not_game_execution',evidence,conditions)


def observed(data,key):
    if key not in data:return Observed('missing',source_field=key)
    value=data[key]
    if value is None:return Observed('null',source_field=key)
    if value=='' or value==[]:return Observed('empty',value,key)
    return Observed('value',deepcopy(value),key)


def quantity(raw):
    if raw is None:return Quantity()
    q=raw.casefold().strip()
    if q in ('a','an','1'):return Quantity('exact',1,raw)
    if q.isdigit():return Quantity('exact',int(q),raw)
    match=re.fullmatch(r'up to (\d+)',q)
    if match:return Quantity('up_to',int(match[1]),raw)
    if q=='all':return Quantity('all',None,raw)
    if q=='each':return Quantity('each',None,raw)
    return Quantity('expression',None,raw)


def energy_types(text):
    symbols=re.findall(r'\{([A-Za-z])\}',text)
    if symbols:return tuple(dict.fromkeys(ENERGY_TYPES.get(s.upper(),'unknown:'+s) for s in symbols))
    names=[name for name in ENERGY_TYPES.values() if re.search(r'\b'+name+r'\b',text,re.I)]
    return tuple(names) if names else None


def target(text,actor,category):
    original=text
    choice=re.search(r" of (your opponent's|your) choice$",text,re.I)
    if choice:text=text[:choice.start()]
    grammar=(r"(?:this pokémon|that pokémon|the pokémon this card is attached to|"
        r"(?:(?:up to )?\d+|each|all) (?:of )?(?:your opponent's|your|their own|their) "
        r"(?:benched |active )?(?:\{[a-z]\} )?(?:[\w'-]+(?:'s)? )?pokémon(?: ex)?)")
    if not re.fullmatch(grammar,text,re.I):return Target('unknown',restrictions=(original,))
    low=text.casefold();owner='opponent' if "opponent's" in low or 'their own' in low and actor=='opponent' else 'controller' if re.search(r'\byour\b',low) else 'current_player' if re.search(r'\btheir\b',low) and actor=='current_player' else 'unknown'
    if 'this pokémon' in low and category=='Pokemon':owner='controller'
    zone='bench' if 'benched' in low else 'active' if 'active' in low else 'in_play' if 'pokémon' in low else 'unknown'
    if 'this pokémon' in low:zone='this_pokemon'
    if 'this card is attached to' in low:zone='attached_carrier'
    if 'that pokémon' in low:zone='unresolved_reference'
    singular='this pokémon' in low or 'the pokémon this card' in low
    q=re.search(r'\b(up to \d+|\d+|each|all)\b',low)
    selector='none' if singular or q and q.group() in ('all','each') else actor if actor!='unknown' else 'unknown'
    if choice:selector='opponent' if 'opponent' in choice[1].casefold() else 'controller'
    return Target('pokemon' if 'pokémon' in low else 'unknown',owner,zone,selector,quantity(q.group() if q else '1' if singular else None),
        (original,), 'explicit_choice_clause' if choice else 'fixed_reference' if singular else 'explicit_opponent_subject' if actor=='opponent' else 'imperative_controller' if actor=='controller' else 'printed_player_scope' if actor=='current_player' else 'not_resolved',energy_types(text))


def _operation(text,evidence,category,actor='controller',requirements=()):
    """Only full clause grammars assert flows. Unknown syntax returns None."""
    text=text.strip().rstrip('.').strip();low=text.casefold();option='mandatory'
    if re.search(r'\bfor each\b',text,re.I):return None  # scaling is not a fixed quantity
    if re.search(r'\band (?:draw|discard|place|move|heal|put|shuffle)\b',text,re.I):return None
    activation=re.fullmatch(r'You can use this card only if you (discard .+ from your hand)',text,re.I)
    if activation:
        result=_operation(activation[1],evidence,category,actor,requirements)
        return replace(result,role='activation_cost') if result else None
    prefixes=[('your opponent may ','opponent'),('your opponent ','opponent'),('that player may ','current_player'),('that player ','current_player'),('you may ','controller'),('you ','controller')]
    if actor=='current_player':prefixes.insert(0,('they may ','current_player'))
    for prefix,who in prefixes:
        if low.startswith(prefix):
            if 'may' in prefix:option='may'
            actor=who;text=text[len(prefix):];low=text.casefold();break
    kwargs=dict(evidence=evidence,actor=actor,optionality=option,requirements=requirements)
    def op(action,**fields):return Operation(action,**kwargs,**fields)
    flags=tuple(f for f in ('Basic','Special','other') if re.search(r'\b'+f+r'\b',text,re.I))
    qpat=r'(up to \d+|\d+|a|an|all|any number of)'
    # Prohibitions must never become positive resource operations.
    m=re.fullmatch(r"(?:do not|don't|cannot|can't) (attach|move|heal|discard|draw|evolve|retreat)(.*)",low)
    if m:return op('restrict',board_changes=(m[1]+'_disallowed',),status='partial',uncertainties=('restriction_scope_requires_interpretation',))
    m=re.fullmatch(r"this pokémon (?:can't|cannot) (retreat|attack|evolve)",low)
    if m:return op('restrict',targets=(target('this Pokémon',actor,category),),board_changes=(m[1]+'_disallowed',))
    m=re.fullmatch(r'draw (\d+) cards?',low)
    if m:return op('draw',consumed=(Flow('card',quantity(m[1]),None,'deck',actor),),produced=(Flow('card',quantity(m[1]),None,'hand',actor),))
    m=re.fullmatch(r'move '+qpat+r' damage counters? from (.+) to (.+)',text,re.I)
    if m:
        source=target(m[2],actor,category);dest=target(m[3],actor,category);q=quantity(m[1])
        scope='per_source' if source.quantity.mode in ('each','all') else 'total'
        return op('move_damage_counters',consumed=(Flow('damage_counter',q,None,source.zone,source.owner,quantity_scope=scope),),produced=(Flow('damage_counter',q,None,dest.zone,dest.owner,quantity_scope=scope),),targets=(source,dest),board_changes=('transfer_existing_damage_counters',))
    m=re.fullmatch(r'(?:put|place) '+qpat+r' damage counters? on (.+)',text,re.I)
    if m:
        dest=target(m[2],actor,category)
        return op('place_damage_counters',produced=(Flow('damage_counter',quantity(m[1]),None,dest.zone,dest.owner,quantity_scope='per_target' if dest.quantity.mode in ('each','all') else 'total'),),targets=(dest,),board_changes=('create_damage_counters',))
    m=re.fullmatch(r'heal (\d+) damage from (.+)',text,re.I)
    if m:
        dest=target(m[2],actor,category)
        return op('heal_damage',consumed=(Flow('damage',quantity(m[1]),None,dest.zone,dest.owner,quantity_scope='per_target' if dest.quantity.mode in ('each','all') else 'total'),),targets=(dest,),board_changes=('remove_damage_without_transfer',))
    m=re.fullmatch(r'(?:put|return) '+qpat+r' (.*?energy(?: cards?)?) attached to this pokémon (?:into|to) your hand',text,re.I)
    if m:
        q=quantity(m[1]);types=energy_types(m[2]);source='attached_to_this_pokemon'
        return op('return_energy_to_hand',consumed=(Flow('energy_card',q,types,source,'controller',flags),),produced=(Flow('energy_card',q,types,'hand','controller',flags),),dependencies=(Dependency('potential_reattachment','energy_card',types,'hand','attached_pokemon',quantity=q),))
    m=re.fullmatch(r'attach '+qpat+r' (.*?energy(?: cards?)?) from your (hand|discard pile) to (.+)',text,re.I)
    if m:
        q=quantity(m[1]);types=energy_types(m[2]);dest=target(m[4],actor,category);zone=m[3].casefold().replace(' ','_')
        return op('attach_energy',consumed=(Flow('energy_card',q,types,zone,'controller',flags),),produced=(Flow('energy_card',q,types,'attached_pokemon',dest.owner,flags),),targets=(dest,),dependencies=(Dependency('requires_available_energy_cards','energy_card',types,zone,'attached_pokemon',quantity=q),))
    m=re.fullmatch(r'search your deck for '+qpat+r' (.*?energy(?: cards?)?) and attach them to (.+)',text,re.I)
    if m:
        q=quantity(m[1]);types=energy_types(m[2]);dest=target(m[3],actor,category)
        return op('search_and_attach_energy',consumed=(Flow('energy_card',q,types,'deck','controller',flags),),produced=(Flow('energy_card',q,types,'attached_pokemon',dest.owner,flags),),targets=(dest,),dependencies=(Dependency('requires_available_energy_cards','energy_card',types,'deck','attached_pokemon',quantity=q),))
    m=re.fullmatch(r'(?:put|shuffle) '+qpat+r' (.+?)(?: cards?)? from (your|their) (discard pile|hand) (?:into|to|on top of) (your|their) (hand|deck)',text,re.I)
    if m:
        obj=m[2];kind='energy_card' if 'energy' in obj.casefold() else 'pokemon_card' if 'pokémon' in obj.casefold() else 'card' if obj.casefold() in ('card','cards') else None
        if kind:
            q=quantity(m[1]);types=energy_types(obj) if kind=='energy_card' else None;src=m[4].casefold().replace(' ','_');dst=m[6].casefold()
            source_owner='controller' if m[3].casefold()=='your' else 'current_player' if actor=='current_player' else 'unknown'
            dest_owner='controller' if m[5].casefold()=='your' else 'current_player' if actor=='current_player' else 'unknown'
            if 'on top of' in low:dst='deck_top'
            return op('recover_cards' if src=='discard_pile' else 'move_cards',consumed=(Flow(kind,q,types,src,source_owner,flags),),produced=(Flow(kind,q,types,dst,dest_owner,flags),))
    m=re.fullmatch(r'discard the top (\d+) cards? of (your|your opponent\'s) deck',text,re.I)
    if m:
        owner='opponent' if 'opponent' in m[2].casefold() else 'controller';q=quantity(m[1])
        return op('mill',consumed=(Flow('card',q,None,'deck_top',owner),),produced=(Flow('card',q,None,'discard_pile',owner),))
    m=re.fullmatch(r'discard '+qpat+r' (.+?) from your hand(?: in order to use this ability)?',text,re.I)
    if m:
        kind='energy_card' if 'energy' in m[2].casefold() else 'card' if re.search(r'\bcards?\b',m[2],re.I) else None
        if kind:
            q=quantity(m[1]);types=energy_types(m[2]) if kind=='energy_card' else None;cost='in order to use this ability' in low
            return op('discard',consumed=(Flow(kind,q,types,'hand','controller',flags),),produced=(Flow(kind,q,types,'discard_pile','controller',flags),),role='activation_cost' if cost else 'effect')
    m=re.fullmatch(r'(?:this card|it) provides (?:every type of energy but provides only (\d+) energy at a time|(\{[A-Za-z]\}) energy)',text,re.I)
    if m:
        types=('every_type',) if m[1] else energy_types(m[2]);q=quantity(m[1] or '1')
        return op('provide_energy',produced=(Flow('energy_unit',q,types,'attached_pokemon','unknown'),),targets=(Target('pokemon',zone='attached_carrier',selector='none'),),board_changes=('continuous_energy_provision',))
    m=re.fullmatch(r"(?:choose|chooses) (\d+) of (your opponent's|your|their own) (benched |active )?pokémon",text,re.I)
    if m:return op('choose_target',targets=(target(m[1]+' of '+m[2]+' '+(m[3] or '')+'Pokémon',actor,category),))
    m=re.fullmatch(r'the pokémon this card is attached to gets ([+-]\d+) hp',text,re.I)
    if m:return op('modify_hp',targets=(target('the Pokémon this card is attached to',actor,category),),board_changes=('hp_modifier:'+m[1],))
    if re.fullmatch(r"(?:your|that player'?s) turn ends",low):return op('end_turn',board_changes=('end_current_turn',))
    if re.fullmatch(r'(?:shuffle|shuffles) (?:your|their) deck',low):return op('shuffle_deck',board_changes=('shuffle_deck',))
    if re.fullmatch(r'use this ability',low):return op('activate_ability')
    if re.fullmatch(r"\{[a-z]\} pokémon in play \(both yours and your opponent's\) have no abilities",low):
        return op('disable_abilities',targets=(Target('pokemon','both_players','in_play','none',Quantity('all'),(text,),'explicit_both_players',energy_types(text)),),board_changes=('abilities_disabled',))
    return None


def interpret(effect, *, source_card=None):
    """Interpret one existing Effect; optional matching raw card supplies metadata."""
    data=json.loads(effect.structured_json)
    if not isinstance(data,dict):data={}
    expected_raw=data.get('effect') if isinstance(data.get('effect'),str) else None
    if effect.raw_text!=expected_raw:raise ValueError('Effect text does not match structured source')
    if source_card is not None and (source_card.get('id')!=effect.printing or digest(source_card)!=effect.source_card_hash):
        raise ValueError('Source card does not match effect provenance')
    if source_card is not None:
        from .mechanics_discovery import components,canonical
        if not any(kind==effect.component and index==effect.component_index and canonical(item)==effect.structured_json
                   for kind,index,item in components(source_card)):
            raise ValueError('Component does not match source card')
    raw=effect.raw_text;operations=[];requirements=[];usage=[];unresolved=[];issues=list(effect.source_issues)
    component_guards=[];activation_costs=[]
    cost=observed(data,'cost');damage=observed(data,'damage');field=observed(data,'effect')
    if effect.component!='attack':cost=Observed('unknown',source_field='cost')
    elif cost.state in ('value','empty') and (not isinstance(cost.value,list) or any(not isinstance(v,str) for v in cost.value)):
        cost=Observed('invalid',cost.value,'cost');issues.append('attack_cost_invalid')
    if effect.component=='attack' and cost.state in ('missing','null','invalid'):issues.append('attack_cost_unresolved')
    if source_card is not None and effect.component in ('trainer_effect','energy_effect'):
        field=observed(source_card,'effect')
    if field.state in ('value','empty') and not isinstance(field.value,str):field=Observed('invalid',field.value,'effect')
    if damage.state=='value' and (type(damage.value) not in (int,str) or type(damage.value) is int and damage.value<0):
        damage=Observed('invalid',damage.value,'damage');issues.append('printed_damage_invalid')
    predecessor=observed(source_card,'evolveFrom') if source_card is not None else Observed('unknown',source_field='evolveFrom')
    if predecessor.state=='value' and not isinstance(predecessor.value,str):
        predecessor=Observed('invalid',predecessor.value,'evolveFrom');issues.append('evolution_metadata_invalid')
    if predecessor.state=='value':
        requirements.append(Requirement('evolution_predecessor',str(predecessor.value),Span(0,0,''),'source_field:evolveFrom','supported'))
    elif source_card is not None and source_card.get('stage') in ('Stage1','Stage2'):
        issues.append('evolution_predecessor_unresolved')
    parse_text=raw
    if raw is not None and len(raw)>MAX_INTERPRET_CHARS:
        unresolved.append(Span(0,len(raw),raw));issues.append('interpretation_text_limit');parse_text=''
    if parse_text is not None:
        # Work on original text, retaining exact offsets, case and punctuation.
        for match in re.finditer(r'[^.!?]+(?:[.!?](?=\s|$)|$)',parse_text):
            a,b=match.span();a+=len(raw[a:b])-len(raw[a:b].lstrip());b-=len(raw[a:b])-len(raw[a:b].rstrip())
            if a>=b:continue
            evidence=Span(a,b,raw[a:b]);text=evidence.text.rstrip('.').strip();local=[];metadata=False
            limit=re.match(r'Once during (your turn|each player\'s turn),\s*',text,re.I)
            if limit:
                window='each_players_turn' if 'each' in limit[1].casefold() else 'controller_turn'
                usage.append(Usage(1,window,'component',Span(a,a+limit.end(),raw[a:a+limit.end()])))
                text=text[limit.end():];metadata=True
            repeat=re.match(r'As often as you like during your turn,\s*',text,re.I)
            if repeat:
                usage.append(Usage(None,'controller_turn','repeatable_explicit',Span(a,a+repeat.end(),raw[a:a+repeat.end()])))
                text=text[repeat.end():];metadata=True
            guard=re.match(r'(If .+?|When .+?|Whenever .+?|As long as .+?),\s*',text,re.I)
            if guard:
                g=guard[1];kind='trigger' if g.casefold().startswith(('when ','whenever ')) else 'ongoing_condition' if g.casefold().startswith('as long as') else 'prerequisite'
                supported=False
                if re.fullmatch(r'If this Pokémon is in the Active Spot',g,re.I):kind='active_position_required';supported=True
                if re.fullmatch(r'When you play this Pokémon from your hand onto your Bench',g,re.I):kind='played_from_hand_to_bench';supported=True
                if re.fullmatch(r'When you play this Pokémon from your hand to evolve 1 of your Pokémon during your turn',g,re.I):kind='played_from_hand_to_evolve';supported=True
                start=raw.find(g,a,b);condition=Requirement(kind,g,Span(start,start+len(g),g),'clause','supported' if supported else 'unresolved')
                attached=re.fullmatch(r'If this Pokémon has any ((?:\{[a-z]\}\s*)+)Energy attached',g,re.I)
                if attached:
                    condition=replace(condition,kind='requires_attached_energy',status='supported',resource='energy_card',
                        types=energy_types(attached[1]),quantity=Quantity('at_least',1,'any'),source_zone='attached_to_this_pokemon')
                if re.fullmatch(r'When you attach this card from your hand to a Pokémon',g,re.I):
                    condition=replace(condition,kind='attached_from_hand_trigger',status='supported',resource='energy_card' if effect.category=='Energy' else 'card',
                        quantity=Quantity('exact',1,'this card'),source_zone='hand',destination_zone='attached_pokemon')
                local.append(condition);requirements.append(condition);text=text[guard.end():];metadata=True
            if re.fullmatch(r"This effect of .+ can't be applied more than once per game",text,re.I):
                usage.append(Usage(1,'game','named_effect',evidence));continue
            named=re.fullmatch(r"You can't use more than (\d+) (.+?) Abilit(?:y|ies) each turn",text,re.I)
            if named:
                usage.append(Usage(int(named[1]),'controller_turn','shared_name:'+named[2],evidence));continue
            if text.casefold().startswith('then, '):text=text[6:]
            elif text.casefold().startswith('then '):text=text[5:]
            operation=_operation(text,evidence,effect.category,actor='current_player' if limit and 'each' in limit[1].casefold() else 'controller',requirements=tuple(local))
            if operation:
                if (operation.action=='activate_ability' or operation.role=='activation_cost' or
                    not operations and effect.component=='ability' and any(r.kind in ('played_from_hand_to_bench','played_from_hand_to_evolve') for r in local)):
                    component_guards=[replace(r,scope='component_activation') for r in local]
                    for r in local:
                        requirements[requirements.index(r)]=replace(r,scope='component_activation')
                    local=list(component_guards)
                inherited=tuple(dict.fromkeys([*component_guards,*local]))
                operation=replace(operation,requirements=inherited,depends_on=tuple(activation_costs) if operation.role!='activation_cost' else ())
                if inherited:operation=replace(operation,status='partial',uncertainties=operation.uncertainties+('condition_or_trigger_must_be_verified',))
                if operation.targets and any(t.zone=='unresolved_reference' or t.entity=='unknown' for t in operation.targets):
                    operation=replace(operation,status='partial',uncertainties=operation.uncertainties+('target_reference_unresolved',))
                if any(t.startswith('unknown:') for item in (*operation.consumed,*operation.produced,*operation.targets) for t in (item.types or ())):
                    operation=replace(operation,status='partial',uncertainties=operation.uncertainties+('energy_symbol_unresolved',))
                if operation.role=='activation_cost':activation_costs.append(len(operations))
                operations.append(operation)
            else:
                unresolved.append(evidence)
    if raw is None:issues.append('effect_text_missing_or_invalid')
    if raw=='':issues.append('effect_text_explicitly_empty')
    if raw and re.search(r'your opponent chooses',raw,re.I):
        # A later selection clause may override a preceding imperative. Until
        # that cross-clause link is resolved, do not assert who chose its target.
        operations=[replace(o,targets=tuple(replace(t,selector='unknown',selection_basis='cross_clause_unresolved')
            if t.selector=='controller' and t.selection_basis=='imperative_controller' else t for t in o.targets),
            status='partial',uncertainties=o.uncertainties+('selection_scope_requires_resolution',))
            if o.action!='choose_target' and any(t.selection_basis=='imperative_controller' for t in o.targets) else o for o in operations]
    if any(r.status=='unresolved' for r in requirements):issues.append('condition_scope_or_truth_not_executed')
    if any(o.role=='activation_cost' for o in operations):issues.append('activation_cost_payment_not_executed')
    if sum(o.action=='provide_energy' for o in operations)>1:issues.append('alternative_energy_capacity_not_aggregated')
    if unresolved:issues.append('unparsed_clauses')
    if damage.state=='value' and not isinstance(damage.value,int):issues.append('printed_damage_expression_not_evaluated')
    costs=tuple(sorted(Counter(cost.value).items())) if cost.state=='value' and isinstance(cost.value,list) else ()
    if any(t not in ENERGY_TYPES.values() for t,n in costs):issues.append('attack_energy_type_unresolved')
    for symbol,count in costs:
        if symbol in ENERGY_TYPES.values():
            requirements.append(Requirement('attack_energy_prerequisite',symbol,Span(0,0,''),'source_field:cost','supported',
                'energy_unit',('any_energy_type',) if symbol=='Colorless' else (symbol,),Quantity('exact',count,str(count)),
                'attached_to_this_pokemon'))
    status='missing' if raw is None and not operations else 'unresolved' if raw and not operations else 'partial' if issues or any(o.status!='supported' for o in operations) else 'supported'
    return Interpretation(VERSION,effect.id,effect.printing,effect.functional_identity,effect.source_url,effect.source_card_hash,
        effect.checked_at,'card_hash_and_component' if source_card is not None else 'effect_record_only',raw,effect.structured_json,field,cost,damage,predecessor,costs,tuple(operations),tuple(requirements),tuple(usage),tuple(unresolved),tuple(dict.fromkeys(issues)),status)
