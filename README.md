# PokéLab

## Quick Start — Ally preview (macOS)

Install **Python 3.11+** from python.org and **Node.js LTS 22.12+ or 24+** from
nodejs.org. In Terminal, inside the clone on `phase7c5-concrete-deck-resolution`:

```sh
bash setup.sh
bash start.sh
```

Your browser opens **http://127.0.0.1:5173/**. Open **Settings → Agent Settings**,
paste your Gemini API key, and click **Test & Apply**. On macOS the key stays in
memory for this server session; re-enter it after stopping/restarting the app.
No secret is saved in `.env` or plaintext files.

Stop with `bash stop.sh`; restart with `bash stop.sh`, then `bash start.sh`.
Repeated start reuses healthy servers. First setup downloads packages and card
records (not artwork); it may take several minutes. Local data lives in `data/`;
logs live in `.cache/local-web-posix/`. Unrelated occupied ports 8001/5173 produce
a clear error. Analytics is intentionally Coming Soon.

## Quick Start — Ally preview (Windows)

1. Clone the repository and open PowerShell in the PokéLab folder.
2. Install **Python 3.11+** (enable Add Python to PATH) and **Node.js LTS 22.12+ or 24+** if needed.
3. Run one setup command:
   ```powershell
   .\setup.ps1
   ```
4. Start PokéLab:
   ```powershell
   .\start.ps1
   ```
5. Your browser opens **http://127.0.0.1:5173/**.
6. Open **Settings → Agent Settings**, paste your Gemini API key, and click **Test & Apply**.

First setup needs internet for packages and the English TCGdex card catalog; the
catalog can take several minutes. Rerun setup safely if interrupted. No API key
is requested by setup, and no `.env` editing is needed. Windows stores the key
using the existing encrypted in-app storage.

Stop with `.\stop.ps1`. To restart, run `.\stop.ps1`, then `.\start.ps1`.
Running start again reuses healthy servers. The API uses port **8001**; unrelated
programs on either port are left alone with a clear error. If PowerShell blocks
a downloaded script, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1`
(and use the same form for start/stop); this applies only to that process.

Local cards, collection, decks, and competitive cache live in `data/` in this
clone; back it up with PokéLab stopped. Logs live in `.cache/local-web/`.
A fresh clone has an empty collection and competitive cache. Use the existing
in-app competitive Sync control when tournament evidence is needed. Analytics
is intentionally **Coming Soon**.

Product freeze: `pokelab-ally-preview-2026-10-11` identifies the regression-tested
product commit. Use the branch's following setup/docs commit for these commands;
the product tag alone predates the wrappers. No Phase 7D certification is implied.


PokéLab is a **web-first, PWA-capable competitive Pokémon TCG research, collection,
deckbuilding and analysis environment**, in development toward private alpha.
Phases 1–6 and Phase 6.5 are PM-certified. Phase 6.5 — Rules & Interaction Foundation
was certified by Mike after A/B/C/D PM QA passed. This is a bounded deterministic
foundation, not a complete Pokémon TCG rules engine. See the
[certified foundation scope and boundaries](docs/phase-6.5-foundation.md).
Phase 7A — Deterministic Agent Evidence Packet is PM-certified September 26, 2026.
It provides backend-only read-only evidence assembly without an LLM, provider,
Agent UI, actions or memory. See [certified Phase 7A scope and QA](docs/phase-7a-agent-context.md).
Tag: `phase-7a-agent-context-certified-2026-09-26`.
Phase 7B — Provider Layer and read-only qualification infrastructure is PM-certified.
See [Phase 7B certification](docs/phase-7b-certification.md).
Phase 7C.1 — Selected-Card Research is **CERTIFIED / PM PASS**, September 26, 2026.
It provides read-only, evidence-grounded answers in active-deck context using an
explicit provider/model and strict local validation. See
[certified scope, live QA and exclusions](docs/phase-7c1-certification.md).
Phase 7C.2 — Deck & Archetype Research is **CERTIFIED / PM PASS**, September 27, 2026.
It adds bounded Active Deck research with explicit cached archetype comparison,
current-local-snapshot evidence and deterministic safe rejection. See
[certified scope, PM live QA and limitations](docs/phase-7c2-certification.md).
Alternative-card research (7C.3) and proposed actions/research memory (7D)
remain outside the certified scope.
Phase 6 — Archetypes & Decklist Research was certified
by Mike on September 25, 2026 after manual PM QA passed. See
[certified Phase 6 capabilities and methodology](docs/phase-6-research.md).
Phase 5 Deck Builder was certified September 25, 2026,
including the accepted Variation Family correction and current finish visualization
with persistent shimmer. `phase-5-certified-2026-09-25` preserves this milestone;
cosmetic refinement remains non-blocking. See [scope, architecture and QA startup](docs/phase-5-deck-builder.md).

The approved PokéLab Web Prototype v0.1 Figma Make frontend supplies the visual
and interaction direction. We reuse its generated source, not a screenshot recreation.

## What works now

- Real TCGdex-backed Standard Pokémon, Trainer and Energy printings from local SQLite.
- Server-backed search and category-specific multi-select filters (OR within / AND across groups).
- Gallery/List views and shareable query URLs; exact-printing card-detail routes.
- Exact printing IDs, names, sets, collector numbers and dated legality provenance.
- Real, lazily loaded images; meaningful missing-image fallback.
- Pagination, loading/error states and retry; collapsible side panels.
- Normal browsing reads SQLite and never initiates TCGdex synchronization.
- Persistent exact printing/finish quantities, functional Owned/Unowned filtering,
  and independently saved Library artwork preferences.
- Card Detail variations, quantity controls and artwork magnification; an exact
  owned-printing Collection workspace.

- Main-Limitless tournament analytics: Library preview and continuous Card Detail
  research with usage, copies, archetypes, four-window trends and association/lift.
  See [Phase 4 setup, definitions and manual QA](docs/phase-4-competitive.md).

- Persistent Deck Builder with shared Library/detail/research, functional counts,
  read-only ownership context, saved drafts, and Python-backed validation.

Variation Family discovery includes supported equivalent and historical printings
without merging cards by name alone or changing deck/collection identity. Exact
Holo and Reverse Holo visualization uses distinct masks and slow staggered shimmer;
touch receives autonomous light, while reduced motion retains a static treatment.

Gemini Agent setup is available through Settings. Authentication remains disabled. PWA installation,
offline service workers, hosting and billing are not implemented.

## Architecture

React 19 + TypeScript + Vite + Tailwind (`web/`)
→ same-origin `/api/v1` → FastAPI (`src/pokelab/api.py`)
→ existing Python card services → SQLite.

Card text is synchronized from TCGdex. Images load on demand from TCGdex assets;
no image library is bundled. Standard legality uses structured source flags and
shows source freshness; it is not guessed by AI.
Card data remains read-only during browsing and collection edits. Ownership and
artwork preferences live separately in `data/user-state.sqlite3` (override with
`POKELAB_USER_DB_PATH`). Existing Qt collection rows, when present, are copied once
by a transactional versioned migration; source records are never overwritten.
Back up the user-state file with the API stopped. See the
[Phase 3 ownership model, migration, acceptance walkthrough and QA matrix](docs/phase-3-collection.md).

Existing collection, filtering, functional/printing identities, competitive analytics
and provider-independent Agent groundwork remain in the Python engine. Analytics
uses source-isolated cached main-Limitless research for the web UI; legacy Play!
Limitless evidence remains separate. Unresolved mappings are excluded and coverage
is explicitly limited; it is not a full paper metagame census. The Agent uses the existing provider-independent engine; configure Gemini in Agent Settings.

MCP remains an optional adapter. Qt is preserved as an earlier reference prototype,
not the primary product. Its packaged EXE has a known DLL startup failure and is
not certified. See [the architecture decision](docs/adr-001-web-first.md),
[pre-pivot checkpoint](docs/pre-web-pivot.md), [Figma provenance](docs/figma-provenance.md),
[historical Qt instructions](docs/qt-prototype.md), and
[optional MCP/card-data instructions](docs/mcp-and-card-data.md).

## Local setup — Windows

Use the Quick Start above. For an existing local card cache, setup also supports
`.\setup.ps1 -CardsDatabase C:\path\cards.sqlite3`; it copies the cache safely only
when this clone has no card database. An optional `-CompetitiveDatabase` works the
same way. Existing collection/deck files are preserved. `-Offline` prevents package
and card downloads and requires installed dependencies or cached installer packages
plus a populated card database. Startup prepares/reuses indexes offline.

The earlier `Run-Local.ps1` starts the optional MCP adapter. The developer QA
launcher remains separate from normal web startup.
## Local setup — macOS

Use the macOS Quick Start above. Existing caches can be copied safely on first
setup with `bash setup.sh --cards-database /path/to/cards.sqlite3` and optional
`--competitive-database /path/to/competitive.sqlite3`. `--offline` requires
installed/cached dependencies and a populated card cache. Keep the clone in a
writable folder; do not reuse a Windows virtual environment on a Mac.

## Stop, restart and troubleshoot

- Windows Quick Start: use `.\stop.ps1`, then `.\start.ps1`. On macOS use `bash stop.sh`, then `bash start.sh`.
- Database unavailable: run synchronization from the repository root. The API uses
  `data/cards.sqlite3` by default and deliberately does not create a missing cache.
- A custom cache path can be supplied before API startup via
  `$env:TCG_CARDS_DB_PATH = 'C:\path\cards.sqlite3'` in PowerShell or
  `export TCG_CARDS_DB_PATH='/path/cards.sqlite3'` on macOS. The web API reads process
  environment variables; it does not automatically load `.env`.
- API not reachable: verify the API terminal is still running and visit
  `http://127.0.0.1:8001/api/v1/status`. Click Retry after fixing the problem.
- Port occupied: stop your earlier web dev server before restarting. Integration
  tests require ports 8002 and 5174 free; they launch and stop isolated servers.
- Missing images: the text cache still works offline, but uncached images need
  access to `assets.tcgdex.net`. A fallback is expected when an image cannot load.
- Disabled Analytics and Agent features are intentional Phase 3 boundaries.
- Collection unavailable: check write permission for `data/user-state.sqlite3` or
  your `POKELAB_USER_DB_PATH`. Do not delete ownership storage to repair card data.

## Tests and build

From the repository root on Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[web,dev,desktop]"
.\.venv\Scripts\python.exe -m pytest -q
cd web
npm.cmd test
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run test:integration
```

`desktop` installs the optional Qt dependencies so preserved UI regression tests run.
The build explicitly runs TypeScript type checking. Browser integration requires a
synchronized database, internet access for real-image verification, and free ports
8002/5174. It compares the first two pages against SQLite and blocks non-loopback
outbound connections from the backend. Unit tests use deterministic fixtures.
On macOS use `.venv/bin/python`, `npm`, and `npx` equivalents.
If Windows pytest cannot access its default temp folder, supply `--basetemp` with a
new disposable directory (pytest owns and may clear that directory).

Validated on September 24, 2026: **172 Python tests, 45 frontend tests, 11
Chromium integration tests; TypeScript and production build passed**. Two upstream
Python test-client deprecation warnings remain. See [test results](TEST-RESULTS.md).

## Roadmap and history

Certified roadmap:

- Phase 1 — Real Cards / Web Foundation: certified.
- Phase 2 — Library & Browsing: certified.
- Phase 3 — Collection & Variations: certified.
- Phase 4 — Competitive Analytics: certified.
- Phase 5 — Deck Builder: certified September 25, 2026.

- Phase 6 — Archetypes & Decklist Research: ✅ **CERTIFIED** September 25, 2026.

`phase-6-certified-2026-09-25` preserves the certified Phase 6 milestone. See
[Phase 6 architecture, composite algorithm, runtime and QA scope](docs/phase-6-research.md).
Later work includes authentication before hosted private/paid use, Agent with metering,
cross-device persistence, PWA/mobile hardening, and private-alpha QA. Public beta is later.
The Phase 5 certification tag remains unchanged. Phase 6 uses the same stored main-Limitless evidence; no new ingestion or Agent work is included.

Post-Phase-6 integration: [Copy to Deck Builder and Deck Tray List/Gallery](docs/research-copy.md)
are PM accepted (manual QA PASS). Tournament evidence and available composites copy
to new saved editable decks. List/Gallery share the same active deck and controls.
Tag: `phase-6-deckbuilder-integration-2026-09-25`. The original Phase 6 tag is unchanged.

Phase 6.5 — Rules & Interaction Foundation: ✅ **CERTIFIED** September 25, 2026.
Reviewed authority/evidence, deterministic transitions, costs/choices/private usage,
and persistent conditional derivation are proven through Switch, Oddish's printed
preview, Ultra Ball, Evidence Gathering and Rescue Board. Preservation tag:
`phase-6.5-rules-foundation-certified-2026-09-25`. No general gameplay loop, attack
or retreat execution, comprehensive rules corpus, rules UI/API or Agent integration
is claimed. Unknown relevant mechanics remain unsupported.

Non-blocking polish backlog:

- Competitive hover hierarchy: Card Name → Card Info / exact printed text → Owned
  → Statistics. Use deterministic card data, not AI summaries. Documented for later
  polish; Phase 7A does not change hover behavior.

- Deck Tray Gallery sizing/density: explore larger cards, fewer columns, a wider or
  resizable tray, an expandable deck panel, or other visual-density improvements.
  Current sizing is accepted; this is future polish, not a certification blocker.
- Main Deck Builder Gallery +/- control alignment/centering.
- Further finish distinction, intensity, realism, masking, or artistic refinement;
  the current Holo/Reverse visualization and persistent shimmer are accepted.
- Other minor visual inconsistencies found during normal use.

These are future polish items, not Phase 5 certification defects.

See [Phase 2 behavior, API contracts, PM walkthrough and QA scope matrix](docs/phase-2-library.md).
For current controls, use the [Phase 3 QA scope matrix](docs/phase-3-collection.md#mandatory-qa-scope-matrix).
Restart the API and run `npm ci` in `web/` when upgrading from Phase 1.
Browser library URL: `/`; exact-printing detail URL: `/cards/<printing-id>`.
The Phase 2 QA pass adds independent category browsing state, cumulative page
progress and a structured Pokémon **Ability: Yes / No** filter. Empty filter families
are unrestricted; selections OR within a family and AND across families. The
Library displays the newest matching Standard-legal representative per existing
functional-card identity, with a Library-only Basic Energy type grouping, retaining
exact detail IDs. Canonical engine identity and MCP remain unchanged. Restart the API after this
update; no database migration or re-sync is required. Other categories' remembered
queries last for the mounted client session; the active URL survives refresh.

The annotated `pre-web-pivot-2026-09-24` tag preserves Python/Qt/MCP history.
The `web-pivot` development line contains the Figma import and web implementation.
Phase 2 is preserved on `phase-2-library`; Phase 3 on `phase-3-collection`;
Phase 4 on `phase-4-competitive` and its unchanged certification tag.
The complete accepted Phase 5 history is retained on `phase5-deck-builder` and main.
SQLite files, credentials, personal profiles, generated executables and dependencies
are excluded from Git. Never put provider keys in browser configuration.

## Agent conversation logs

The conversational Agent appends every turn to a UTF-8 text file under
`data/conversation-logs/`, using one file per conversation ID. Logs preserve the
user's question, raw provider response(s), safe provider/model metadata, and
PokéLab's final result. They persist across server restarts and remain until you
delete them. API credentials are redacted; system prompts, evidence packets,
provider headers, and exception text are not stored. These are local plaintext
files. To choose another folder, set `POKELAB_CONVERSATION_LOG_DIR` before
starting the API server. The default `data/` directory is excluded from Git.
