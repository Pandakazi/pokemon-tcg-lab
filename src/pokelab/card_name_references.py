"""Contextual exact-printing previews; catalog matches never establish card facts."""
import json
import re

from pydantic import BaseModel, ConfigDict, Field
from .standard_format import printing_legal, VERSION
from .library_identity import library_signature


class CardReferenceQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=24000)
    printings: tuple[str, ...] = Field(default=(), max_length=120)


# These names are also ordinary words. Casing alone is not an entity annotation.
COMMON_WORD_NAMES = frozenset(('will', 'judge', 'switch', 'copycat', 'boss', 'energy', 'item', 'stadium', 'supporter'))


def contextual_name(text, name, ids):
    matches = list(re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text, re.I))
    if name.casefold() not in COMMON_WORD_NAMES:
        return matches
    return [m for m in matches if
        re.search(r'(?:card|supporter|trainer|play|playing|use|using|add|include|remove)\s+["`*]*$', text[max(0,m.start()-35):m.start()], re.I)
        or any(re.match(r'\s*\(' + re.escape(p) + r'\)', text[m.end():], re.I) for p in ids)]


def named_card_references(db, text, deck_printings=(), evidence_printings=()):
    groups = {}
    for row in db.execute("SELECT id,name,raw,game,checked_at FROM cards WHERE game='tcg' AND instr(?,name_fold)>0 ORDER BY length(name) DESC,name,id", (text.casefold(),)):
        if row['name'].casefold() not in text.casefold():
            continue
        groups.setdefault(row['name'].casefold(), []).append(row)
    occupied = []; result = []
    for rows in groups.values():
        name = rows[0]['name']; ids = [r['id'] for r in rows]
        spans = [(m.start(),m.end()) for m in contextual_name(text,name,ids)
            if not any(m.start()<end and m.end()>start for start,end in occupied)]
        if not spans:
            continue
        occupied.extend(spans)
        candidates=[]
        for row in rows:
            raw=json.loads(row['raw'])
            standard=printing_legal(raw,row['game'],basic=library_signature(raw).startswith('library-basic-energy:'))
            candidates.append(dict(printing=row['id'],name=raw['name'],category=raw.get('category'),
                trainer_type=raw.get('trainerType'),standard=standard,
                set_name=raw.get('set',{}).get('name'),collector_number=raw.get('localId'),
                checked_at=row['checked_at'],legality_policy=VERSION))
        explicit=[c for c in candidates if re.search(r'(?<!\w)'+re.escape(c['printing'])+r'(?!\w)',text,re.I)]
        in_deck=[c for c in candidates if c['printing'] in deck_printings]
        # Explicit IDs disambiguate only when their local format status is verified,
        # or when identifying an actual allocation (which may itself be illegal).
        hinted=[c for c in candidates if c['printing'] in evidence_printings]
        chosen=([c for c in explicit if c['standard'] is True or c['printing'] in deck_printings]
            if explicit else in_deck or [c for c in (hinted or candidates) if c['standard'] is True])
        resolution=('unresolved_legality' if not chosen else 'active_deck' if in_deck and not explicit
            else 'explicit_printing' if explicit else 'verified_standard')
        result.append(dict(name=name,candidates=chosen[:40],total=len(chosen),resolution=resolution))
        if len(result)==64:
            break
    return dict(references=result)
