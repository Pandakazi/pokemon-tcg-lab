"""Product capacity policy. Bytes are UTF-8 admission bounds, never token counts.

Qualification remains frozen in agent_qualification_config. Profiles are ceilings,
not retrieval targets. No prompt padding, candidate expansion or ranking changes.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Capacity:
    name: str
    context_bytes: int
    input_bytes: int
    output_tokens: int
    answer_bytes: int
    response_bytes: int


# A separate generous byte guard accommodates UTF-8 and structured prose. Tokens
# are enforced independently by the provider. Wire JSON may escape every byte.
STANDARD = Capacity('standard', 128*1024, 192*1024, 8192, 128*1024, 1024*1024)
DEEP = Capacity('deep', 256*1024, 384*1024, 16384, 256*1024, 2*1024*1024)
# Transaction bounds remain separate from explanation bytes and output tokens.
ACTION_BYTES = 32*1024
COMPLETION_BYTES = 8192  # At most eight addition entries, not a whole deck.
PROFILES = {p.name: p for p in (STANDARD, DEEP)}


def capacity(workload='standard'):
    """Only approved fixed profiles; callers cannot inject arbitrary ceilings."""
    if not isinstance(workload, str) or workload not in PROFILES:
        raise ValueError('Unknown capacity workload')
    return PROFILES[workload]


def workload(scope='conversation'):
    # Existing explicit research modes, not words in untrusted user/card text.
    return DEEP if scope in ('active_deck_research', 'card_pool_research') else STANDARD


@dataclass(frozen=True)
class ModelCapacity:
    input_tokens: int
    output_tokens: int
    source: str


# Exact model IDs only. Verified 2026-10-15: authenticated Gemini models.get and
# official OpenAI model documentation. Unknown models require qualification before
# expanded product traffic; no family-prefix or provider-wide capacity guesses.
MODEL_CAPACITIES = {
    ('gemini', 'gemini-3.5-flash-lite'): ModelCapacity(1048576, 65536,
        'https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite'),
    ('openai', 'gpt-4.1-mini'): ModelCapacity(1047576, 32768,
        'https://developers.openai.com/api/docs/models/gpt-4.1-mini'),
}


def provider_budget_error(selection, profile, input_bytes, output_tokens, schema_bytes=0):
    limits = MODEL_CAPACITIES.get((selection.provider, selection.model))
    if limits is None:
        return 'model_capacity_unverified'
    if output_tokens > limits.output_tokens:
        return 'model_output_budget_exceeded'
    # Conservative text-token upper bound for these verified byte-token models.
    # Include serialized schema + framing reserve + requested output, rather than
    # pretending bytes/4 is an accurate tokenizer or assuming a shared window.
    if input_bytes + schema_bytes + 1024 + output_tokens > limits.input_tokens:
        return 'model_input_budget_exceeded'
    return None
