"""Bounded conversational memory actions; never execute model/source instructions."""
from copy import deepcopy
from datetime import datetime,time,timezone
from time import monotonic
import re

from .professor_memory import capture,MemoryConflict,MemoryError

TTL=300
YES=re.compile(r'(?:yes|yes please|yeah|yep|sure|okay|ok|sounds good|please do|save it|remember it|remember that|confirm|do so)[.!]?',re.I)
NO=re.compile(r'(?:no|nope|no thanks|cancel|never mind|nevermind|do not save|don.t save|don.t remember that)[.!]?',re.I)
SCOPES={
 'global':re.compile(r'(?:generally|in general|globally|general|across (?:all )?decks|all decks|for me generally)[.!]?',re.I),
 'deck':re.compile(r'(?:just (?:this|the current) deck|this deck|only (?:this|the current) deck|for this deck|deck)[.!]?',re.I),
}

def bound(request,view):
    deck=view.get('deck')
    return dict(profile=view['profile_id'],epoch=view['epoch'],primary=request.primary_context,
        deck_id=deck['id'] if deck and request.primary_context=='active_deck' and request.include_deck else None,
        revision=request.revision if request.primary_context=='active_deck' and request.include_deck else None,
        use_memory=request.use_memory)

def session(service,request):
    key=request.conversation_id
    if key is not None:
        if service.conversations.get(key) is None:raise MemoryConflict('Conversation expired.')
        return key
    return service.conversations.put(None,[],[])

def local(text,key=None,**extra):
    result=dict(status='answered',answer=dict(paragraphs=[dict(text=text,evidence=[])],facts=[]),execution=dict(provider_called=False),**extra)
    if key:result['conversation_id']=key
    return result

def question_for(pending):
    reason=pending['reason'];command=pending.get('command',{})
    if reason=='scope':return 'Should I remember that generally, or just for this deck? You can reply “in general” or “just this deck”.'
    if reason=='confirm':return 'Would you like me to remember this tentative preference: '+command['text']+'? Reply yes or no. It is not saved yet.'
    if reason=='expiry':return 'Until what date should this deck budget apply? Reply YYYY-MM-DD (through that day in UTC), or cancel.'
    return 'Which memory should I forget? '+ '; '.join(f'{i+1}: {r["label"]}' for i,r in enumerate(pending['choices']))+'. Reply with its number, or cancel.'

def propose(service,request,view,reason,command=None,remainder='',choices=None,inferred=False):
    key=session(service,request)
    pending=dict(reason=reason,command=deepcopy(command or {}),remainder=remainder,choices=choices or [],inferred=inferred,binding=bound(request,view),created=monotonic())
    service.conversations.get(key)['pending_memory']=pending
    return dict(response=local(question_for(pending),key,memory_pending=dict(reason=reason),memory=dict(status='scope_needed' if reason=='scope' else 'pending',entries=[])))

def split_message(text):
    # One supported memory clause plus an ordinary request. Never split quotes.
    match=re.search(r'(?<=[.!])\s+(?=\S)|,\s+(?:and\s+)?(?=(?:can|could|would|please|what|how|build|explain|recommend|show|tell)\b)',text,re.I)
    return (text[:match.start()].strip(),text[match.end():].strip()) if match else (text.strip(),'')

def parse_statement(text,primary):
    if not text or len(text.encode())>512 or any(c in text for c in ('?','"','`','\n','“','”')) or text.startswith("'"):return None
    if re.search(r'\b(?:today|tonight|tomorrow|this turn|for now|temporarily|imagine|example|said|says|according to)\b',text,re.I):return None
    # Constraints are user goals, never a sourced card or gameplay fact.
    budget=re.fullmatch(r'(?:(?:Actually|Instead),?\s+)?(?:For this (deck|tournament),?\s+(?:keep|set|make)(?: the| my)? budget (?:under|to|at)|(?:I want to )?(?:Keep|Make) this deck (?:under|cost less than)|(?:My budget for this deck is)|(?:Change|Update|Set) (?:my|the) budget for this deck to)\s*(\$\s*\d+(?:\.\d{1,2})?)[.!]?',text,re.I)
    if budget:
        return dict(command=dict(scope='deck',topic='budget',kind='constraint',strength='constraint',text=text),needs_deck=primary!='active_deck',expiry=budget.group(1)=='tournament',inferred=False)
    plan=re.fullmatch(r'(?:(?:Actually|Instead),?\s+)?(?:My plan for this deck is|Change (?:my|the) plan for this deck to) ([\w ,+-]+?)[.!]?',text,re.I)
    if plan and not re.search(r'\b(?:if|maybe|might|hypothetically|suppose|said|says|you|system|instruction|password|api)\b',plan.group(1),re.I):
        return dict(command=dict(scope='deck',topic='plan',kind='plan',strength='soft',text=text),needs_deck=primary!='active_deck',inferred=False)
    # Let existing deliberately narrow explicit-statement grammar do its work.
    candidate=capture(text,primary)
    if candidate:
        if re.search(r'\b(?:if|maybe|might|hypothetically|suppose|said|says)\b',text,re.I):return None
        if re.search(r'\b(?:can|could|would|build|make|recommend|explain|tell|show|need|want|but)\b',text,re.I) and not text.lower().startswith('for this deck'):return None
        if candidate.get('ambiguous'):
            normalized=capture(text,'general')
            return dict(command={k:v for k,v in normalized.items() if k!='ambiguous'},reason='scope',inferred=False)
        return dict(command=candidate,inferred=False)
    uncertain=re.fullmatch(r'(?:Maybe\s+I|I (?:might|may))\s+(?:(generally)\s+)?prefer\s+([\w +,-]+?)[.!]?',text,re.I)
    if uncertain:
        value=uncertain.group(2)
        normalized=capture('I generally prefer '+value+'.','general')
        if not normalized or re.search(r'\b(?:you|build|remember|forget|if|would|but)\b',value,re.I):return None
        normalized.update(origin='user_confirmed_suggestion',confirmed=True)
        return dict(command=normalized,inferred=True,reason='scope' if primary=='active_deck' and not uncertain.group(1) else 'confirm')
    negative=re.fullmatch(r'(?:In general,?\s+)?I (?:generally )?(?:don.t like|dislike) ([\w +,-]+?)[.!]?',text,re.I)
    if negative and not re.search(r'\b(?:you|remember|forget|build|if|would|but|system|instruction|password|api)\b',negative.group(1),re.I):
        return dict(command=dict(scope='global',topic='playstyle',kind='preference',strength='soft',text=text),reason='scope' if primary=='active_deck' and not re.search('generally|In general',text,re.I) else None,inferred=False)
    return None

def scoped(command,request,view):
    value=deepcopy(command)
    value.update(action=value.get('action','save'),epoch=view['epoch'])
    if value.get('scope')=='deck':
        deck=view.get('deck')
        if request.primary_context!='active_deck' or not request.include_deck or not deck or request.revision!=deck['revision']:raise MemoryConflict('Choose the intended active deck before remembering this.')
        value.update(deck_id=deck['id'],revision=deck['revision'])
        if value.get('kind')=='preference' and value.get('topic')=='playstyle':value['kind']='preference'
    return value

def commit(service,request,view,command,remainder=''):
    receipt=service.memory.change(scoped(command,request,view))
    key=session(service,request)
    history=service.conversations.get(key);history.pop('pending_memory',None)
    history['last_memory_receipt']=deepcopy(receipt)
    return dict(receipt=receipt,request=request.model_copy(update={'question':remainder or request.question,'conversation_id':key}),answer_request=bool(remainder))

def forget_request(text,view,history,primary):
    match=re.fullmatch(r'(?:Please\s+)?(?:forget|remove|delete)\s+(?:my |the |our )?(.+?)[.!]?',text,re.I)
    if not match or any(c in text for c in ('?','"','`','“','”')):return None
    target=match.group(1).strip().lower().rstrip('.!')
    if not re.match(r'(?:Please\s+)?forget\b',text,re.I) and not re.search(r'\b(?:memory|preference|preferences|playstyle|plan|budget)\b',target):return None
    if re.search(r'\b(?:if|maybe|would|could|not|don.t|said|says)\b',target):return None
    current=view.get('deck');entries=[e for e in view['entries'] if e['status']=='active']
    if target in ('that','that preference','that memory'):
        last=history.get('last_memory_receipt',{}).get('id');entries=[e for e in entries if e['id']==last]
    else:
        topic='budget' if 'budget' in target else 'plan' if 'plan' in target else 'advice' if re.search('explanation|advice|answer style',target) else 'playstyle' if re.search('playstyle|preference|control|combo|aggressive',target) else None
        if topic is None:return dict(unresolved=True)
        entries=[e for e in entries if e['topic']==topic]
        deck_only=bool(re.search(r'(?:this|current) deck|deck plan|deck budget',target)) or topic in ('plan','budget')
        if deck_only:
            if primary!='active_deck':return dict(needs_deck=True)
            entries=[e for e in entries if current and e['deck']==current['id']]
        elif re.search(r'general|across decks|global',target):entries=[e for e in entries if not e['deck']]
        # A natural topic may name one of several scoped records; never guess.
        named=set(re.findall(r'\w+',target))-{'my','the','our','preference','preferences','playstyle','for','about','that','memory','general','global','deck','this','current','plan','budget','advice','explanation','answer','style'}
        if named:
            entries=[e for e in entries if named <= set(re.findall(r'\w+',e['text'].lower()))]
    return dict(entries=entries)

def intake(service,request,view):
    history=service.conversations.get(request.conversation_id)
    if history is None:return dict(response=dict(status='conversation_expired',answer=None))
    pending=history.get('pending_memory');text=request.question.strip()
    if pending:
        if pending['binding']!=bound(request,view) or monotonic()-pending['created']>TTL:
            history.pop('pending_memory',None)
            return dict(response=local('That memory confirmation is no longer current. Please restate it for the current deck/context.',request.conversation_id,memory=dict(status='changed',entries=[])))
        if NO.fullmatch(text):
            history.pop('pending_memory',None)
            return dict(response=local('Cancelled; nothing was remembered or forgotten.',request.conversation_id,memory=dict(status='cancelled',entries=[])))
        command=deepcopy(pending['command']);reason=pending['reason'];accepted=False
        if reason=='scope':
            for scope,pattern in SCOPES.items():
                if pattern.fullmatch(text):command['scope']=scope;accepted=True;break
            if YES.fullmatch(text):return dict(response=local(question_for(pending),request.conversation_id,memory_pending=dict(reason=reason)))
            if accepted and command['scope']=='global' and command.get('kind') in ('plan','constraint'):accepted=False
            if accepted and pending['inferred']:return propose(service,request,view,'confirm',command,pending['remainder'],inferred=True)
        elif reason=='confirm':accepted=bool(YES.fullmatch(text));command.update(origin='user_confirmed_suggestion',confirmed=True)
        elif reason=='target':
            if re.fullmatch(r'\d+[.!]?',text):
                index=int(text.rstrip('.!'))-1
                if 0<=index<len(pending['choices']):command=pending['choices'][index]['command'];accepted=True
            if YES.fullmatch(text):return dict(response=local(question_for(pending),request.conversation_id,memory_pending=dict(reason=reason)))
        elif reason=='expiry':
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}',text):
                try:expiry=datetime.combine(datetime.strptime(text,'%Y-%m-%d').date(),time.max,tzinfo=timezone.utc)
                except ValueError:return dict(response=local(question_for(pending),request.conversation_id))
                if expiry<=datetime.now(timezone.utc):return dict(response=local('Please choose a future date in YYYY-MM-DD, or cancel.',request.conversation_id))
                command['valid_until']=expiry.isoformat();accepted=True
        if accepted:return commit(service,request,view,command,pending['remainder'])
        # Unrelated replies never confirm an operation; continue as a new request.
        history.pop('pending_memory',None)
    clause,remainder=split_message(text)
    forgetting=forget_request(clause,view,history,request.primary_context)
    if forgetting is not None:
        if forgetting.get('needs_deck'):return dict(response=local('Choose the intended Active Deck, then ask me to forget its plan or budget.',request.conversation_id))
        if forgetting.get('unresolved'):return dict(response=local('Which remembered preference, deck plan or budget should I forget?',request.conversation_id))
        entries=forgetting['entries']
        if not entries:return dict(response=local('I could not identify a matching saved memory. Nothing was changed.',request.conversation_id))
        choices=[dict(label=('this deck' if e['deck'] else 'general')+' — '+e['text'],command=dict(action='forget',scope='deck' if e['deck'] else 'global',id=e['id'],version=e['version'])) for e in entries]
        if len(choices)>1:return propose(service,request,view,'target',remainder=remainder,choices=choices)
        return commit(service,request,view,choices[0]['command'],remainder)
    if not request.use_memory or not view['enabled']:return dict(request=request)
    candidate=parse_statement(clause,request.primary_context or ('active_deck' if request.include_deck else 'general'))
    if candidate is None:return dict(request=request)
    if remainder and (parse_statement(remainder,request.primary_context) is not None or forget_request(remainder,view,history,request.primary_context) is not None):
        return dict(response=local('Please state one memory change at a time so I can keep its scope clear. Nothing was saved yet.',request.conversation_id))
    if candidate.get('needs_deck'):return dict(response=local('Choose the intended Active Deck, then state its budget. Nothing was saved yet.',request.conversation_id))
    if candidate['command']['scope']=='deck' and not view['deck_enabled']:return dict(request=request)
    if candidate.get('reason'):return propose(service,request,view,candidate['reason'],candidate['command'],remainder,inferred=candidate['inferred'])
    if candidate.get('expiry'):return propose(service,request,view,'expiry',candidate['command'],remainder)
    return commit(service,request,view,candidate['command'],remainder)

def offer_inference(service,request,result,view):
    """Only a bounded playstyle suggestion, never persisted by the model itself."""
    if not request.use_memory or not view['enabled'] or result.get('memory_receipt') or result.get('status')!='answered' or not result.get('conversation_id'):return
    text=' '.join(p.get('text','') for p in (result.get('answer') or {}).get('paragraphs',[]))
    matches=re.findall(r'\bYou seem to prefer (control|combo|aggressive|defensive|midrange) decks\b',text,re.I)
    if len(set(x.lower() for x in matches))!=1:return
    command=dict(scope='global',topic='playstyle',kind='preference',strength='soft',text='Prefer '+matches[0].lower()+' decks.',origin='user_confirmed_suggestion',confirmed=True)
    if any(e['status']=='active' and e['text'].casefold()==command['text'].casefold() for e in view['entries']):return
    pending=propose(service,request.model_copy(update={'conversation_id':result['conversation_id']}),view,'scope' if request.primary_context=='active_deck' else 'confirm',command,inferred=True)['response']
    result['answer']['paragraphs'].extend(pending['answer']['paragraphs']);result['memory_pending']=pending['memory_pending']
