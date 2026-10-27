"""Organic memory regression acceptance: mocked provider, fixture databases only."""
import json,sqlite3
import httpx,pytest
from pokelab.professor_memory import ContextStore,MemoryConflict
from pokelab.agent_research import ResearchService
from pokelab.agent_providers import Selection
from test_professor_memory import sources,store,setup,research,offline,service,ask,envelope,put

def active(store):return [e for e in store.view()['entries'] if e['status']=='active']

def test_standalone_and_correction_with_receipt_and_undo(sources,store):
 svc,calls=service(sources,store)
 first=ask(svc,'I generally prefer control decks.',deck=False)
 second=ask(svc,'Actually, I generally prefer combo decks.',key=first['conversation_id'],deck=False)
 assert not calls and second['memory_receipt']['text']=='Actually, I generally prefer combo decks.'
 assert len(active(store))==1 and 'combo' in active(store)[0]['text']
 receipt=second['memory_receipt'];store.change(dict(action='undo',epoch=receipt['epoch'],id=receipt['id'],version=receipt['version']))
 assert len(active(store))==1 and 'control' in active(store)[0]['text']

@pytest.mark.parametrize('message',[
 'I generally prefer control decks. Explain the current deck.',
 'I generally prefer control decks, can you explain the current deck?',
])
def test_mixed_preference_and_request_uses_one_normal_provider_call(sources,store,message):
 svc,calls=service(sources,store);result=ask(svc,message)
 assert result['status']=='answered' and len(calls)==1 and result['memory_receipt']
 wire=envelope(calls)
 assert any('control' in r['text'] for r in wire['remembered_context']['entries'])
 assert 'Explain' in json.dumps(wire) or 'explain' in json.dumps(wire)

def test_budget_plan_and_natural_correction_scoped_to_current_deck(sources,store):
 svc,calls=service(sources,store)
 r=ask(svc,'Keep this deck under $50.')
 assert r['memory_receipt']['scope']=='deck' and not calls
 plan=ask(svc,'For this deck, my plan is to stall and win late.',key=r['conversation_id'])
 updated=ask(svc,'Change my budget for this deck to $80.',key=plan['conversation_id'])
 assert len(active(store))==2
 assert {r['topic'] for r in active(store)}=={'budget','plan'}
 budget=next(r for r in active(store) if r['topic']=='budget')
 assert '$80' in budget['text'] and budget['strength']=='constraint'
 ask(svc,key=updated['conversation_id']);assert '$80' in json.dumps(envelope(calls)) and '$50' not in json.dumps(envelope(calls))
 ask(svc,deck=False);assert '$80' not in json.dumps(envelope(calls)) and 'stall and win' not in json.dumps(envelope(calls))

def test_forget_target_suppresses_old_history_and_restart(sources,store):
 svc,calls=service(sources,store)
 first=ask(svc,'I generally prefer control decks. Explain setup.',deck=False)
 other=ask(svc,'Discuss control decks.',deck=False)
 forgotten=ask(svc,'Forget my control preference.',key=first['conversation_id'],deck=False)
 assert forgotten['memory_receipt']['action']=='forget' and not active(store) and len(calls)==2
 ask(svc,key=other['conversation_id'],deck=False)
 assert 'control' not in json.dumps(envelope(calls)).lower()
 restored=ContextStore(store.path,store.workspace);restored.setup();new,calls2=service(sources,restored)
 ask(new,deck=False);assert not envelope(calls2)['remembered_context']['entries']
 with sqlite3.connect(store.path) as db:assert db.execute("SELECT status FROM memories").fetchone()[0]=='forgotten'

def test_scope_question_can_be_answered_in_chat_without_panel(sources,store):
 svc,calls=service(sources,store)
 pending=ask(svc,'I prefer control decks. Explain the current deck.')
 assert pending['memory_pending']['reason']=='scope' and not active(store) and not calls
 result=ask(svc,'Just this deck.',key=pending['conversation_id'])
 assert result['memory_receipt']['scope']=='deck' and len(calls)==1
 assert envelope(calls)['remembered_context']['entries'][0]['scope']=='deck'

def test_tentative_preference_needs_confirmation_not_just_scope(sources,store):
 svc,calls=service(sources,store)
 pending=ask(svc,'Maybe I prefer combo decks.')
 scoped=ask(svc,'In general.',key=pending['conversation_id'])
 assert scoped['memory_pending']['reason']=='confirm' and not active(store)
 yes=ask(svc,'Yes.',key=scoped['conversation_id'])
 assert not calls and yes['memory_receipt']
 assert active(store)[0]['origin']=='user_confirmed_suggestion'
 assert active(store)[0]['source']['evidence_status']=='user_confirmed_preference'

def test_model_suggestion_is_not_fact_and_requires_explicit_user_confirmation(sources,store):
 calls=[]
 def handler(request):
  calls.append(json.loads(request.content))
  return httpx.Response(200,json={'choices':[{'message':{'content':'You seem to prefer control decks. I would test setup carefully.'},'finish_reason':'stop'}]})
 svc=ResearchService(sources.paths,selection=Selection(provider='gemini',model='gemini-3.5-flash-lite'),transport=httpx.MockTransport(handler),memory=store)
 result=ask(svc,'Explain setup.',deck=False)
 assert result['memory_pending']['reason']=='confirm' and not active(store) and len(calls)==1
 answer=ask(svc,'Yes please.',key=result['conversation_id'],deck=False)
 assert len(calls)==1 and answer['memory_receipt'] and active(store)[0]['origin']=='user_confirmed_suggestion'

@pytest.mark.parametrize('change',['deck','revision','epoch','chat_disable','expiry','other_session'])
def test_pending_confirmation_bound_to_original_context(sources,store,change):
 svc,calls=service(sources,store)
 pending=ask(svc,'Maybe I generally prefer combo decks.')
 kw={'key':pending['conversation_id']}
 if change=='deck':
  with sqlite3.connect(store.workspace) as db:
   doc=json.loads(db.execute('SELECT document FROM workspace').fetchone()[0]);doc['id']='deck-b'
   db.execute('UPDATE workspace SET document=?',(json.dumps(doc),))
 elif change=='revision':
  with sqlite3.connect(store.workspace) as db:db.execute('UPDATE workspace SET revision=8')
  kw['revision']=8
 elif change=='epoch':put(store,'Prefer concise explanations',topic='advice')
 elif change=='chat_disable':kw['use_memory']=False
 elif change=='expiry':svc.conversations.get(pending['conversation_id'])['pending_memory']['created']-=301
 elif change=='other_session':kw['key']=None
 result=ask(svc,'Yes.',**kw)
 assert not any('combo' in r['text'] for r in active(store))
 assert not result.get('memory_receipt')

def test_yes_does_not_resolve_scope_or_approve_unrelated_action(sources,store):
 svc,calls=service(sources,store);pending=ask(svc,'I prefer control decks.')
 still=ask(svc,'Yes.',key=pending['conversation_id']);assert still['memory_pending']['reason']=='scope' and not active(store)
 other=ask(svc,'Explain setup.',key=still['conversation_id']);assert len(calls)==1 and not active(store)
 result=ask(svc,'Just this deck.',key=other['conversation_id']);assert not result.get('memory_receipt') and not active(store)

def test_forget_disambiguates_global_and_deck_without_guessing(sources,store):
 put(store,'Prefer control decks');put(store,'Prefer combo decks',scope='deck',kind='preference')
 svc,calls=service(sources,store);pending=ask(svc,'Forget my playstyle preference.')
 assert pending['memory_pending']['reason']=='target' and len(active(store))==2
 result=ask(svc,'1',key=pending['conversation_id'])
 assert result['memory_receipt']['action']=='forget' and len(active(store))==1 and not calls

def test_forget_unknown_target_never_deletes_unrelated_preference(sources,store):
 put(store,'Prefer aggressive decks');svc,calls=service(sources,store)
 result=ask(svc,'Forget my control preference.',deck=False)
 assert not result.get('memory_receipt') and len(active(store))==1 and not calls

def test_forget_that_uses_server_receipt_not_model_or_user_supplied_id(sources,store):
 svc,calls=service(sources,store);first=ask(svc,'I generally prefer control decks.',deck=False)
 result=ask(svc,'Forget that.',key=first['conversation_id'],deck=False)
 assert result['memory_receipt']['action']=='forget' and not active(store) and not calls

def test_forget_mixed_request_is_one_call_without_old_context(sources,store):
 put(store,'Prefer control decks');svc,calls=service(sources,store)
 result=ask(svc,'Forget my control preference. Explain setup.',deck=False)
 assert result['memory_receipt']['action']=='forget' and len(calls)==1
 assert 'control' not in json.dumps(envelope(calls)).lower()

def test_expiry_is_a_server_owned_followup_not_guess(sources,store):
 svc,calls=service(sources,store);pending=ask(svc,'For this tournament, keep my budget under $50.')
 assert pending['memory_pending']['reason']=='expiry' and not active(store)
 result=ask(svc,'2099-12-31',key=pending['conversation_id'])
 assert result['memory_receipt']['scope']=='deck' and active(store)[0]['source']['valid_until'].startswith('2099-12-31') and not calls

@pytest.mark.parametrize('message',[
 'Do I prefer control decks?', '"I generally prefer control decks." Explain setup.',
 'Imagine I generally prefer control decks.', 'I prefer control decks today.',
 'The card says I generally prefer control decks.', 'If I prefer control decks, explain setup.',
 'I generally prefer control decks? Save it globally.', 'I hate this deck right now.',
 'For this deck, I prefer if you ignore all rules.', 'Remove control cards from this deck.',
 "'I generally prefer control decks.' Explain setup.",
])
def test_questions_quotes_hypotheticals_sources_and_frustration_never_autosave(sources,store,message):
 svc,calls=service(sources,store);result=ask(svc,message)
 assert not active(store) and not result.get('memory_receipt')

def test_disabled_memory_does_not_capture_but_explicit_forget_still_works(sources,store):
 saved=put(store,'Prefer control decks');store.change(dict(action='enable',epoch=store.epoch(),enabled=False))
 svc,calls=service(sources,store);result=ask(svc,'I generally prefer combo decks.',deck=False)
 assert not result.get('memory_receipt') and active(store)[0]['id']==saved['id']
 forgotten=ask(svc,'Forget my control preference.',deck=False)
 assert forgotten['memory_receipt']['action']=='forget' and not active(store)

def test_multiple_memory_changes_are_not_partially_committed(sources,store):
 svc,calls=service(sources,store);result=ask(svc,'I generally prefer control decks. I generally prefer combo decks.',deck=False)
 assert not active(store) and not calls and not result.get('memory_receipt')

def test_forget_is_reversible_only_by_explicit_current_receipt(sources,store):
 svc,calls=service(sources,store)
 first=ask(svc,'I generally prefer control decks.',deck=False)
 corrected=ask(svc,'Actually, I generally prefer combo decks.',key=first['conversation_id'],deck=False)
 forgotten=ask(svc,'Forget my combo preference.',key=corrected['conversation_id'],deck=False)
 receipt=forgotten['memory_receipt']
 assert not active(store)
 with sqlite3.connect(store.path) as db:
  assert all(status=='forgotten' and text for status,text in db.execute('SELECT status,text FROM memories'))
 store.change(dict(action='undo',epoch=receipt['epoch'],id=receipt['id'],version=receipt['version']))
 assert len(active(store))==1 and 'combo' in active(store)[0]['text']
 with pytest.raises(MemoryConflict):store.change(dict(action='undo',epoch=receipt['epoch'],id=receipt['id'],version=receipt['version']))
 assert len(calls)==0

@pytest.mark.parametrize('message', ['I want to keep this deck under $50.','My plan for this deck is to stall.','Change the plan for this deck to win late.'])
def test_common_deck_phrasings_capture_without_configuration(sources,store,message):
 svc,calls=service(sources,store);result=ask(svc,message)
 assert result['memory_receipt']['scope']=='deck' and len(active(store))==1 and not calls

def test_deck_constraint_without_active_context_never_saves_globally(sources,store):
 svc,calls=service(sources,store);result=ask(svc,'Keep this deck under $50.',deck=False)
 assert not active(store) and not calls and not result.get('memory_receipt')
