"""Shared explicit construction-command detection, not strategic interpretation."""
import re


def command(question):
    """Recognize instructions by clause; never treat a hypothetical as an action."""
    text=question.casefold().replace('’', "'")
    for clause in re.split(r'[.!?;\n]|,\s*(?=(?:please|can you|could you|would you|build|create|make)\b)',text):
        clause=clause.strip()
        if re.match(r"(?:how|why|what|when|where|whether|should|explain|discuss|compare|thinking|before|if|don't|do not|not ready)\b",clause):continue
        match=re.match(r"(?:(?:ok(?:ay)?|yes|sure|great|alright|all right|sounds good|go ahead|now|then|please)[, :]*\s*)*(?:(?:let'?s|let us|(?:can|could|would) (?:you|we))\s+)?(?P<verb>build|create|make|construct|assemble|put together)\b(?P<body>.*)",clause)
        if not match:continue
        body=match['body'].strip()
        if re.search(r"\b(?:those|these|the proposed|the|your) (?:changes|recommendations)\b",body):continue
        if match['verb']=='make' and not re.search(r'\b(?:deck|list|around|one)\b',body):continue
        if re.match(r'(?:it |this |that )?(?:better|more|less)\b',body):continue
        return match['verb']+' '+body
    if re.search(r'^\s*I want\b.*\bdeck\b',question,re.I):return question
    if re.search(r'^\s*I (?:like|love)\b.+[,;]\s*(?:build|make|create)\b',question,re.I):return question
    return None


def current_command(question):
    value=command(question)
    return re.split(r'\b(?:and then|then|after that|later)\b',value,maxsplit=1)[0].strip() if value else None


def generic(question):
    """A deck request without a named target may continue the current concept."""
    value=current_command(question)
    return bool(value and re.match(r'^(?:build|create|make|construct|assemble|put together)\s+(?:(?:me|us)\s+)?(?:(?:a|an|the)\s+)?(?:(?:standard|legal|complete|60.card)\s+)*(?:deck|list)\s*(?:$|(?:without|avoid|exclude|only|while)\b)',value))
