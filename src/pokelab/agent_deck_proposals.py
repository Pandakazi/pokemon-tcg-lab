"""Transient Agent proposals over Deck Builder identities and validation. No writes.

The model proposes once. Local resolution returns corrections and ranked repair
options; it never invents a replacement, applies a diff, or calls another model.
"""
from copy import deepcopy
import json
import re
from typing import Literal

from pydantic import Field
from .agent_context_models import Frozen
from .decks import Decks, DeckProvider, deck_identity, check_allocations
from .engine import normalized_name
from .library_identity import BASIC_NAMES
from .quantities import variant_names
from .rules.models import digest


class Candidate(Frozen):
    name: str = Field(default='', max_length=100)
    candidate_id: str | None = Field(default=None, min_length=1, max_length=100)
    printing_id: str | None = Field(default=None, max_length=100)
    quantity: int = Field(default=1, ge=1, le=999, strict=True)
    role: str = Field(default='', max_length=250)


class Premise(Frozen):
    name: str = Field(max_length=100, min_length=1)
    printing_id: str | None = Field(default=None, max_length=100)
    expected_text: str = Field(default='', max_length=1600)


class Proposal(Frozen):
    kind: Literal['list', 'diff']
    name: str = Field(default='Experimental concept', max_length=100)
    cards: tuple[Candidate, ...] = Field(default=(), max_length=100)
    adds: tuple[Candidate, ...] = Field(default=(), max_length=60)
    removes: tuple[Candidate, ...] = Field(default=(), max_length=60)
    rationale: str = Field(default='', max_length=1000)


def lifecycle(question):
    q=question.casefold()
    if re.search(r'^\s*(?:please\s+)?(?:add|cut|remove|swap)\b',q): return 'RECOMMEND'
    # Explicit partial intent wins over the word 60 in "not ready for a 60".
    if re.search(r'not ready|just.*(?:shell|core)|sketch|partial (?:list|deck)',q): return 'DRAFT'
    from .agent_build_intent import command
    if command(question) is not None:return 'FINALIZE'
    discussion=bool(re.match(r"\s*(?:please\s+)?(?:how|why|explain|discuss|compare|what if|do not|don't|should|would it|could it)\b",q))
    if not discussion and re.search(r'finali[sz]|finished|give me (?:the |a )?(?:final )?60|resolve.*slots|tournament legal|ptcgl',q): return 'FINALIZE'
    if re.search(r'recommend.*(?:deck|list)|actually play|specific cards|exact cards|quantit|cut and add|remov.*add|cards.*change|changes concrete|(?:exact|specific) changes|replace.*(?:cards?|slots?|them|these|those)|cards?.*replace|what comes out.*what goes in|exactly.*(?:comes out|goes in)',q): return 'RECOMMEND'
    if re.search(r'\bshell\b|core look|draft',q): return 'DRAFT'
    return 'EXPLORE'


def printed(raw):
    return {k:raw[k] for k in ('id','name','category','hp','stage','types','suffix','legal','evolveFrom','attacks','abilities','effect','energyType','rarity') if k in raw}


class Resolver:
    def __init__(self, collection, path):
        self.collection=collection
        self.provider=DeckProvider(collection)
        self.records=self.provider.records
        self.path=path
        self.index=None
        self.allowed=None

    def resolve(self, candidate, active=None, *, generated=False):
        if generated:return self.resolve_functional(candidate)
        if candidate.candidate_id:return None,'candidate_id_requires_generated_sandbox',[]
        if candidate.printing_id:
            record=self.records.get(candidate.printing_id)
            matches=[record] if record else []
            mismatch=bool(record and candidate.name and normalized_name(record['card']['name'])!=normalized_name(candidate.name))
            if mismatch:return None,'name_printing_mismatch',[]
        else:
            name=normalized_name(candidate.name)
            energy=BASIC_NAMES.get(name)
            matches=[r for r in self.records.values() if r.get('game')!='pocket' and
                (normalized_name(r['card']['name'])==name or energy and deck_identity(r)=='deck-basic-energy:'+energy)]
        groups={}
        for record in matches: groups.setdefault(deck_identity(record),[]).append(record)
        if active and not candidate.printing_id:
            present={e['identity'] for e in active['entries']}
            chosen={k:v for k,v in groups.items() if k in present}
            if chosen: groups=chosen
        legal={k:v for k,v in groups.items() if self.provider.get(k)['card'].get('legal',{}).get('standard') is True}
        if len(groups)>1 and legal: groups=legal
        if len(groups)!=1:
            options=[self.view(sorted(v,key=lambda r:r['card']['id'])[0]) for _,v in sorted(groups.items())][:5]
            return None,'ambiguous' if groups else 'unresolved',options
        key,records=next(iter(groups.items()))
        # Reuse the established functional group; never equate cards by name alone.
        equivalents=[self.records[p] for p in self.provider.groups[key]]
        legal_printings=[r for r in equivalents if r.get('game')!='pocket' and r['card'].get('legal',{}).get('standard') is True]
        record=sorted(legal_printings or records,key=lambda r:r['card']['id'])[0]
        canonical=self.provider.get(key)
        standard=canonical['card'].get('legal',{}).get('standard')
        state='resolved' if standard is True and record.get('game')!='pocket' else 'illegal' if standard is False or record.get('game')=='pocket' else 'unknown_legality'
        return record,state,[]

    def resolve_functional(self,candidate):
        if candidate.candidate_id is not None:
            key=candidate.candidate_id
            if self.allowed is None or key not in self.allowed:
                return None,'outside_candidate_sandbox',[]
            item=self.provider.functional.get(key)
            if not item:return None,'unresolved_candidate_id',[]
            if item['standard']!=1:return None,'illegal',[]
            record=self.provider.functional_record(key)
            if candidate.name and normalized_name(candidate.name)!=normalized_name(record['card']['name']):
                return None,'candidate_name_mismatch',[]
            return record,'resolved',[]
        hint=self.records.get(candidate.printing_id)
        name=candidate.name or (hint['card']['name'] if hint else '')
        keys=self.provider.candidates(name) if name else []
        energy=BASIC_NAMES.get(normalized_name(name))
        if energy and 'deck-basic-energy:'+energy in self.provider.functional:keys=['deck-basic-energy:'+energy]
        legal=[key for key in keys if self.provider.functional[key]['standard']==1]
        if not legal:
            record=self.provider.functional_record(keys[0]) if len(keys)==1 else None
            state='illegal' if keys and all(self.provider.functional[k]['standard']==0 for k in keys) else 'unknown_legality' if keys else 'unresolved'
            if not keys and hint and candidate.name:state='name_printing_mismatch'
            return record,state,[]
        if len(legal)>1:
            # A valid same-name printing is a disambiguation hint, never authority.
            hinted=self.provider.printing_map.get(candidate.printing_id)
            if hint and normalized_name(hint['card']['name'])==normalized_name(name) and hinted in legal:legal=[hinted]
            elif candidate.role:
                role=normalized_name(candidate.role)
                matched=[]
                for key in legal:
                    raw=self.provider.functional_record(key)['card']
                    components=[v.get('name','') for field in ('attacks','abilities') for v in raw.get(field,[])]
                    if any(re.search(r'(?<!\w)'+re.escape(normalized_name(v))+r'(?!\w)',role) for v in components if v):matched.append(key)
                if len(matched)==1:legal=matched
        if len(legal)!=1:return None,'ambiguous',[self.view(self.provider.functional_record(k)) for k in legal[:5]]
        return self.provider.functional_record(legal[0]),'resolved',[]

    def view(self, record):
        raw=record['card'];key=deck_identity(record)
        return dict(card_id=key,printing_id=raw['id'],canonical_name=raw['name'],category=raw.get('category'),
            standard=self.provider.get(key)['card'].get('legal',{}).get('standard'),printed=printed(raw),
            checked_at=record.get('checked_at'),source='TCGdex',content_hash=digest(raw))

    def alternatives(self, role, original=None, *, exclude_ace=False):
        if not role and original is None:return []
        from .alternative_retrieval import RetrievalIndex
        if self.index is None:
            if self.allowed is not None:
                from .agent_deck_sandbox import legal_pool,retrieval
                self.index=retrieval([r for r in legal_pool(self.path) if r['functional_id'] in self.allowed])
            else:self.index=RetrievalIndex.from_database(self.path)
        # Accepted retrieval supplies mechanical candidates, never a strategic verdict.
        lookups=[('same_role',role)] if role else []
        if original:
            effects=[c.get('effect','') for k in ('abilities','attacks') for c in original['card'].get(k,[])]
            effects += [original['card'].get('effect','')]
            lookups += [('same_effect',s) for s in effects if s]
        q=role.casefold()
        aliases=[]
        if 'recover' in q:aliases=['recover Pokémon from discard pile','energy recovery']
        elif 'draw' in q:aliases=['draw']
        elif 'devol' in q:aliases=['devolution']
        elif 'mill' in q:aliases=['mill my opponent']
        lookups += [('same_function',q) for q in aliases]
        results=[];seen=set()
        for tier,query in lookups[:5]:
            for hit in self.index.search(query[:1000],limit=10)['results']:
                printing=hit['representative']['printing'];record,state,_=self.resolve(Candidate(printing_id=printing),generated=True)
                if state!='resolved':continue
                if not record:continue
                key=deck_identity(record);raw=record['card']
                if exclude_ace and 'ACE SPEC' in raw.get('rarity','').upper():continue
                if key in seen or original and key==deck_identity(original):continue
                if self.provider.get(key)['card'].get('legal',{}).get('standard') is not True:continue
                if 'draw' in q and re.search(r'single.prize|not.*two prizes|won.t.*two prizes',q):
                    if raw.get('category')!='Pokemon' or raw.get('suffix') or re.search(r'\b(?:ex|V|VMAX|VSTAR|GX)\b',raw['name']):continue
                if re.search(r'low.commitment',q) and raw.get('category')=='Pokemon' and raw.get('stage')!='Basic':continue
                seen.add(key);results.append(dict(**self.view(record),tier=tier,
                    tradeoff='Mechanical candidate, not a proven equivalent; compare the printed conditions, setup and engine fit.'))
                if len(results)==3:return results
        return results


def diagnostics(rows):
    """Printed-only advisory checks, no simulated Energy engine or matchup rating."""
    notes=[];names={normalized_name(r['canonical_name']) for r in rows}
    energy={}
    special=False
    for row in rows:
        key=row['card_id']
        if key.startswith('deck-basic-energy:'):energy[key.split(':',1)[1]]=energy.get(key.split(':',1)[1],0)+row['quantity']
        elif row['category']=='Energy':special=True
    for row in rows:
        raw=row['printed'];name=row['canonical_name']
        if raw.get('evolveFrom') and normalized_name(raw['evolveFrom']) not in names:
            notes.append(f"{name}'s printed evolution predecessor {raw['evolveFrom']} is absent. Check the evolution plan or an explicit alternate route; this is a strategic warning, not a legality failure.")
        for component in raw.get('abilities',[]):
            text=component.get('effect','')
            if re.search(r'(?:Darkness|\{D\}) Energy attached',text,re.I) and not energy.get('Darkness'):
                notes.append(f"{name} / {component.get('name','Ability')}: no Basic Darkness source is present for the printed attachment condition. {'Special Energy compatibility needs review.' if special else 'No usable Darkness source is established.'} Add a compatible source or replace this role.")
        for attack in raw.get('attacks',[]):
            cost=attack.get('cost',[])
            if len(cost)>sum(energy.values()) and not special:
                notes.append(f"{name} / {attack.get('name','attack')} has a printed cost of {len(cost)} Energy, above this list's {sum(energy.values())} Basic Energy cards. Review the Energy package or an explicit cost-reduction route.")
    return list(dict.fromkeys(notes))[:12]


def evaluate(proposal, premises, sources, request, envelope, *, consensus_ids=()):
    from .agent_context_sources import SnapshotCards, SnapshotCollection, stamp
    report=dict(version='pokelab-proposal-v1',status='PROPOSED',lifecycle=envelope['lifecycle'],
        format=envelope.get('build_constraints',{}).get('format','standard'),kind=proposal.kind if proposal else 'premises',name=proposal.name if proposal else '',
        deck_id=None,source_revision=request.revision if request.include_deck else None,
        source_content_hash=None,validation_status='UNRESOLVED',legality_status='UNRESOLVED',
        resolution_status='RESOLVED',cards=[],adds=[],removes=[],unresolved=[],premises=[],
        total_cards=0,hard_validation=[],strategic_diagnostics=[],repair_notes=[],alternatives=[],
        rationale=proposal.rationale if proposal else '',writes_performed=False)
    if proposal and proposal.kind=='list' and envelope.get('candidate_sandbox'):report['candidate_sandbox']=envelope['candidate_sandbox']
    if proposal and proposal.kind=='list':
        report.update({k:v for k,v in envelope.get('current_generated_deck',{}).items() if k in ('build_mode','generation_source','consensus_status','fallback_reason','requested_core_ids') and v is not None})
    rejected=set();new_evidence=[]
    with sources.snapshot() as (dbs,errors):
        if 'cards' in errors:
            report['repair_notes'].append('Local card data is unavailable. Keep this as a concept; no concrete list can be verified yet.')
            return report,new_evidence,{p.name for p in premises}
        cards=SnapshotCards(sources.paths['cards'],dbs['cards'])
        # catalog() is read-only; collection tables are not required to resolve facts.
        collection=SnapshotCollection(cards,sources.paths['collection'],dbs.get('collection'))
        resolver=Resolver(collection,sources.paths['cards'])
        if proposal and proposal.kind=='list' and envelope.get('candidate_sandbox'):
            from .agent_deck_sandbox import candidate_key
            resolver.allowed={candidate_key(r) for r in envelope['candidate_sandbox']['candidates']}
            # Server-only deterministic baseline and retained artifact identities
            # are authority, not additional model exploration candidates.
            resolver.allowed.update(consensus_ids)
            resolver.allowed.update(r['candidate_id'] for r in envelope.get('current_generated_deck',{}).get('cards',[]))
        active=None
        if request.include_deck:
            row=None if 'workspace' in errors else dbs['workspace'].execute('SELECT revision,document FROM workspace WHERE id=1').fetchone()
            if row is None or row['revision']!=request.revision:
                report.update(validation_status='STALE',legality_status='UNRESOLVED')
                report['repair_notes'].append('The active deck changed while I was considering this. These changes are not validated against the current revision; review the new snapshot first.')
                return report,new_evidence,{p.name for p in premises}
            active=json.loads(row['document']);check_allocations(active)
            report.update(deck_id=active['id'],source_content_hash=digest(active))
        if envelope.get('card_source_stamp')!=digest(stamp(sources.paths['cards'])):
            report['repair_notes'].append('Card data changed during this response; concrete recommendations need a fresh snapshot.')
            report['validation_status']='STALE'
            return report,new_evidence,{p.name for p in premises}

        def evidence(record):
            raw=record['card'];item=dict(id='card-'+digest(raw)[:24],kind='fact',title=raw['name'],printing=raw['id'],
                value=printed(raw),source='TCGdex',checked_at=record.get('checked_at'),content_hash=digest(raw))
            if not any(e['id']==item['id'] for e in new_evidence):new_evidence.append(item)

        def resolve(candidate, cutting=False):
            record,state,choices=resolver.resolve(candidate,active if cutting else None,generated=bool(proposal and proposal.kind=='list' and not cutting))
            # Exact engine printing requirements are local authority, never a
            # provider's printing hint. Keep the established functional group.
            if record and state=='resolved' and proposal and proposal.kind=='list' and not cutting:
                required=next((r for r in envelope.get('engine_plan',{}).get('required_components',[]) if r['candidate_id']==candidate.candidate_id and r.get('exact_printing')),None)
                if required:
                    exact=resolver.records.get(required['printing_id'])
                    if exact and resolver.provider.printing_map.get(required['printing_id'])==candidate.candidate_id and exact['card'].get('legal',{}).get('standard') is True:
                        record=dict(exact,deck_functional_id=candidate.candidate_id)
                    else:record=None;state='required_engine_printing_unavailable'
            sandbox=envelope.get('candidate_sandbox') if proposal and proposal.kind=='list' and not cutting else None
            if sandbox and state=='resolved' and deck_identity(record) not in resolver.allowed:
                record=None;state='outside_candidate_sandbox';choices=[]
            if record:evidence(record)
            if state!='resolved' and not (cutting and record is not None and state in ('illegal','unknown_legality')):
                label=candidate.name or candidate.role or 'Unresolved slot'
                rejected.add(candidate.name)
                report['unresolved'].append(dict(name=label,candidate_id=candidate.candidate_id,quantity=candidate.quantity,role=candidate.role,state=state))
                if len(report['alternatives'])<8:
                    options=choices or resolver.alternatives(candidate.role,record)
                    if sandbox:options=[r for r in options if r['card_id'] in resolver.allowed]
                    report['alternatives'].append(dict(for_card=label,role=candidate.role,candidates=options))
                report['repair_notes'].append(f"{label}: {'several different printed versions match; choose the intended one' if state=='ambiguous' else 'not established as a current legal card for this role'}. Keep the role; review the local alternatives instead of treating this as finished.")
            return record,state

        for premise in premises:
            record,state=resolve(Candidate(name=premise.name,printing_id=premise.printing_id))
            entry=dict(name=premise.name,status=state,card=resolver.view(record) if record else None)
            if record and premise.expected_text:
                text=' '.join(c.get('effect','') for k in ('attacks','abilities') for c in record['card'].get(k,[]))+' '+record['card'].get('effect','')
                if normalized_name(premise.expected_text) not in normalized_name(text):
                    entry['status']='corrected';rejected.add(premise.name)
                    report['repair_notes'].append(f"I was relying on unverified text for {premise.name}. The local printed effect below is the basis to use instead; the dependent plan needs reconsideration.")
            report['premises'].append(entry)

        if not proposal:
            report['validation_status']='REVIEWED';return report,new_evidence,rejected
        document=deepcopy(active) if proposal.kind=='diff' and active else dict(id='proposal',name=proposal.name,format='standard',entries=[],has_saved=True,dirty=True)
        if proposal.kind=='diff' and active is None:
            report['hard_validation'].append('A proposed change needs the exact active deck revision. No cuts or additions were applied.')
        if (proposal.kind=='list' and (proposal.adds or proposal.removes)) or (proposal.kind=='diff' and proposal.cards):
            report['hard_validation'].append('The proposal mixes list and change formats. Keep the concept, but separate the proposed list from add/cut instructions.')
        added_keys=set()
        if proposal.kind=='diff':
            for addition in proposal.adds:
                record,_,_=resolver.resolve(addition)
                if record:added_keys.add(deck_identity(record))
        for candidate in proposal.removes if proposal.kind=='diff' and active else ():
            record,state=resolve(candidate,True)
            if not record:continue
            key=deck_identity(record);entry=next((e for e in document['entries'] if e['identity']==key),None)
            original=next((e for e in active['entries'] if e['identity']==key),None)
            valid=entry is not None and entry['quantity']>=candidate.quantity and key not in added_keys
            if key in added_keys:report['hard_validation'].append(f'{record["card"]["name"]}: a cut cannot cancel an addition in the same proposal.')
            report['removes'].append(dict(**resolver.view(record),quantity=candidate.quantity,current_quantity=original['quantity'] if original else 0,validated=valid))
            if not valid:
                rejected.update((candidate.name,record['card']['name']))
                report['hard_validation'].append(f"I cannot cut {candidate.quantity} {candidate.name}: the source revision has {original['quantity'] if original else 0}, or earlier proposed cuts already use them.")
                report['repair_notes'].append('Choose a cut from the actual source list; no alternative cut has been silently substituted.')
                alternatives=[dict(card_id=e['identity'],name=e.get('name'),current_quantity=e['quantity']) for e in active['entries']][:8]
                report['alternatives'].append(dict(for_card=candidate.name,role='choose a cut from the source revision',source_candidates=alternatives))
                continue
            left=candidate.quantity
            for allocation in list(entry['allocations']):
                take=min(left,allocation['quantity']);allocation['quantity']-=take;left-=take
                if not allocation['quantity']:entry['allocations'].remove(allocation)
                if not left:break
            entry['quantity']-=candidate.quantity
            if not entry['quantity']:document['entries'].remove(entry)
        for candidate in proposal.cards if proposal.kind=='list' else proposal.adds:
            record,state=resolve(candidate)
            if record is None or state!='resolved':continue
            key=deck_identity(record);raw=record['card'];view=resolver.view(record)
            original=next((e for e in (active or {}).get('entries',[]) if e['identity']==key),None)
            if proposal.kind=='diff':report['adds'].append(dict(**view,quantity=candidate.quantity,current_quantity=original['quantity'] if original else 0,role=candidate.role))
            entry=next((e for e in document['entries'] if e['identity']==key),None)
            if entry is None:
                entry=dict(identity=key,name=raw['name'],category=raw['category'],quantity=0,allocations=[]);document['entries'].append(entry)
            variants=variant_names(raw,());variant='normal' if 'normal' in variants else sorted(variants)[0]
            allocation=next((a for a in entry['allocations'] if a['printing_id']==raw['id'] and a['variant']==variant),None)
            if allocation is None:allocation=dict(printing_id=raw['id'],variant=variant,quantity=0);entry['allocations'].append(allocation)
            allocation['quantity']+=candidate.quantity;entry['quantity']+=candidate.quantity
        for entry in document['entries']:
            record=resolver.records.get(entry['allocations'][0]['printing_id'])
            if record:
                if proposal.kind=='list':record=dict(record,deck_functional_id=entry['identity'])
                row=dict(**resolver.view(record),quantity=entry['quantity'])
                if proposal.kind=='list':row['candidate_id']=entry['identity']
                report['cards'].append(row)
        for change in (*report['adds'],*report['removes']):
            change['resulting_quantity']=sum(e['quantity'] for e in document['entries'] if e['identity']==change['card_id'])
        document['has_saved']=report['lifecycle'] in ('RECOMMEND','FINALIZE')
        validation=Decks(collection,sources.paths['workspace']).validation(document)
        report['hard_validation']+=validation['reasons']+validation['unknown']
        report['limitations']=validation['limitations'];report['total_cards']=validation['total']
        report['category_subtotals']={category:sum(r['quantity'] for r in report['cards'] if r['category']==category) for category in ('Pokemon','Trainer','Energy')}
        if proposal.kind=='list':
            from .agent_deck_sandbox import accounting,construction_violations
            report['accounting']=accounting(report)
            report['construction_violations']=construction_violations(report['cards'])
        report['strategic_diagnostics']=diagnostics(report['cards'])
        required=envelope.get('generation',{}).get('requested_core_ids',[])
        if required and not set(required)<={r.get('candidate_id') for r in report['cards']}:
            report['hard_validation'].append('The requested legal core must remain in the custom build.')
        report['resolution_status']='UNRESOLVED' if report['unresolved'] else 'RESOLVED'
        report['legality_status']='INVALID' if validation['reasons'] else 'UNKNOWN' if validation['unknown'] or report['unresolved'] else 'INCOMPLETE' if validation['total']!=60 else 'LEGAL_SUPPORTED_CHECKS'
        report['validation_status']='NEEDS_REPAIR' if report['hard_validation'] or report['unresolved'] else 'PARTIAL' if validation['total']!=60 else 'VALIDATED'
        if envelope.get('engine_plan'):
            from .professor_engine_plan import enforce
            enforce(report,envelope['engine_plan'])
        if report['lifecycle']=='DRAFT' and validation['total']<60:
            report['repair_notes'].append('This is a partial shell, not a finished 60. Unresolved roles are deliberate slots until a later finalize request.')
        if validation['reasons']:
            report['repair_notes'].append('The concept can continue. Resolve the construction issues below before calling this a finished list; strategic warnings remain separate.')
        ace=[r for r in report['cards'] if 'ACE SPEC' in r['printed'].get('rarity','').upper()]
        if sum(r['quantity'] for r in ace)>1:
            keep=ace[0]
            anchor=next((c for c in (*proposal.cards,*proposal.adds) if c.name==keep['canonical_name'] or c.printing_id==keep['printing_id']),None)
            reason=f"to preserve the proposed {anchor.role} role" if anchor and anchor.role else 'as the first proposed anchor, subject to your strategic priorities'
            report['repair_notes'].append(f"Keep one {keep['canonical_name']} {reason}; replace the other ACE SPEC slots while preserving their roles. This is a proposed choice, not a silent list edit.")
            for row in ace[1:]:
                candidate=next((c for c in (*proposal.cards,*proposal.adds) if c.name==row['canonical_name'] or c.printing_id==row['printing_id']),None)
                options=resolver.alternatives(candidate.role if candidate else '',resolver.records[row['printing_id']],exclude_ace=True)
                report['alternatives'].append(dict(for_card=row['canonical_name'],role=candidate.role if candidate else '',candidates=[r for r in options if 'ACE SPEC' not in r['printed'].get('rarity','').upper()]))
        return report,new_evidence,rejected


def quantity_claim(text):
    """Keep model arithmetic out of the exact-diff rationale channel only."""
    return bool(re.search(r'\d|\b(?:currently|already|resulting|total|copies|another)\b|\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:copies|cards|energy|slots)\b',text,re.I))
