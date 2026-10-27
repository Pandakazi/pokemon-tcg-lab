# Professor M1–M6 and persistent-context audit

Audit date: 2026-10-20. Checkout: `work/phase5`, branch `laptop-test-2026-10-19`, HEAD `1e63907126fdf1d36a62d3756c3e51539c3be797`, plus the existing uncommitted fixes. This is an audit and acceptance record, not certification or a new feature implementation.

## Decision

**The requested cross-chat Professor memory is missing.** M1–M6 implement session-local intent preservation, mechanical interpretation, relationship retrieval, discovery, evaluation and construction integration. They do not persist personal preferences, deck-specific objectives or conversation history for retrieval into a fresh chat.

The engine work has substantial passing offline coverage. That does not close the separate product goal that a new chat should not start from zero, prove competitive engine quality, or certify all of Phase 7D. No phase is newly certified by this audit. The approved hover refinement can close its own UI acceptance item.

## Scope, authority and evidence quality

Evidence was assessed in this order:

1. Explicit user instructions available in this task: “Everything else looks great”; “Hover over approved, conduct the audit”; and the clarification about retaining context so every new chat does not start from zero. The hover approval is explicit and recorded below. The broader positive comment is acceptance of the observed test, not an enumerated M1–M6 or phase sign-off.
2. Committed scope and certification documents: [README](../README.md), [7C.4](phase-7c4-conversation.md), [ADR 002](adr/002-conversation-first-evidence-underneath.md), [7C.5.1 factual hardening](phase-7c51-named-card-hardening.md), [7C.5.1 final PM remediation](phase-7c51-final-pm-remediation.md), and [7D-B M1](phase-7db-m1-strategic-intent.md).
3. Historical project staging evidence discovered through the prior implementation handoff, including the M2/M3 validation artifacts, M4 search comparison, M5 architecture comparison and the dated M6 implementation report. These describe intended scope and measured implementation; they are not human certification.
4. Current source, fixture annotations, production-path mock transports, fresh offline regression results and audit-only prompt-capture probes.

The original full user-authored M2–M6 milestone charter and a signed consolidated PM acceptance checklist were not found in the repo or the accessible relevant handoff history. The project mirror's `sources/` directory currently contains no reference files. Accordingly, the matrix verifies the bounded contracts recoverable from source, annotations and the M6 report; **completeness against an unseen original charter remains unclear**. No missing formal requirement is silently marked complete.

The report at the staging path below is headed “Phase 7D-B Milestone 6,” dated 2026-10-15, and explicitly says that it integrates M1–M5 and that M7 was not started. Its staged `professor_engine_plan.py`, `engine_discovery.py` and `engine_evaluation.py` match the current repo byte-for-byte. This is stronger implementation evidence than the HEAD commit title, but still not certification.

## Reconciliation of planning and certification

- [Phase 5](phase-5-deck-builder.md) and [post-Phase-6 deck integration](research-copy.md) were already accepted before this work. Search is polish on the certified Phase 2 surface; list hover/labels are polish on those existing deck surfaces.
- Phases 1–6, 6.5, 7A, 7B, [7C.1](phase-7c1-certification.md) and [7C.2](phase-7c2-certification.md) have historical certification records. Those records remain unchanged.
- The M1 document's “Milestones 2–7 are not implemented or authorized by this change” is scoped to that M1 change. Its later-milestone prose is a historical baseline, not an accurate consolidated inventory of today's checkout. Current code and the later M6 report establish M2–M6 implementation.
- The same M1 document explicitly excludes the separate **7D-A Deck Profile/Coach/Test workstream**. That is the nearest named planning reference for durable deck context; it does not supply a complete approved personal-memory specification.
- ADR 002's “PokéLab remembers” is explicitly a broader product direction. ADR 002 and 7C.4 explicitly exclude durable memory; 7C.4 says reload/restart/expiry can lose continuity. Their older capacity numbers are historical; current capacities live in `src/pokelab/agent_capacity.py`.
- 7C.5.1 documents end at “READY FOR PM LIVE QA,” not certified. This audit cannot upgrade that status from a broad positive comment.
- No authoritative M7 specification or authorization was found. Suggestions in the M6 report about target/timing, recurrence/recovery and broader measurements are review topics, not an invented M7 contract.

## Milestone matrix

Status vocabulary: **verified** means code plus the stated bounded offline behavior passed; **implemented but unverified** means code exists without the necessary acceptance evidence; **missing** means the requested path is absent; **unclear** means the authoritative requirement or decision is unavailable. None of these labels means “PM-certified.”

| Milestone and recoverable requirement | Implementation evidence | Current automated evidence | Human acceptance evidence | Remaining gaps and status |
|---|---|---|---|---|
| **M1 — Strategic intent preservation.** Bind “this engine/mechanic” before new-build isolation; preserve exact requested printing, user objective and constraints through construction/repair; unrelated builds must not inherit the previous engine. | [`agent_strategic_intent.py`](../src/pokelab/agent_strategic_intent.py) `capture/bind`; [`agent_build_intent.py`](../src/pokelab/agent_build_intent.py); [`agent_conversation.py`](../src/pokelab/agent_conversation.py); integration described in [M1 report](phase-7db-m1-strategic-intent.md). | **61 passed** in `tests/test_agent_strategic_intent.py`: independent/sequential construction, selected exact mechanic, serialization/completion repair, missing referent, subject switch, Expanded refusal and budget bounds. | No explicit milestone-level approval recovered. “Everything else looks great” covers the observed local test only. | **Verified for bounded session-local preservation.** Full PM acceptance and original charter completeness are unclear. Arbitrary natural-language constraints are retained, not universally enforced. Cross-chat retention is missing and outside this implemented M1 contract. |
| **M2 — Source-anchored mechanical interpretation.** Represent printed operations, costs, requirements, targets, usage/timing and unresolved clauses without treating them as executed gameplay. | [`mechanical_interpretation.py`](../src/pokelab/mechanical_interpretation.py), `Effect.interpret` in [`mechanics_discovery.py`](../src/pokelab/mechanics_discovery.py), `tests/fixtures/mechanical_interpretation_gold.json`. | **127 passed** in `tests/test_mechanical_interpretation.py`: independently authored field/action expectations, negative contrasts, evidence spans, source identity/integrity, unsupported text and compatibility. | No separate M2 PM sign-off found. | **Verified on the finite annotated corpus.** Unsupported language and ambiguous state remain explicit; no complete rules parser, gameplay execution or external rules-expert certification. |
| **M3 — Complementary relationship retrieval.** Search typed printed requirements/flows across cards; preserve full source evidence and distinguish historical research from playable admission. | [`complementary_retrieval.py`](../src/pokelab/complementary_retrieval.py) `RelationshipQuery/ComplementaryIndex.search/evidence_packet`; `tests/fixtures/complementary_retrieval_sources.json`. | **36 passed** in `tests/test_complementary_retrieval.py`: independent positive/negative relationships, owner/zone/type/target/limit contrasts, source integrity and budget controls. | No separate M3 PM sign-off found. | **Verified for tested relationship contracts.** Finite annotations do not prove exhaustive catalog relevance or engine usefulness. Historical lookup does not establish Standard legality. |
| **M4 — Bounded engine discovery.** Explore multi-card dependency closure with independently checked resource flow, bounded search/evidence and explicit unresolved setup/guards. | [`engine_discovery.py`](../src/pokelab/engine_discovery.py), [`discovery_catalog.py`](../src/pokelab/discovery_catalog.py), `scripts/compare_engine_discovery.py`; selected policy `closure_breadth`. | **151 passed** across `tests/test_engine_discovery.py` and `tests/test_engine_discovery_benchmark.py`: development/heldout/final-holdout transformations, negative completions, independent flow checks, pagination/dependency closure and resource limits. | No separate M4 PM sign-off found. | **Verified on bounded mechanical discovery tests.** Search bounds can miss useful combinations. A supported symbolic sequence does not establish timing legality, survivability or competitive strength. |
| **M5 — Engine evaluation.** Evaluate source-verified hypotheses through an explicit resource ledger and multiple views; explain known tradeoffs without unsupported scalar competitive scores or fabricated setup odds. | [`engine_evaluation.py`](../src/pokelab/engine_evaluation.py) `EngineEvaluator.evaluate/_compare`; `scripts/compare_engine_evaluation.py`; selected architecture `dependency_pareto`. | **171 passed** in `tests/test_engine_evaluation.py`: source-authored alternatives, holdouts, tampering, required core/mechanics, package setup, retained alternatives, order invariance, no tournament gate/unsupported certainty and export budgets. | No separate M5 PM sign-off found. | **Verified for finite source-ledger comparisons.** Competitive viability is unmeasured; unknown setup/board facts remain unknown. These tests do not prove numerical setup reliability or a global optimum. |
| **M6 — Professor construction integration and separate engine verification.** Carry M1–M5 plan into production construction, candidate admission, required package/minima, repair, artifacts, discussion/recount and local proposal application; separate exact60 legality from engine support. | [`professor_engine_plan.py`](../src/pokelab/professor_engine_plan.py) `create/admit/attach/enforce/verify/explain/EvidenceStore`; `agent_conversation.py`, `agent_artifacts.py`, `agent_deck_proposals.py`, `agent_custom_build.py`, `agent_deck_completion.py`. | **53 passed**: 35 in `tests/test_professor_engine_plan.py`, 18 in `tests/test_professor_engine_integration.py`. Exact alternate printings, six Energy types, evolution packages, wrong relationships, metadata-only cards, required costs, overflow, stale/tampered/expired proofs, all repair paths, unrelated builds and local artifact changes are covered. | Historical M6 report records developer-run live Volcanion and Munkidori trials; no new live calls made here and no explicit M6 PM certification found. | **Verified offline integration; implemented but unverified for broad PM/live quality acceptance.** Historical Volcanion was conditionally supported; Munkidori completed legal60 but remained not verified. No live case earned full mechanical verification. Attacker-loss recovery remains `not_verified`, competitive viability `not_measured`; arbitrary language constraints are not all provable. |

M1–M6 tests total **599 passed**, no failures/errors/skips. They describe implemented engine work, not durable personal/deck memory.

## Cross-chat memory: storage → retrieval → actual prompt

### Current production path

1. `web/src/ConversationPanel.tsx` holds the opaque ID in a `useRef`, and turns in React state. “New conversation” sets the ID to `undefined` and clears displayed turns. It does not load a saved Professor profile. The panel explicitly says the conversation lasts only in the session.
2. `ResearchRequest` in `src/pokelab/agent_research.py` carries question, optional conversation ID, selected printing/variant, `include_deck`, revision, primary context and evidence window. It has no personal-profile identity, persistent-memory selector or deck-plan memory reference.
3. Each `ResearchService` creates `Conversations()`. `Conversations.get(None)` returns empty turns/printings; an unknown/expired supplied ID returns `conversation_expired` before a provider request. Storage is an `OrderedDict`: at most 32 sessions, 30-minute idle expiry, up to six recent exchanges/8000 history bytes. There is no database/file reload.
4. `agent_strategic_intent.capture/bind` uses only that conversation's subject/intent and fresh source card lookup. Explicit constraints are bounded by the 12KB subject budget. These are not user-global preferences or saved per-deck profiles.
5. `agent_context_sources.Sources` reads cards, collection, active workspace and competitive SQLite snapshots. `SnapshotCollection.snapshot` explicitly does not read/expose artwork preferences. `library_preferences` is a printing/finish presentation table, not Professor memory. Persistent `workspace`, `saved_decks` and `default_printings` preserve actual deck data, not prior discussion or plans.
6. `agent_conversation.context` assembles current question, current source facts and `history['turns']`. The `run` path retrieves the session, builds/fits the envelope, then passes `canonical(envelope)` to `providers.complete`. The audit probes inspect **the actual mock transport's serialized request messages**, not merely a response saying the model remembers.
7. M6 `EvidenceStore` is also process-local: 1800-second TTL, eight evidence bundles/8MiB and one catalog snapshot. It cannot restore a fresh chat's personal or deck memory. Restart/eviction/changed proof can prevent engine verification.

### Memory acceptance matrix

| User need / boundary | Observed behavior and evidence | Status |
|---|---|---|
| Retain recent discussion and constraints within the same conversation | Existing conversation/M1/M6 tests and prompt-capture probe retain prior marker text and intent in the same session. | **Verified**, session-local only. |
| Remember user-level preferences in a fresh chat | Fresh request has empty history and no prior preference marker anywhere in system/user messages. No persistent preference record or retrieval layer found. | **Missing**. |
| Remember a saved deck's plan, constraints and coaching history in a fresh chat | Current saved/active deck contents can be loaded; earlier plan/history markers do not enter the fresh request. No deck-profile memory table or plan retrieval path found. | **Missing**. |
| Survive browser reload/service restart/expiry | Browser ID is not persisted. A fresh service rejects the old ID as expired; a new chat cannot recover its prior preference. | **Missing** for durable continuity; expiry behavior is **verified**. |
| Separate user-global preferences from deck-specific constraints | No typed persistent scopes exist. Both categories live as current question/history/intent text. | **Missing**. |
| Isolate memories across decks | Fresh sessions do not share old session history. Within the same session, switching to fixture Deck B refreshes current deck/revision, **but Deck A's earlier prose marker remains in history**. Current facts win by policy, but history is not partitioned into per-deck memories. | Fresh-session isolation **verified**; deck-scoped persistent memory/isolation **missing**. This is not proof of a resulting model leak, because no real model was called. |
| Handle stale or conflicting context | Current revision/source snapshots are checked; exact source facts are freshly read; UI labels earlier snapshots; unrelated builds/subjects do not inherit old engine plans; proof expiry/tampering cannot upgrade verification. | **Verified** for those boundaries. Persistent-memory recency, supersession and conflict reconciliation are **missing**. |
| Correct/reset remembered preferences or plans | New conversation drops the browser's session reference, not a durable record. Subject changes and new builds have bounded routing rules. `capture` accumulates matching explicit constraints; no persistent edit/forget/reset UI/API, provenance ledger or deterministic arbitrary constraint replacement was found. | Durable correction/deletion **missing**. Original detailed edit/consent/retention requirements **unclear**, so this audit does not invent them. |

### Fresh-chat test executed without paid AI

Audit-only script: `C:\Users\Mike\Documents\Codex\2026-10-20\task-4\test_audit_memory.py`. It imports the existing production `ResearchService` fixture with `httpx.MockTransport`; real requests are never sent to a provider. Its databases are temporary fixture stores, not the user's decks.

**3 passed**, with actual prompt capture:

1. In chat A, submit a unique user-preference marker and deck-plan marker. A follow-up using A's ID includes both in the serialized history. Start chat B without an ID, with the same active deck attached: current deck evidence is present, both markers are absent and history is empty. Fixture databases remain byte-identical.
2. Create a fresh `ResearchService` using the same fixture database paths. Old ID → `conversation_expired`, zero mock provider calls. New ID → no prior preference in the actual request.
3. Change only the temporary fixture workspace to Deck B/revision 8. Reuse A's session: current facts correctly identify B, but A's plan marker remains in serialized history. A new session on B removes A's marker, while also losing the user preference.

These are passing **characterization probes that demonstrate the missing feature**, not passing acceptance of durable memory. A future memory implementation must invert the relevant expectations: the same approved user preference and same-deck plan must be retrieved into a fresh chat, while another deck must not inherit that deck-only plan. A precise approved storage/retrieval/supersession contract is needed before calling that requirement complete.

## Current local fixes versus committed baseline

The committed HEAD snapshot contains the M1–M6 implementation. Its title alone is not certification. These later items remain uncommitted:

| Local scope | Paths | Evidence / acceptance |
|---|---|---|
| Accent/apostrophe search | `src/tcg_lab/search_text.py`, `card_db.py`, API search adapter, `tests/test_search_normalization.py` | Offline regression and live read-only lookup verified `pokegear` and `Lillies Determination`. Covered by the user's broad positive manual feedback; no source-card identity rewrite. |
| Exact active-deck printing, Standard-only nondeck references, ordinary “will,” readable labels | `src/pokelab/card_name_references.py`, `api.py`, `decks.py`; `web/src/useNamedCardReferences.ts`, `ResearchCardText.tsx`, `PrintingLabel.tsx`, related rendering/tests | Offline tests and read-only endpoint verified Moltres `me02-014` active selection; Magma Basin/Kindler unresolved; ordinary “will” unlinked. Mixed printings remain explicit. These are contextual preview/fact guards, not durable memory. |
| Complete current allocation text and bounded grounding | `src/pokelab/agent_conversation.py`, `agent_artifacts.py`, new `agent_grounding.py`, `tests/test_professor_qa_grounding.py` | Exact available source text preserved; unsupported healing and set-only criticism withheld by bounded checks. Missing data is unknown. No universal hallucination-proof claim. Prior handoff corrected its mistaken Inferno Dance omission claim: `me02-014` has Fighting Wings; Pocket Moltres ex is a different game/printing. No source resync was required. |
| Active-deck list hover | `web/src/DeckBuilder.tsx`, optional heading suppression in `AssociatedCardPreview.tsx`, new `DeckTrayPreview.test.tsx` | **User-approved 2026-10-20:** “Hover over approved, conduct the audit.” Artwork first; set/number/finish below; no visible card-name heading, accessible name retained; each allocation retains exact printing/finish. **30 focused frontend tests**, TypeScript and isolated browser smoke passed in the preceding implementation turn. Two viewports, focus/hover/Escape/scroll/navigation, no writes, deck revision 236 unchanged. This UI acceptance item is closed. |

All other preexisting dirty files remain intact. This audit adds documentation/evidence only; it does not implement persistent memory or change gameplay, providers, source records, saved decks or collection state.

## Remaining 7C.5.1 PM acceptance

The two 7C.5.1 reports contain overlapping PM scripts. The following is their minimal combined checklist, not a new model-call authorization. **No live paid calls were made in this audit.** The fixture checks below are now rerun; fresh live quality acceptance is not claimed.

| Scenario | Automated coverage rerun | Manual evidence still needed |
|---|---|---|
| “How does this deck work?” / “Why is Latias ex useful here?” | `test_agent_card_facts.py`, `test_agent_conversation.py`, primary-context and exact-allocation grounding suites | Exact current printing's attack/Ability/effect wording; useful strategy survives corrections; missing/ambiguous facts remain qualified. No scenario-specific current PM result recovered. |
| “How does Raging Bolt ex actually take big knockouts?” | Named and embedded attack corrections, unresolved precision/dependent math, source-owned facts | Coherent prose without invented attack names, damage/discard math or sentence fragments. Broad positive feedback alone does not prove this exact retest. |
| “How does this deck do into Dragapult?” / weakest-parts-only question | Ordinary reasoning, strict empirical boundaries and EXPLORE versus substitution routing | Strategy is distinguishable from sourced results; no unsupported matchup statistics; analysis alone does not fabricate an exact diff. |
| “What are the 3 weakest cards … and what three cards would you replace them with and why?” followed by “What would you replace these three slots with?” | `test_agent_deck_proposals.py`: concrete substitution routing, exact current counts, validated diff, no-write assertions | Coherent concrete adds/removes in active-deck context, accurate quantities, preserved strategic explanation and no automatic deck mutation. |
| “Why would you add another Boss's Orders?” | Named facts and authoritative PM-count fixtures; existing tests check Area Zero 3→4 and Grass 6→7 | Respond from this deck's actual counts; no stale ordinal claims or spliced correction templates. |

Related QA run: **2111 passed**, zero failures/errors/skips. Includes card facts, deck proposals/hybrid rendering, conversations, primary context, capacities, construction budgets, cross-card context/assembly, search normalization, card references and new grounding. Mock providers establish orchestration, not real-model quality. Read-only assertions guard fixture state. Persistent cross-chat context is not an untested checkbox in this suite; it is an absent product path.

## Verification performed in this audit

| Group | Tests | Failures / errors / skipped |
|---|---:|---|
| M1 | 61 | 0 / 0 / 0 |
| M2 | 127 | 0 / 0 / 0 |
| M3 | 36 | 0 / 0 / 0 |
| M4 | 151 | 0 / 0 / 0 |
| M5 | 171 | 0 / 0 / 0 |
| M6 | 53 | 0 / 0 / 0 |
| Related QA | 2111 | 0 / 0 / 0 |
| Fresh-chat characterization | 3 | 0 / 0 / 0 |
| **Total, disjoint collected groups** | **2713** | **0 / 0 / 0** |

Two existing upstream deprecation warnings appear where FastAPI/Starlette test clients are imported. No dependencies were installed. The test runner blocks external socket connections, allowing loopback for Windows event-loop plumbing; provider interactions use existing fake transports. The memory probe uses the existing offline fixture and mock transport. No existing browser profiles or Yahoo tabs were accessed.

Raw current JUnit files: `C:\Users\Mike\Documents\Codex\2026-10-20\task-4\audit-{m1,m2,m3,m4,m5,m6,qa,memory}.xml`. Runner: `run-professor-audit.py` in that directory. Audit-only probes stay outside application source. All fixture databases are in explicitly named audit temp directories. An initial harness listed a nonexistent `test_agent_hybrid.py`; it ran no QA tests, and was corrected to the actual `test_agent_conversation.py` suite. No application failure was hidden by that correction.

The preceding hover run's 30 frontend tests are reported separately, not added to the 2713 Python total. Historical 2856- or 3052-test figures are not substituted for this fresh run.

## Historical evidence recovered, not rerun or certified here

Staging root: `C:\Users\Mike\.codex\.chatgpt-projects\g-p-6ac01c84e8d8819194fd7548fb334403`.

- `mechanical-interpretation-stage/validation-results.json`: 55 annotated cases, 140/140 annotated field checks, zero action-sequence/source-preservation/uncertainty failures; broader 48-card preservation audit explicitly not semantically scored.
- `milestone3-stage/retrieval-validation.json`: 17 queries, 44 labeled positive and 34 labeled negative pairs, annotated recall 1.0 and negative false-positive rate 0.0; unadjudicated results separate. Finite oracle, not global relevance proof.
- `milestone4-comparison-stage/selection-evidence.json`: selected `closure_breadth` from controlled search-policy comparisons plus post-selection cases; selection criterion prioritizes no negative completion/flow/source/budget violations. Search-algorithm selection, not competitive card ranking.
- `milestone5-stage/architecture-comparison.json`: 151 cases, 30 comparative cases, selected `dependency_pareto`; explicitly deterministic source-ledger/comparison evidence, not competitive validation.
- `milestone6-stage/Milestone-6-implementation-report.txt` and `acceptance-summary.json`: historical 2856-test relevant run; 13-case deterministic before/after controls; limited developer-run live Volcanion/Munkidori sample. Legal60 outcomes are separate from conditional engine support. Sample size and variable generations cannot establish a general reliability improvement. This audit made no new live calls and did not reperform those cost/performance measurements.

## Exact next action and closure recommendation

1. **Confirm the persistent-context contract as its own work item before implementation.** Use the user's now-explicit cross-chat goal and existing 7D-A reference; specify which user preferences are global, which plans/constraints/history belong to a stable deck identity, what is stored versus retrieved into a fresh prompt, and how changes, conflicts and reset/forget work. Do not relabel this M7 without an authoritative plan. This audit is sufficient to establish that the requested behavior is currently missing.
2. **Retain the approved hover closeout and review the remaining 7C.5.1 acceptance evidence.** The combined scenario table above is the minimum manual checklist; use an explicit mock harness for wiring, or separately authorize live PM calls for response quality. Do not interpret passing mocks as live quality approval.
3. **Close only the accepted scope.** The hover item is approved. M1–M6 can honestly be described as implemented with the bounded offline verification recorded here; original-charter completeness and milestone-wide PM acceptance remain unclear. No new whole-phase certification, M7 implementation, commit or push is recommended on the present evidence. Historical certifications remain as recorded.

Preservation verification: all 219 existing source/test/frontend/database files in the audit checkpoint remain byte-identical, including all four protected SQLite databases. The checkpoint was captured during the audit, before documentation output; tests only mutated temporary fixture databases. No existing application source was edited by this audit.

No implementation was started beyond the already-approved hover change. This document records the findings and gaps; it does not change historical milestone reports or certify a memory feature that does not exist.
