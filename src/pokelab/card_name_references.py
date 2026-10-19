"""Local artwork references for prose; never evidence or a card/rules authority."""
import json
import re

from pydantic import BaseModel, ConfigDict, Field


class CardReferenceQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=24000)


def named_card_references(db, text):
    groups = {}
    # No Standard restriction: an answer can name rotated Stadiums/Supporters.
    for row in db.execute("SELECT id,name,name_fold FROM cards WHERE game='tcg' AND instr(?,name_fold)>0 ORDER BY length(name) DESC,name,id", (text.casefold(),)):
        groups.setdefault(row['name_fold'], {'name': row['name'], 'ids': []})['ids'].append(row['id'])
    occupied = []; result = []
    for group in groups.values():
        matches = list(re.finditer(r'(?<!\w)' + re.escape(group['name']) + r'(?!\w)', text, re.I))
        spans = [(m.start(), m.end()) for m in matches if not any(m.start() < end and m.end() > start for start, end in occupied)]
        if not spans:
            continue
        occupied.extend(spans)
        # An explicit printing in prose wins; otherwise the preview is a labelled
        # catalog match, not a claim that the Agent cited this exact printing.
        ids = sorted(group['ids'], key=lambda key: (not bool(re.search(r'(?<!\w)' + re.escape(key) + r'(?!\w)', text, re.I)), key))
        candidates = []
        for printing in ids[:40]:
            row = db.execute('SELECT raw FROM cards WHERE id=?', (printing,)).fetchone()
            raw = json.loads(row['raw'])
            candidates.append(dict(printing=printing, name=raw['name'], category=raw.get('category'), trainer_type=raw.get('trainerType'), standard=raw.get('legal', {}).get('standard'), set_name=raw.get('set', {}).get('name', raw.get('set', {}).get('id'))))
        result.append(dict(name=group['name'], candidates=candidates, total=len(ids)))
        if len(result) == 64:
            break
    return dict(references=result)
