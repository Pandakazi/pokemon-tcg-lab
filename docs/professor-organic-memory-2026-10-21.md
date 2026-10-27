# Organic Professor memory completion - 2026-10-21

Status: **ready for manual testing** after the explicitly authorized owned API reload. The frontend remains at `http://127.0.0.1:5175/deck-builder`. API launcher 57512 / listener 20532 is bound only to `127.0.0.1:8003`; frontend PID 65784 was retained. Read-only Agent status, memory status and frontend returned HTTP 200. Existing Gemini / gemini-3.5-flash-lite configuration remains available. All eight protected files match their last clean hashes. No research request, live data command or test was run during reload. Evidence: `C:\Users\Mike\Documents\Codex\2026-10-20\task-4\organic-memory-api-reload.json`. No paid calls, dependency installs, commits or pushes. This is curated-memory UX completion, not M7 or a phase certification.

## Supported conversational flow

The optional Professor context panel is an inspector/manual editor. Normal capture and clarification need no Topic or Kind configuration.

| Current user message | Server behavior |
| --- | --- |
| `I generally prefer control decks.` | Saves a global soft preference locally; Remembered receipt and version-checked Undo. |
| `I generally prefer control decks. Explain the current deck.` | Saves the preference, then answers the remaining request through the normal provider path. Memory adds zero provider calls. The mock regression observes exactly one normal completion for this explanation. Existing bounded repair behavior for other request types is unchanged. |
| `I prefer control decks.` in Active Deck | Asks general versus this deck; reply `in general` or `just this deck` completes the server-owned pending action. |
| `Maybe I generally prefer combo decks.` | Asks yes/no. No save until explicit confirmation. Unqualified tentative preferences in Active Deck first need scope, then confirmation. |
| `Keep this deck under $50.` / `I want to keep this deck under $50.` | Saves a current-deck budget constraint. Current prices and actual deck cost are not mechanically certified by remembering this goal. |
| `For this deck, my plan is to stall and win late.` / `My plan for this deck is to stall.` | Saves a current-deck plan. |
| `Change my budget for this deck to $80.` / `Change the plan for this deck to win late.` | Supersedes that deck's same-topic budget/plan. |
| `Actually, I generally prefer combo decks.` | Supersedes global playstyle; prior soft version is historical. Undo deliberately restores it if still current. |
| `For this tournament, keep my budget under $50.` | Asks for expiration `YYYY-MM-DD`; no save until a future date is supplied. Date means through that day in UTC. |
| `Forget my control preference.` / `Forget my deck budget.` | Resolves a specific saved memory, or asks which matching scoped record to forget. Unknown targets never delete a different preference. |
| `Forget that.` | Uses the last server-issued memory receipt in this conversation, never an ID supplied by model prose. |
| `Forget my control preference. Explain setup.` | Forgets locally and answers the remaining request without the forgotten context. |

Pending actions live only on the server, expire after five minutes and bind the local profile, session, memory epoch, primary context, memory-use flag, immutable deck UUID and revision. Switching deck/context, expiry or a concurrent edit invalidates confirmation. An unrelated reply cancels the pending action and proceeds as an ordinary request; `yes` cannot choose a scope/target or approve unrelated actions.

One memory clause followed by one ordinary request is supported. Multiple memory changes in one message ask the user to separate them before any partial save. Questions, quoted/source text, hypothetical/transient/frustrated wording and model suggestions are not silently stored. Explicit negative preferences have a narrow supported form (`I generally don't like ...`); arbitrary negation is not guessed.

Model inference is intentionally bounded: only a model response explicitly suggesting one of control/combo/aggressive/defensive/midrange playstyles can offer a server-owned confirmation question. It is never a fact or an automatic save; an active-deck conversation also needs scope. Other inference/extraction and arbitrary paraphrases remain unsupported rather than silently persisted. This adds no model invocation for memory.

## Forget behavior and historical contract clarification

The latest delegated requirement explicitly requests **reversible tombstones**, superseding the draft's earlier Forget text-erasure rule for new Forget operations. New Forget sets the entire topic lineage to `forgotten`, retains local row text/source privately, and returns a version/epoch-bound Undo receipt. Ordinary views and retrieval exclude those rows. Undo restores only the selected current version, never old superseded versions automatically. It refuses stale receipts, a newer active record, and legacy tombstones whose text was already erased. There is no physical purge, schema migration or automatic resurrection from history. Independent backups and visible historical messages remain separate. This retention distinction must not be described as permanent erasure.

The existing memory epoch guard clears retained conversation prose, plans, intent, evidence and artifacts before reuse after correction/Forget/disable or deck change. Actual mocked-provider request assertions prove forgotten text is absent in another existing chat and after a fresh service instance/restart. Current instructions and current local facts still take precedence. No model-generated text is saved as verified fact.

## Offline evidence

Run from `C:\Users\Mike\Documents\Codex\2026-10-20\task-4` with installed interpreter `C:\Users\Mike\Documents\pokemon-tcg-lab\.venv\Scripts\python.exe`:

1. `run-organic-memory-regression.py`: **198 unique backend cases passed**. Exact pytest selection: `tests/test_professor_memory.py` (34), `tests/test_professor_memory_dialogue.py` (38 new), `tests/test_agent_conversation.py`, `tests/test_agent_primary_context.py`, `tests/test_agent_strategic_intent.py`, `tests/test_agent_context_budget.py` (126 combined). Pytest arguments: `-q -p no:cacheprovider --tb=short --basetemp <fresh UUID fixture directory> --junitxml <task workspace>/organic-memory-regression.xml`. The earlier 72-case focused run is a subset; do not add overlapping counts.
2. The runner scrubs `TCG_CARDS_DB_PATH` and every `POKELAB_*_DB_PATH`, patches both SQLite connect entry points before imports and denies any database outside one newly created fixture directory. Four deny self-checks reject live/incident/unrelated targets before opening. Final run: **16,594 SQLite opens**, all in `memory-final-fixtures-ce72a382f93347d8ab88c48bb6a6a6bc`; all five live databases and three preserved incident/recovery files hash-identical before/after. Evidence: `organic-memory-regression-isolation.json` and `organic-memory-regression.xml`.
3. `run-organic-ui-verification.py`: TypeScript `tsc --noEmit` passed; **32 UI cases passed** across ProfessorContext, ConversationPanel, ConversationMemoryFlow and DeckTrayPreview. Fetch is mocked and database environment overrides are removed. New chat tests prove ordinary replies carry server session IDs, mixed receipt+answer display together, Undo uses only the local memory endpoint, and Topic/Kind controls are hidden unless manual tools are opened.
4. `run-organic-browser-verification.py`: installed headless Chromium smoke passed; five fixture research responses, no page errors, **zero live API requests**, every API route intercepted, all protected hashes unchanged. It exercises chat confirmation, Remembered, fresh-chat Memory used, targeted Forget, mixed answer+receipt and Undo. Screenshot: `organic-memory-chat-ui.png`. This verifies UI wiring; actual server request assembly is verified by the backend MockTransport cases, not by the fixture browser responses.

### Preservation check finding, retained transparently

The first browser smoke incorrectly treated live GET `/api/v1/deck-workspace` as a strictly read-only check. Existing `Decks.read()` calls `initialize()` inside `BEGIN IMMEDIATE`, and `initialize()` writes `PRAGMA user_version=2` even for an initialized store. Its SQLite header hash changed, causing the browser preservation assertion and a concurrent broader-run preservation assertion to fail despite passing functional tests. Those first reports are preserved with `-first` filenames; they are not represented as clean runs.

Read-only comparison after the detection confirmed active revision **257** and exact recovered document, with saved rows and printing defaults matching the preserved incident snapshot. A new temporary SQLite reproduction of the same-version PRAGMA changed only header bytes 27 and 95. Evidence: `organic-browser-header-findings.json`. The browser was changed to mock **all** API routes, then browser and backend checks were rerun separately and passed with protected hashes unchanged. No deck restoration/reset or unrelated GET-handler change was made. The existing saved QA Deck loss and two affected defaults remain the previously user-accepted limitation, not a recovery claim.

## Five-minute local chat acceptance

Use General/Ask anything first; the following statements/clarifications run locally without a provider call. The UI currently still requires configured Agent availability to enable Ask.

1. Say `I generally prefer control decks.` Expect Remembered and Undo without opening Professor context. Click Undo, then repeat the statement.
2. Say `Actually, I generally prefer combo decks.` Expect a corrected receipt. Optional inspector shows combo active and control historical.
3. Say `Maybe I generally prefer control decks.` Expect a yes/no question; reply `No thanks.` Expect no save.
4. Say `Forget my combo preference.` Expect Forgotten and Undo. A new conversation/inspector shows no active playstyle. Undo deliberately restores only the last version if still current.
5. With another/remade deck in Active Deck, say `I prefer control decks.` Reply `just this deck`. Then say `Keep this deck under $50.` and `Change my budget for this deck to $80.` Expect deck-scoped receipts; switching to a different deck does not expose them. No deck cards/quantities are changed by memory commands.

Fresh-chat recall inside a real answer and mixed preference+question behavior were verified offline. Asking an ordinary explanation manually uses the configured provider's normal request, so it is optional and was not run live here.

## Changed files in this continuation

New: `src/pokelab/professor_memory_dialogue.py`, `tests/test_professor_memory_dialogue.py`, `web/src/ConversationMemoryFlow.test.tsx`, this report.

Modified: `src/pokelab/professor_memory.py` (wrapper/Forget), `tests/test_professor_memory.py` (Forget retention assertion), `web/src/ProfessorContext.tsx`, `ProfessorContext.test.tsx`, `ConversationPanel.tsx` (copy only), and the implementation/design status notes. All other dirty source files and incident artifacts were retained. Branch remains `laptop-test-2026-10-19`.

Operational reload completed once. Its subprocess-output verification helper hung after launching the API; only that helper was stopped, and independent ownership/health/hash checks then succeeded. The restart was not retried. No live research request or live memory/deck command was used for acceptance. A progress-message attempt to parent task `01a14a48-2fdc-77c0-998f-ed148989a0c6` returned `thread not found`; no retry or alternate recipient was used.
