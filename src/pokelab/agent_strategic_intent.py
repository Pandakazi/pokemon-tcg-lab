"""Session-local user objectives and exact-card referents; no inferred mechanics."""
from copy import deepcopy
import json
import re
import sqlite3


def reference(question):
    return bool(re.search(r"\bthis exact\b|\bselected card\b|\b(?:this|that|the same) (?:type of )?(?:card|engine|mechanic|concept|strategy|loop)\b|\baround it\b|\bwith (?:it|that)\b|\b(?:build|make|create|construct|assemble|put together) (?:one|it|that)\b", question, re.I))


def capture(envelope, previous=None, answer=None):
    """Only accepted user requests and fresh local card facts supply a referent."""
    selected=envelope.get('selected')
    if envelope.get('primary_context')=='active_deck':return None
    if not selected:
        return None if envelope.get('new_build') else deepcopy(previous)
    card=next((e for e in envelope.get('evidence',[]) if e.get('printing')==selected['printing']),None)
    if not card:return None
    old=previous if previous and previous['printing']==selected['printing'] else {}
    if old.get('overflow') and not envelope.get('new_build'):return deepcopy(old)
    question=envelope.get('user_question',envelope['question'])
    requests=list(old.get('user_requests',[]))
    if question not in requests:requests.append(question)
    # Keep explicit user constraints independently of expendable discussion.
    constraints=list(old.get('explicit_constraints',[]))
    if re.search(r"\b(?:must|only|without|avoid|budget|do not|don't|no|keep|preserve)\b",question,re.I) and question not in constraints:constraints.append(question)
    # Accepted prose can locate a printed component, never establish its effect.
    discussed=list(old.get('discussed_components',[]))
    text=question+' '+ ' '.join(p.get('text','') for p in (answer or {}).get('paragraphs',[]) if isinstance(p,dict))
    for key in ('attacks','abilities'):
        for component in card.get('value',{}).get(key,[]):
            name=component.get('name')
            if name and re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',text,re.I) and name not in discussed:discussed.append(name)
    result=dict(printing=selected['printing'],variant=selected.get('variant'),name=card['title'],
                user_requests=requests[-6:],explicit_constraints=constraints,discussed_components=discussed)
    if len(json.dumps(result).encode())>12000:
        return dict(printing=selected['printing'],name=card['title'],overflow=True)
    return result


def bind(request,history,paths):
    """Bind a build referent before new-build isolation; never parse model prose."""
    from .agent_build_core import new_build
    from .agent_build_intent import command,current_command,generic
    from .agent_deck_proposals import lifecycle
    fresh=new_build(request.question)
    target=current_command(request.question) or request.question
    # Earlier explanatory sentences are context, not additional requested cores.
    # Preserve legacy novice introductions whose named target lives in a preface.
    operation=request if re.match(r'\s*I (?:like|love|want)\b',request.question,re.I) else request.model_copy(update={'question':command(request.question) or request.question})
    final_continuation=False
    if not fresh:
        retained=deepcopy(history.get('strategic_intent')) if lifecycle(request.question)=='FINALIZE' else None
        if retained:return request,None,retained,None
        final_continuation=(lifecycle(request.question)=='FINALIZE' and bool(history.get('discussion_subject') or request.printing) and not history.get('artifacts',{}).get('generated_deck'))
        if not final_continuation:return request,None,None,None
    prior=history.get('discussion_subject')
    # A successful unrelated named build becomes the current objective. Generic
    # follow-ups may continue that core, never an older card discussion.
    current_core=history.get('artifacts',{}).get('selected_core')
    if not prior and generic(request.question) and current_core:
        with sqlite3.connect(paths['cards'].resolve().as_uri()+'?mode=ro',uri=True) as db:
            row=db.execute('SELECT canonical_printing FROM gameplay_functions WHERE id=?',(current_core['candidate_id'],)).fetchone()
        if row:prior=dict(printing=current_core.get('printing_id') or row[0],name=current_core['canonical_name'],user_requests=[],explicit_constraints=[],discussed_components=[])
    referential=final_continuation or reference(target) or (generic(request.question) and bool(prior or history.get('strategic_intent')))
    if not prior and referential and history.get('strategic_intent'):
        stored=history['strategic_intent'];card=next(iter(stored.get('requested_cards',[])),None)
        if card:prior=dict(printing=card['printing_id'],name=card['name'],user_requests=stored.get('user_requests',[]),explicit_constraints=stored.get('explicit_constraints',[]),discussed_components=[c['name'] for c in stored.get('requested_mechanics',[])])
    if referential and prior and prior.get('overflow'):
        return request,None,None,'The retained requirements exceed this session’s intent budget. Start a new conversation and restate the card, engine, and constraints.'
    if referential and re.search(r'\bexpanded\b',request.question,re.I):
        return request,None,None,'Playable builds currently support Standard. I cannot carry an Expanded request into a Standard build.'
    printing=request.printing if request.primary_context!='active_deck' else None
    if not printing and referential and request.primary_context!='active_deck' and prior:printing=prior['printing']
    if not printing and not referential:
        # Exact printed component names can disambiguate a named build even
        # without an open Card Detail. This is lookup, not mechanic inference.
        with sqlite3.connect(paths['cards'].resolve().as_uri()+'?mode=ro',uri=True) as db:
            matches={}
            for raw_text,key in db.execute('SELECT c.raw,f.id FROM gameplay_functions f JOIN cards c ON c.id=f.canonical_printing WHERE f.standard=1'):
                card=json.loads(raw_text)
                if not re.search(r'(?<!\w)'+re.escape(card['name'])+r'(?!\w)',target,re.I):continue
                if any(c.get('name') and re.search(r'(?<!\w)'+re.escape(c['name'])+r'(?!\w)',target,re.I) for field in ('attacks','abilities') for c in card.get(field,[])):
                    matches[key]=card['id']
            if len(matches)==1:printing=next(iter(matches.values()))
            elif len(matches)>1:return request,None,None,'More than one printed card matches that mechanic. Select the exact card to build around.'
    if not printing:
        if referential and not history.get('artifacts',{}).get('selected_core') and not history.get('artifacts',{}).get('pending_build'):
            return request,None,None,'Which card or engine should I build around? Select its card or name the intended mechanic.'
        return operation,None,None,None
    with sqlite3.connect(paths['cards'].resolve().as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute('SELECT c.raw,p.functional_id FROM cards c LEFT JOIN gameplay_printings p ON p.printing_id=c.id WHERE c.id=?',(printing,)).fetchone()
    if not row:return request,None,None,'The referenced card is unavailable in the local catalog. Select the intended card again.'
    raw=json.loads(row[0])
    components=[dict(kind=kind,**c) for kind,key in [('attack','attacks'),('ability','abilities')] for c in raw.get(key,[]) if isinstance(c,dict)]
    named=[c for c in components if c.get('name') and re.search(r'(?<!\w)'+re.escape(c['name'])+r'(?!\w)',target,re.I)]
    # A named request binds the selected printing only when it also names one of
    # its printed components. A new unrelated species retains novice routing.
    if not referential and not (named and re.search(r'(?<!\w)'+re.escape(raw['name'])+r'(?!\w)',target,re.I)):
        return operation,None,None,None
    source=prior if referential and prior and prior['printing']==printing else {}
    user_requests=[*source.get('user_requests',[]),request.question]
    format_mentions=[m.group().casefold() for q in user_requests for m in re.finditer(r'\b(?:standard|expanded)\b',q,re.I)]
    if format_mentions and format_mentions[-1]=='expanded':
        return request,None,None,'Playable builds currently support Standard. I cannot carry the retained Expanded constraint into a Standard build.'
    requested=[c for c in components if c.get('name') and any(re.search(r'(?<!\w)'+re.escape(c['name'])+r'(?!\w)',q,re.I) for q in user_requests)]
    explicit_mechanics=bool(requested)
    if not requested and referential:requested=[c for c in components if c.get('name') in source.get('discussed_components',[])]
    constraints=list(dict.fromkeys([*source.get('explicit_constraints',[]),request.question]))
    intent=dict(version='pokelab-strategic-intent-v1',objective=request.question,format='standard',
        requested_cards=[dict(printing_id=printing,candidate_id=row[1] or 'unresolved',name=raw['name'])],
        requested_mechanics=requested,user_requests=user_requests[-6:],explicit_constraints=constraints,
        mechanic_selection='explicit_user' if explicit_mechanics else 'discussed_printed_components',
        engine_objective=bool(requested or any(re.search(r'\b(?:engine|mechanic|loop)\b',q,re.I) for q in user_requests)),
        authority='User objective and local printed text; engine execution is not verified.')
    hint=dict(candidate_id=row[1] or 'unresolved',canonical_name=raw['name'],printing_id=printing,selection_source='user_selected')
    # Reuse the established build dispatcher. The original wording and all
    # requirements remain separately available in strategic_intent.
    question='Build me a Standard deck around '+raw['name']+'. '+request.question
    return request.model_copy(update={'question':question,'printing':printing,'variant':request.variant if request.printing==printing else source.get('variant'),
        'primary_context':'selected_card' if request.primary_context=='general' else request.primary_context}),hint,intent,None
