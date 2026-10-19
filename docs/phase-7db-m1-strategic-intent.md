# Phase 7D-B, Milestone 1 — Strategic Intent Preservation

Local-only implementation. Milestones 2–7 are not implemented or authorized by
this change. No provider settings, ranking weights, discovery taxonomy, gameplay
rules, persistent storage, deck allocation semantics, or remote refs change.

## Before and after

Previously, a new build could clear the selected printing and prior discussion
before resolving “this type of engine”; “lets build one” entered exploration.
Now the conversation boundary resolves the referent first and passes a bounded
`strategic_intent` record into the existing construction pipeline. The original
user question, recent user requests, explicit constraints, exact requested card,
and relevant locally printed components remain available after history isolation.

`discussion_subject` and `strategic_intent` live only in the existing process-local
conversation store (same 30-minute idle expiry and 32-session limit). Discussion
is limited to six user requests; independent explicit constraints have a 12KB
subject budget. Overflow asks the user to restate requirements instead of silently
dropping them. No Phase 7D-A persistence or new databases are introduced.

Accepted answer text can identify a locally printed component by name; its effect
is always re-read from the catalog. Provider prose never supplies authoritative
mechanics or deck entries. Named printed attacks/abilities can also disambiguate
a legal gameplay identity without a selected card. Ambiguous references ask for
the exact card. Generic new named builds retain the existing novice and consensus
paths and do not inherit an unrelated prior engine.

An explicit engine objective uses the existing custom construction path rather
than silently substituting a consensus list. Requested core identity checks remain
in force. Supporting cards in Active Deck scope do not become mandatory cores.
Expanded referent requests are explained as unsupported rather than relabelled
Standard. Existing generated artifacts, proposal application, and workspace
revisions retain their original ownership and validation boundaries.

## Files and integration

- `agent_strategic_intent.py`: read-only local referent lookup and bounded capture.
- `agent_conversation.py`: bind before isolation; retain process-local intent;
  include intent in provider context and downstream generated-deck discussion.
- `agent_build_core.py`: retain exact reference printing alongside functional core.
- `agent_consensus.py`: recognize explicit “let’s build one” confirmations.
- `agent_generation.py`: retain intent through local generation outcomes; route
  explicitly requested engines to the existing custom path.
- `agent_custom_build.py`: include intent in the existing serialization-repair
  packet; construction repair also receives the first build's captured intent.
- `test_agent_strategic_intent.py`: production orchestration with fake providers.

## Limits and next milestones

This establishes intent, not a general engine planner or rules verifier. Explicit
constraints are preserved as user text; they are not all enforced by deterministic
validators. Multiple discussed components may be supplied as context without
claiming that all form one verified engine. Candidate coverage, synergy ranking,
attachment simulation, setup probabilities, and strategic engine validation remain
future milestones. Canonical printing selection for deck artifacts is unchanged;
the exact source printing is retained in intent and evidence, not an allocation
rewrite. Context overflows remain explicit failures under existing budget checks.

The active checkout contains no Phase 7D-A Deck Profile/Coach/Test implementation;
this change does not create or replace that separate workstream.

## Validation

Focused mocked-provider suites cover the original Volcanion conversational
reference, generic non-Volcanion counterparts, exact mechanic lookup, missing
referents, subject switching, named-build isolation, Standard scope, consensus,
budget refusal, generated-deck discussion, repair, and proposal application. Store
snapshot assertions establish read-only deck/collection behavior.

## Milestone 1 corrective acceptance

The initial implementation covered “lets build one” but missed “Lets build a deck
around this mechanic!” and a prefaced multi-sentence Standard-build instruction.
`agent_build_intent.py` now provides shared clause-level command detection for
build routing and lifecycle classification. Polite and conversational prefixes,
commands after prefaces, and construct/assemble/put-together variations are
supported. Hypothetical, explanatory, and negated clauses do not request a build.
Draft intent still precedes complete construction; existing-deck modification and
proposal application retain their established paths. Later intended edits do not
turn an immediate build into a modification of an existing deck.

`bind` uses the identified command rather than the first sentence. A generic build
continues a captured strategic subject; a named different build does not inherit
the old engine. After an unrelated named build, a generic continuation uses that
new core, not the previous discussion. Finalization paths carry existing intent,
or bind a discussed card when no generated artifact exists. Intent survives both
serialization and completion repair without altering their reliability policy.

Acceptance tests use these exact requests independently and sequentially:

1. “Build me a deck that revolves around this type of engine.”
2. “Lets build a deck around this mechanic!”
3. “OK lets do it. Build me a standard deck and then we can look at what to add or remove”

For each, fake-provider production orchestration checks mandatory `me01-025`
identity, Backfire's local Energy-return text, original objective, and prior user
constraints. Each request also exercises both existing repair paths. No passing
result is inferred merely from selected-card evidence or a successful HTTP status.
Historical live executions remain unverified because access logs lack request
bodies and provider envelopes. This correction does not implement Milestone 2.

Prefaces mentioning old cards are excluded from new core selection when the
actual command names a different build. The original message remains in
`user_question`; legacy novice introductions such as “I like Gengar, build me
something” keep their named context. Normalized short confirmations continue the
existing gameplay choice. These remain bounded language rules, not a general
natural-language interpreter or proof of engine functionality.

Final verification passed 85 intent/core-choice checks, with related routing,
proposal, conversation, repair, consensus-authority, context-budget, and API
suites also passing. Read-only real-catalog checks confirmed that all three exact
requests bind `me01-025`, Backfire, and the retained constraints as FINALIZE builds.
No live provider execution, commits, or remote-ref mutation occurred.
