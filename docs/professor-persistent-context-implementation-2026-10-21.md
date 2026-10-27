# Curated Professor context implementation — 2026-10-21

> Later organic-memory continuation: chat capture/clarification/confirmation/corrections/Forget and optional inspector are implemented and offline-verified. New Forget uses reversible tombstones, superseding the earlier text-erasure description below. The owned API has now been reloaded and read-only health/ownership/hash checks passed; the organic chat flow is ready for manual testing. See [organic memory report](professor-organic-memory-2026-10-21.md) for current behavior, exact tests, preservation findings and manual QA.

Status: **ready for user testing of the bounded curated-memory baseline**. The QA data incident below is an accepted limitation, not a successful recovery; the affected saved QA Deck/defaults remain as-is. No M7 designation, whole-phase certification, commit or push.

## Delivered behavior

- A separate versioned local SQLite context store, defaulting beside the configured collection state; QA runtime uses `.cache/manual-qa/professor-context.sqlite3`. Existing card, collection, competitive and deck schemas are unchanged. Existing nonempty/unknown memory stores are preserved; version-zero initialization first creates a SQLite backup and refuses unrelated tables.
- One local profile; global soft preferences and exact-UUID deck context. Save/rename preserve existing deck IDs. New/imported IDs receive no context by matching name/cards. Unsaved draft UUIDs can retain labeled context while current; context for another/abandoned draft is not retrieved or purged automatically.
- Clear supported user statements auto-save with Remembered and version-checked Undo; ambiguous deck/general scope asks for selection. Capture reads only the current user message. Questions, quotes, hypotheticals, negations, transient statements, model prose and source text are not automatically persisted. This is a deliberately narrow grammar; the panel supports other explicit context. Inferred suggestions/hypotheses require explicit confirmation and retain their provenance, never verified-fact status.
- Edit/supersession/Forget/disable use optimistic epochs. Forgotten text/lineage is suppressed and cleared in the memory rows while opaque records remain; no destructive database purge. Undo can deliberately restore the prior soft preference. It cannot overwrite a newer version.
- Actual conversation request assembly receives bounded `remembered_context` (12 entries/8KiB), with profile/deck scope, versions, provenance and timestamps. Essential overflow refuses before inference; optional soft omissions are disclosed. Current instructions and source card/deck facts take priority. Explicit request overrides exclude old guidance and clear retained history/intent/artifacts.
- Deck, epoch, selection/expiration and enable-state changes invalidate session context before reuse, including M1/M6 state. In-flight changes discard the returned answer. Fresh service instances reload eligible context from SQLite. Memory is not a transcript archive.
- Explicit expiration for time-limited deck context; temporary tournament/weekend constraints require a future expiration and deck scope. Expired entries leave retrieval and invalidate retained model context.
- Local-origin management API; inspect/edit/Forget/global-disable/deck-disable/chat-disable UI; Memory used with provenance/omissions; provider-bound-memory disclosure. Memory processing adds no model calls, embeddings or installs. Missing/incompatible memory is visibly unavailable; memory-dependent requests ask for restatement.

## Code and tests

New: `src/pokelab/professor_memory.py`, `web/src/ProfessorContext.tsx`, `tests/test_professor_memory.py`, `web/src/ProfessorContext.test.tsx`.

Integration: `src/pokelab/api.py`, `agent_research.py`, `agent_conversation.py`; `web/src/ConversationPanel.tsx`, `ResearchAgent.tsx`, `index.css`. Existing uncommitted source changes were retained in those files. Earlier approved hover files remain intact.

Passing runs: 226 related backend cases, 2010 guarded-isolation boundary/identity/capacity cases (overlap on the memory suite), final focused expiration checks, 44 frontend tests across six files, TypeScript and isolated headless UI smoke. Do not add overlapping run counts. The final handoff supplies the deduplicated total. Tests capture actual serialized mocked-provider requests and cover fresh chat/restart, same-chat deck switch, source priority, edit/Undo/Forget, expiry, disable/unavailability, stale writes, overflow and malicious/quoted input.

Browser smoke intercepts all AI responses and memory mutations. Save/edit/Memory used/Forget/Remembered/Undo/disable passed with no page errors; real memory was unchanged. The final repeated smoke observed active deck revision 257. Runtime URL remains `http://127.0.0.1:5175/deck-builder`; frontend PID was retained and only the owned API was restarted. No live AI call occurred.

Limits: deterministic capture is intentionally narrow; arbitrary natural-language constraints are guidance, not mechanically proven gameplay restrictions. There is no automatic inferred-preference extraction, full transcript archive, cross-device sync, multi-user identity, automatic import/copy of deck memories or autonomous deck changes. Orphan draft rows are excluded, not permanently purged. The new context store is local data and must be included deliberately in private backups. Restore of forgotten context requires separate review; no memory import/restore UI was added in this baseline.

## Test-isolation incident — accepted preservation limitation

The API restart script set QA database environment overrides in the same shell used to launch a broad test run. Existing allocation fixtures supply temporary card/collection paths but use the environment-selected deck path. Consequently **executed test mutations reached the real QA deck workspace**, not only temporary databases. Eight allocation assertions failed; the other 2002 checks passed. This was a harness error, not an approval denial or a feature failure, and is not represented as a clean test run.

Affected target: `.cache/manual-qa/deck-workspace.sqlite3`. The active QA Deck advanced from the previously verified revision 236 to 256 and acquired 16 identifiable test fixture cards. The tests also saved the QA Deck row and touched fixture/Water printing defaults. No evidence of card/competitive/collection mutation was found: all three remain byte-identical to the audit checkpoint.

Completed containment/recovery:

1. Stopped the unsafe run and captured a full transactional SQLite snapshot plus logical JSON at `C:\Users\Mike\Documents\Codex\2026-10-20\task-4\workspace-after-test-incident.sqlite3` and `workspace-after-test-incident.json`.
2. Removed only the two positively identified fixture entries (16 cards) from the active workspace, with exact snapshot/revision preconditions. Its known original **60-card, 22-allocation composition** is restored at monotonic revision **257**. Recovery evidence: `active-deck-recovered-known-composition.json` in the same directory.
3. Left the saved QA Deck/default rows untouched after containment because their exact pre-incident values have not been recovered. Other saved rows remain present; this is not a claim that the affected QA saved row was preserved.
4. Replaced the test harness with `run-memory-isolated.py`: clears all launcher DB overrides and rejects any SQLite access outside the isolated audit workspace. The same 2010-test selection then passed, including the eight allocation cases. Later focused runs use the same guard.

**Accepted limitation, 2026-10-21:** the user stated, “I can remake the QA deck or just make another, I don't care that it didn't preserve.” This accepts the QA preservation loss; it does **not** authorize a reset or mean the previous saved/default values were recovered. No additional saved-deck/default restoration was performed. The saved QA Deck (`36b2033a-5bf3-4a25-bc27-0a09857cba4f`) remains at its incident state, and both test-touched default identities (`c99b5faeb4150721b1b6ab6a3c7d7963` and `deck-basic-energy:Water`) remain as-is. Incident backups and forensic evidence are preserved. Exact-recovery work is closed as an accepted limitation, not a preservation success.

## Safe manual checks

The user intends to remake the QA Deck or use another deck. The affected saved QA Deck still contains incident additions; no tool-driven reset has been performed. Choose General context or a different/remade deck for manual memory checks. The known active 60-card composition remains at revision 257 and memory controls are available. A no-AI check is: expand Professor context; save a General soft preference in the panel; reload/New conversation and inspect it; edit it; Forget it and verify it disappears; toggle enable state. For auto-capture, an isolated supported statement such as “I generally prefer control decks.” returns a local Remembered receipt without provider execution; Undo removes it. Actual prompt recall was established with mocked transports, not a paid manual Ask.

The design file records the accepted capture and curated-memory decisions. Implementation authorization subsequently came from the parent/user continuation; this report supersedes the draft's implementation hold for the baseline only. The original audit remains historical and unchanged.


## Final verification after acceptance of the limitation

No production code changed in this final pass. The previous source-level implementation and forensic records remain intact. The final runner `C:\Users\Mike\Documents\Codex\2026-10-20\task-4\run-final-memory-verification.py` was reviewed and tightened beyond the earlier guard: it creates one new UUID-named fixture directory, removes all launcher DB environment overrides, patches both SQLite connect entry points before application import, and rejects database paths outside that exact directory. Four deny self-checks reject the real card/workspace databases, an incident snapshot, and an unrelated file in the parent audit workspace before any open occurs.

Final results: **34 memory cases passed**, **44 frontend tests passed** across six files, and TypeScript passed. All **1893** SQLite opens in the memory run stayed within `memory-final-fixtures-90b9a8fd06f542af8e57f7857b661df0`. Before/after hashes for five live databases and the incident/recovery snapshots were identical. Evidence: `memory-final-isolation-evidence.json` and `memory-final-verification.xml` in the task workspace. The final cases overlap earlier passing runs; the cumulative unique passing backend-case count remains **2209**, not a sum of repeated runs.

Only read-only app health was checked live: frontend HTTP 200, local card status ready, Professor context available/enabled with zero existing memories. No research request, memory mutation, deck command, API restart or live browser test was issued during this final pass. Prior headless UI checks used intercepted AI responses and memory mutations; final frontend checks use mocked fetch responses. No paid provider call, install, commit or push occurred.
