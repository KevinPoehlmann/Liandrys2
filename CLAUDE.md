# Liandrys2

League of Legends damage calculator: pick champions, levels, items, runes and a combo of actions, and get the exact damage over time as a graph. It is a long-running personal learning project. The goal is to keep learning AND to finish a V1 (see [ROADMAP.md](ROADMAP.md)).

## Working agreements

- **Never commit or push.** The owner commits everything themselves. Make changes in the working tree, then summarize what changed.
- **Explain, don't just do.** This is a learning project: give reasons and trade-offs, especially for design decisions. Ask before changing data formats (models, formula syntax, DB schema).
- **Code style:** everything in English (names, comments, strings). Few comments. Prefer descriptive names and small, compact functions. Comment only the *why* of non-obvious things (e.g. a League mechanic).
- **Be careful with dependency upgrades.** Library updates have broken the project before. Bump versions one at a time, and only with the tests passing.
- `ToDo.md` is the owner's idea collection. Don't restructure it. Planned (open) work lives in `ROADMAP.md`; finished work and decisions with their reasons move to `docs/decisions.md`, so the roadmap stays short.
- **Save context:** one chat per roadmap step. Read files by headings first, then only the needed sections; keep fixture, log and traceback output short. `docs/decisions.md` is ~300 KB: list its headings (`grep -n '^#'`), then read one section.

## Architecture

```
backend/            FastAPI, one codebase, two apps
  src/main.py       user API   :5000  (read-only routers + /simulation)
  src/admin.py      admin API  :5001  (also mounts the `admin` routers under /admin, /enum, /logs)
  src/server/
    database.py     Motor/MongoDB access, one collection per type, all queries
    migrations.py   ordered migrations per type, run from the admin page; the loader waits for them
    errors.py       error responses with an `error_id`; tracebacks to alerts.log, failed simulations to simulation.log
    tooltips.py     Riot's tooltips with a build's numbers (POST /simulation/tooltips)
    loader/         patchloader.py (orchestration), patch_source.py (which patches to load), <type>_source.py / <type>_builder.py
                    per type, cdragon.py (translator), champion_patcher.py (diff, validation)
    models/         Pydantic v1; enums.py is the import-free bottom layer (enums ← models ← simulation ← routes),
                    request.py / result.py = the simulation's request and response, ownership.py = hand-made vs. loader-owned fields
    routes/         every module exposes `router` (read) and `admin` (write, plus the editor's schema and raw data)
    simulation/     simulation.py (tick queue), character.py (stats, applying effects), formula.py, pet.py, events.py, components.py,
                    data_checks.py (the admin PUT's dry run), setup_hooks.py (Hijack), target_dummy.py
  src/tests/        pytest; static CDragon/wiki fixtures in tests/static
  src/conftest.py   shared fixtures
frontend/app/       user UI (Vue 3 + Vite + Tailwind, TypeScript in views/combo/) :5173 -> proxies to :5000
frontend/admin/     admin UI (Vue 3 + Vite + Tailwind, new code in TypeScript) :5174 -> proxies to :5001
                    views/editor/schema/ = the schema-driven form (logic in utils/schema.ts)
.claude/skills/draft/  `/draft <type> <name>`: AI drafts through the admin API
```

**Data flow:** Data Dragon (lists, images) + CommunityDragon (numbers, tooltips) + League wiki → loader → MongoDB → the admin editor completes abilities/passives by hand → the user picks a combo → simulation → `effect_list` → chart.

**Patches:** every document carries `patch` (its identity, with the name/id). A new patch copies the old patch's documents forward and diffs them against CommunityDragon; a hotfix overwrites its patch in place. `changes` holds only this patch's changes. `validated` means "the hand-made part is trustworthy for this patch": a change that can break the rules takes it away. The PBE preview (`Patch.preview`) is read-only. Before touching the loader or the saving path, read the sections in [docs/decisions.md](docs/decisions.md): "Automatic patching" (validation table, hotfixes), "Review at the end of Phase 3" and "Review of the loader" (resuming, counters), "PBE preview", "Smite upgrades".

**Saving:** the admin PUT takes only the hand-made part, needs the GET's `ETag` as `If-Match`, runs the data checks and copies the save forward into later patches that still hold an untouched copy (decisions "Hardened PUT", "Data checks on PUT", "Stale saves", "Validating across patches").

**Models:**
- Every type has `New<Type>` (no id, what the loader writes), `<Type>` (with `_id`) and `Short<Type>` (projection for lists).
- Rules (`models/rule.py`) are discriminated unions (`Literal` `type_` + `Field(discriminator="type_")`). Rules and the hand-entered containers (Ability, Passive, Pet) are `extra = forbid`, so a typo fails instead of vanishing.
- New formula fields are typed `Formula`, buff references `BuffName` (plain `str` values; the schema's `format` picks the editor widget).
- Champion stats are flat fields (all present), item stats are `dict[Stat, float]` (sparse). This is deliberate.

**Ability system** ([docs/ability-system.md](docs/ability-system.md)): abilities, passives and summoner spells hold `rules` (trigger → conditions → actions), `buffs`, `stats`, `inputs` and `stages`. Values are formula strings evaluated in `simulation/formula.py`; the variables are listed in "Formulas" there. An ability without `stages` isn't entered yet and always raises `NotEnteredError`. Without `allow_drafts`, casting an unvalidated one does too, and unvalidated passives and abilities' own rules/stats are left out with a warning (decisions "What the user sees when something can't run").

**Simulation:** one tick is 0.033 s like the game server; convert seconds only with `to_ticks` (rounds up, removes float noise). `Simulation.do_combo` runs one lane per champion on one clock (decisions "Timeline: one lane per champion"). The simulation owns time and queues events by tick; the Character only reacts ("Runtime" in ability-system.md). Errors are typed (`simulation/exceptions.py`), and `located` adds where they happened. Besides `POST /simulation/v1` (effects, timeline, stat timeline) there are `/setup` (stats and input bounds for the setup panel), `/contribution` (leave-one-out per item) and `/tooltips`.

**Game rules:** [docs/league-mechanics.md](docs/league-mechanics.md) collects the live League mechanics (mitigation order, crit, shields, CC, movement speed, ...) with what the simulation does today. Check it before building simulation logic. In-game measurements follow [docs/measuring.md](docs/measuring.md).

## Commands

```bash
docker compose up                       # full stack (mongo :27017, mongo-express :8081, both APIs, both UIs)
bash scripts/deploy-pi.sh code|data|all   # Raspberry Pi: pull + rebuild there / copy the local DB and images over (Git Bash: PowerShell's `bash` is WSL, without the SSH key)

cd backend && .venv/Scripts/python -m pytest -q        # all tests (Windows venv)
cd backend && .venv/Scripts/python -m pytest -q src/tests/test_simulation.py
cd frontend/admin && npm test && npm run typecheck   # Vitest (pure modules) + vue-tsc
cd frontend/app && npm test && npm run typecheck     # same for the user UI
```

- Do **not** add an `__init__.py` to `backend/`, or pytest breaks.
- Tests must not touch the real DB. Mock every `db.*` call. Check with an unreachable DB: `MONGODB_HOST=127.0.0.1 MONGODB_PORT=1 MONGODB_USER=x MONGODB_PASSWORD=x pytest`.
- Tests that store images monkeypatch `images.IMAGE_DIR` (see `tests/test_images.py`), or they write into the real `src/images`.
- Debugging in Docker: uncomment the debugpy entrypoint and port in `docker-compose.yml`, then use "Attach to FastAPI (Docker)" in VS Code.
- After renaming tests via script, VS Code's Testing panel needs "Refresh Tests".
- Vitest on Windows finds "no test suite" when the shell's path starts with a lowercase `c:\`; run it from `C:\…`.

## Gotchas

- Everything runs in dev mode with no auth or security on purpose. Credentials come from env vars, set in `docker-compose.yml`.
- A change to the stored format needs a step in `migrations.MIGRATIONS` and a higher `database.SCHEMA_VERSIONS` (a test checks both). So does a change to the **meaning** of a stored value, even when the format stays (owner): when a buff's `duration "0"` changed from endless to 0 s, no migration ran and entered champions kept the old meaning unnoticed.
- Python 3.11 in the container. Pydantic v1 (the v2 migration is planned, but only after everything else is polished).
- `requirements.txt` is a UTF-16 `pip freeze` with unused libs.
