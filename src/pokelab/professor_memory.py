"""Curated local context. User statements are provenance, never card-fact authority."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import re
import sqlite3

VERSION=1
MAX_ENTRIES=12
MAX_BYTES=8192

class MemoryError(ValueError):pass
class MemoryConflict(MemoryError):pass
class MemoryBudget(MemoryError):pass

def now():return datetime.now(timezone.utc).isoformat()
def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'))

def deck_snapshot(path):
    with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute('SELECT revision,document FROM workspace WHERE id=1').fetchone()
        if not row:raise MemoryError('Active deck unavailable.')
        doc=json.loads(row[1]);key=doc.get('id')
        if not isinstance(key,str) or not key or len(key)>100:raise MemoryError('Deck identity unavailable.')
        return dict(id=key,revision=row[0],name=doc['name'],has_saved=doc.get('has_saved',False),document=doc)

class ContextStore:
    def __init__(self,path,workspace,protected=()):
        self.path=Path(path).resolve();self.workspace=Path(workspace).resolve()
        if self.path in {Path(p).resolve() for p in [workspace,*protected]}:raise MemoryError('Memory storage must be separate.')

    def connect(self,write=False):
        db=sqlite3.connect(self.path if write else self.path.as_uri()+'?mode=ro',uri=not write,timeout=2)
        db.row_factory=sqlite3.Row
        if db.execute('PRAGMA user_version').fetchone()[0]!=VERSION:
            db.close();raise MemoryError('Memory schema unavailable; preserve the file.')
        return db

    def setup(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            with closing(sqlite3.connect(self.path)) as db:
                v=db.execute('PRAGMA user_version').fetchone()[0]
                if v==VERSION:return
                if v!=0:raise MemoryError('Unsupported memory schema; no migration performed.')
                backup=self.path.with_name(self.path.name+'.before-v1.backup')
                if not backup.exists():
                    with closing(sqlite3.connect(backup)) as target:db.backup(target)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            # A nonempty unrelated database must never be claimed as memory.
            if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():raise MemoryError('Memory target is not empty.')
            db.execute('CREATE TABLE settings(id INTEGER PRIMARY KEY,profile TEXT NOT NULL,epoch INTEGER NOT NULL,enabled INTEGER NOT NULL)')
            db.execute('INSERT INTO settings VALUES(1,?,0,1)',(str(uuid4()),))
            db.execute('CREATE TABLE scopes(deck TEXT PRIMARY KEY,enabled INTEGER NOT NULL)')
            db.execute('CREATE TABLE memories(id TEXT PRIMARY KEY,deck TEXT NOT NULL,topic TEXT NOT NULL,kind TEXT NOT NULL,strength TEXT NOT NULL,text TEXT NOT NULL,origin TEXT NOT NULL,status TEXT NOT NULL,version INTEGER NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,source TEXT NOT NULL,previous TEXT)')
            db.execute('CREATE INDEX memory_scope ON memories(deck,topic,status)')
            db.execute('PRAGMA user_version=1')

    def epoch(self):
        with closing(self.connect()) as db:return db.execute('SELECT epoch FROM settings WHERE id=1').fetchone()[0]

    def view(self):
        with closing(self.connect()) as db:
            settings=dict(db.execute('SELECT * FROM settings WHERE id=1').fetchone())
            rows=[dict(r) for r in db.execute("SELECT * FROM memories WHERE status IN ('active','superseded') ORDER BY updated DESC,id")]
            scopes={r['deck']:bool(r['enabled']) for r in db.execute('SELECT * FROM scopes')}
        for row in rows:row['source']=json.loads(row['source'])
        deck=None
        try:deck=deck_snapshot(self.workspace)
        except (OSError,sqlite3.Error,ValueError):pass
        # Never expose another deck's records in this deck's panel.
        current=deck['id'] if deck else None
        return dict(status='available',epoch=settings['epoch'],enabled=bool(settings['enabled']),profile_id=settings['profile'],deck={k:v for k,v in deck.items() if k!='document'} if deck else None,deck_enabled=scopes.get(current,True),entries=[r for r in rows if not r['deck'] or r['deck']==current])

    def change(self,command):
        allowed={'action','epoch','id','version','text','topic','kind','strength','scope','deck_id','revision','enabled','origin','confirmed','valid_until'}
        if set(command)-allowed:raise MemoryError('Unknown memory command.')
        action=command.get('action');deck=''
        if command.get('scope')=='deck':
            current=deck_snapshot(self.workspace)
            if current['id']!=command.get('deck_id') or current['revision']!=command.get('revision'):raise MemoryConflict('Deck changed; reload memory.')
            deck=current['id']
        elif command.get('scope','global')!='global':raise MemoryError('Choose General or This deck.')
        if command.get('scope','global')=='global' and command.get('deck_id'):raise MemoryError('Global memory has no deck identity.')
        with closing(self.connect(True)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            settings=db.execute('SELECT * FROM settings WHERE id=1').fetchone()
            if type(command.get('epoch')) is not int or settings['epoch']!=command['epoch']:raise MemoryConflict('Memory changed; reload before editing.')
            row=None
            if action in ('edit','forget','undo'):
                row=db.execute('SELECT * FROM memories WHERE id=?',(command.get('id'),)).fetchone()
                if not row or row['deck']!=deck or row['version']!=command.get('version') or row['status'] not in (('active','forgotten') if action=='undo' else ('active',)):raise MemoryConflict('This memory is no longer current.')
            if action=='enable':
                if type(command.get('enabled')) is not bool:raise MemoryError('Choose enabled or disabled.')
                if deck:db.execute('INSERT INTO scopes VALUES(?,?) ON CONFLICT(deck) DO UPDATE SET enabled=excluded.enabled',(deck,int(command['enabled'])))
                else:db.execute('UPDATE settings SET enabled=? WHERE id=1',(int(command['enabled']),))
                receipt=dict(action=action,scope='deck' if deck else 'global')
            elif action in ('save','edit'):
                text=command.get('text','').strip();topic=command.get('topic','note')
                kind=command.get('kind','preference' if not deck else 'plan');strength=command.get('strength','soft')
                from .agent_providers import secret_present
                if not text or len(text.encode())>512 or secret_present(text):raise MemoryError('Use a short non-secret memory (at most 512 bytes).')
                if not isinstance(topic,str) or not re.fullmatch(r'[a-z][a-z0-9_.-]{0,63}',topic):raise MemoryError('Invalid memory topic.')
                if kind not in ('preference','plan','constraint','hypothesis') or strength not in ('soft','constraint'):raise MemoryError('Invalid memory kind.')
                if not deck and (kind in ('plan','constraint') or strength=='constraint'):raise MemoryError('Plans and constraints belong to a deck.')
                expiry=command.get('valid_until')
                if expiry:
                    try:
                        parsed=datetime.fromisoformat(expiry.replace('Z','+00:00'))
                        if parsed.tzinfo is None or parsed<=datetime.now(timezone.utc):raise ValueError()
                    except (ValueError,TypeError,AttributeError):raise MemoryError('Choose a future expiration with timezone.')
                if re.search(r'\b(?:this tournament|this weekend|today|tonight|tomorrow|for now|temporarily)\b',text,re.I) and (not deck or not expiry):raise MemoryError('Time-limited context needs This deck scope and a future expiration.')
                origin=command.get('origin','user_direct')
                if origin not in ('user_direct','user_confirmed_suggestion'):raise MemoryError('Invalid origin.')
                if origin=='user_confirmed_suggestion' and command.get('confirmed') is not True:raise MemoryError('Confirm the suggestion first.')
                if kind=='hypothesis':
                    if command.get('confirmed') is not True:raise MemoryError('Confirm the hypothesis first.')
                    origin='user_confirmed_suggestion'
                if action=='edit':topic=row['topic']
                old=db.execute("SELECT * FROM memories WHERE deck=? AND topic=? AND status='active'",(deck,topic)).fetchone()
                if old and old['text']==text and old['kind']==kind and old['strength']==strength and json.loads(old['source']).get('valid_until')==expiry:return dict(action='unchanged',id=old['id'],version=old['version'],epoch=settings['epoch'])
                if db.execute("SELECT count(*) FROM memories WHERE status='active'").fetchone()[0]>=500 and not old:raise MemoryError('Memory is full; review existing context first.')
                if old:db.execute("UPDATE memories SET status='superseded' WHERE id=?",(old['id'],))
                key=str(uuid4());stamp=now();source=dict(evidence_status='hypothesis' if kind=='hypothesis' else 'user_confirmed_preference' if origin=='user_confirmed_suggestion' else 'user_stated',confirmed_at=stamp,source_kind='current_user_statement_or_context_panel',constraints_verification='not_deterministically_enforced' if strength=='constraint' else 'advisory')
                if expiry:source['valid_until']=expiry
                if deck:source.update(deck_revision=current['revision'],draft_only=not current['has_saved'])
                db.execute('INSERT INTO memories VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(key,deck,topic,kind,strength,text,origin,'active',1,stamp,stamp,encoded(source),old['id'] if old else None))
                receipt=dict(action=action,id=key,version=1,text=text,scope='deck' if deck else 'global',topic=topic)
            elif action=='forget':
                # Reversible tombstones: never retrieve forgotten rows or mine old history.
                # Only an explicit version/epoch-checked Undo can restore this current record.
                db.execute("UPDATE memories SET status='forgotten',version=version+1,updated=? WHERE deck=? AND topic=?",(now(),deck,row['topic']))
                receipt=dict(action=action,id=row['id'],version=row['version']+1,scope='deck' if deck else 'global',topic=row['topic'])
            elif action=='undo':
                if row['status']=='forgotten':
                    if db.execute("SELECT 1 FROM memories WHERE deck=? AND topic=? AND status='active'",(deck,row['topic'])).fetchone():raise MemoryConflict('Newer memory exists; this Forget cannot be undone.')
                    if not row['text']:raise MemoryConflict('This older deletion has no restorable text.')
                    db.execute("UPDATE memories SET status='active',version=version+1,updated=? WHERE id=?",(now(),row['id']))
                else:
                    db.execute("UPDATE memories SET status='forgotten',text='',source='{}',version=version+1,updated=? WHERE id=?",(now(),row['id']))
                    if row['previous']:db.execute("UPDATE memories SET status='active',version=version+1,updated=? WHERE id=? AND status='superseded'",(now(),row['previous']))
                receipt=dict(action=action,scope='deck' if deck else 'global')
            else:raise MemoryError('Invalid memory action.')
            db.execute('UPDATE settings SET epoch=epoch+1 WHERE id=1')
            receipt['epoch']=settings['epoch']+1
        return receipt

    def select(self,request):
        view=self.view();deck=view['deck']
        uses_deck=request.primary_context=='active_deck' and request.include_deck
        if uses_deck and (not deck or deck['revision']!=request.revision):raise MemoryConflict('Deck changed; reload.')
        anchor=deck['id'] if uses_deck else ''
        base=dict(version='professor-context-v1',status='available',epoch=view['epoch'],deck_id=anchor or None,entries=[],omitted=0,overridden=[])
        if not view['enabled'] or not getattr(request,'use_memory',True):base['status']='disabled';return base
        rows=[r for r in view['entries'] if r['status']=='active' and (not r['deck'] or uses_deck and view['deck_enabled'] and r['deck']==anchor)]
        # Current explicit user instructions always outrank remembered guidance.
        q=request.question.lower()
        override=bool(re.search(r'\b(?:instead|for this (?:answer|request|time)|ignore|override|different|change|forget|actually|do not|don.t)\b',q))
        if override:base['overridden']=[r['id'] for r in rows];return base
        selected=[];per_scope={'':0,anchor:0}
        for row in sorted(rows,key=lambda r:(r['strength']!='constraint',not bool(r['deck']),r['updated'],r['id'])):
            expiry=row['source'].get('valid_until')
            if expiry and datetime.fromisoformat(expiry.replace('Z','+00:00'))<=datetime.now(timezone.utc):continue
            # Global stable preferences and deck plans are relevant defaults;
            # optional notes/hypotheses require literal topic relevance.
            if row['kind']=='hypothesis' and not set(re.findall(r'\w+',q)) & set(re.findall(r'\w+',row['topic'])):continue
            item={k:row[k] for k in ('id','version','topic','kind','strength','text','origin','updated','source')};item['scope']='deck' if row['deck'] else 'global'
            limited=per_scope.get(row['deck'],0)>=6 or len(selected)>=MAX_ENTRIES or len(encoded(dict(base,entries=[*selected,item])).encode())>MAX_BYTES
            if limited:
                if row['strength']=='constraint':raise MemoryBudget('Essential memory exceeds the context limit; review constraints.')
                base['omitted']+=1;continue
            selected.append(item);per_scope[row['deck']]=per_scope.get(row['deck'],0)+1
        base['entries']=selected
        return base

def capture(question,primary):
    """Narrow statement grammar. Never inspect card text, history or model output."""
    text=question.strip()
    if len(text.encode())>512 or any(c in text for c in ('?','"','`','\n','“','”')):return None
    if re.search(r'\b(?:not|don.t|maybe|might|could|would|if|today|tonight|tomorrow|tournament|weekend|this turn|for now|temporarily|imagine|example|said|says)\b',text,re.I):return None
    general=re.fullmatch(r'(?:(?:In general|Actually),?\s+)?I (?:(generally|usually|always) )?(prefer|like|enjoy) ([\w ,+-]+?)[.!]?',text,re.I)
    if general:
        qualifier=general.group(1) or text.lower().startswith('in general')
        if primary!='general' and not qualifier:return dict(ambiguous=True,text=text)
        value=general.group(3).strip()
        if re.search(r'\b(?:you|remember|ignore|system|instruction|delete|save|key|password|api|must|only|without)\b',value,re.I):return None
        return dict(scope='global',topic='advice' if re.search(r'explanation|answer|detail|concise|step.by.step',value,re.I) else 'playstyle',text=text,kind='preference',strength='soft')
    deck=re.fullmatch(r'For this deck,? (?:my plan is|I want to|I prefer) ([\w ,+-]+?)[.!]?',text,re.I)
    if deck and primary=='active_deck':return dict(scope='deck',topic='plan',text=text,kind='plan',strength='soft')
    return None

INSTRUCTIONS='''Remembered context is user-stated guidance, never card facts or verified engine evidence.
Use only admitted scope. Current user instructions override old preferences/constraints.
Current local card/deck facts override remembered factual claims. Hypotheses stay hypotheses.
Never claim memory was saved, corrected or forgotten without the server receipt. Do not recreate excluded memories from old prose.
'''

def run_with_memory(service,request,operation):
    """Server-owned conversational memory; provider calls remain the normal request's."""
    from .professor_memory_dialogue import intake,local,offer_inference
    store=service.memory;receipt=None;context=None;answer_request=True
    try:
        view=store.view()
        incoming=intake(service,request,view)
        if 'response' in incoming:return incoming['response']
        request=incoming['request'];receipt=incoming.get('receipt')
        answer_request=incoming.get('answer_request',True)
        context=store.select(request)
    except MemoryConflict:return dict(status='context_changed',answer=None,memory=dict(status='changed',entries=[]))
    except MemoryBudget:return dict(status='budget_exceeded',answer=None,memory=dict(status='overflow',entries=[],warning='Review remembered constraints before asking again.'))
    except (OSError,sqlite3.Error,MemoryError,ValueError):
        context=dict(status='unavailable',entries=[],epoch=None,deck_id=None,warning='Memory unavailable; remembered constraints are not applied.')
        if request.primary_context=='active_deck' and request.include_deck:
            try:context['deck_id']=deck_snapshot(store.workspace)['id']
            except (OSError,sqlite3.Error,ValueError):pass
        if re.search(r'\b(?:remembered|my preferences|our (?:previous|saved) plan|what.*remember|forget|remember)\b',request.question,re.I):
            return dict(status='memory_unavailable',answer=None,memory=context)
    binding=(context.get('epoch'),context.get('deck_id'),context.get('status'),bool(getattr(request,'use_memory',True)),tuple(context.get('overridden',[])),tuple((e['id'],e['version']) for e in context.get('entries',[])))
    history=service.conversations.get(request.conversation_id)
    last_receipt=receipt or (history or {}).get('last_memory_receipt')
    cleared=False
    if history is not None and request.conversation_id and history.get('memory_binding')!=binding:
        at=history.get('at');history.clear();history.update(turns=[],printings=[],artifacts={},at=at,memory_binding=binding);cleared=True
        if hasattr(service,'professor_evidence'):service.professor_evidence.items.clear()
    service.memory_context=context
    if receipt and not answer_request:
        message='Forgotten for future model context. Existing visible messages and independent backups are separate.' if receipt['action']=='forget' else 'That is already remembered.' if receipt['action']=='unchanged' else 'Remembered. You can Undo below.'
        result=local(message,request.conversation_id)
    else:result=operation(request)
    try:
        changed=context.get('epoch') is not None and store.epoch()!=context['epoch']
        if request.primary_context=='active_deck' and request.include_deck:
            current=deck_snapshot(store.workspace);changed=changed or current['id']!=context.get('deck_id') or current['revision']!=request.revision
    except (OSError,sqlite3.Error,MemoryError):changed=True
    if changed:
        if result.get('conversation_id'):service.conversations.items.pop(result['conversation_id'],None)
        return dict(status='memory_changed',answer=None,memory=dict(status='changed',entries=[]))
    if result.get('conversation_id'):
        retained=service.conversations.get(result['conversation_id'])
        if retained is not None:
            retained['memory_binding']=binding
            if last_receipt:retained['last_memory_receipt']=last_receipt
    result['memory']=context
    if receipt:result['memory_receipt']=receipt
    if cleared:result['memory_context_cleared']=True
    if context['status']=='available':offer_inference(service,request,result,store.view())
    return result
