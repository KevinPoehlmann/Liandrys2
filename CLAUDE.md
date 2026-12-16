# Liandrys2

League of Legends damage calculator: pick champions, levels, items, runes and a combo of actions, and get the exact damage over time as a graph. It is a long-running personal learning project. The goal is to keep learning AND to finish a V1 (see [ROADMAP.md](ROADMAP.md)).

## Working agreements

- **Never commit or push.** The owner commits everything themselves. Make changes in the working tree, then summarize what changed.
- **Explain, don't just do.** This is a learning project: give reasons and trade-offs, especially for design decisions. Ask before changing data formats (models, formula syntax, DB schema).
- **Code style:** everything in English (names, comments, strings). Few comments. Prefer descriptive names and small, compact functions. Comment only the *why* of non-obvious things (e.g. a League mechanic).
- **Be careful with dependency upgrades.** Library updates have broken the project before. Bump versions one at a time, and only with the tests passing.
- `ToDo.md` is the owner's idea collection. Don't restructure it. Planned (open) work lives in `ROADMAP.md`; finished work and decisions with their reasons move to `docs/decisions.md`, so the roadmap stays short.
- **Save context:** one chat per roadmap step. Read files by headings first, then only the needed sections; keep fixture, log and traceback output short.

## Architecture

```
backend/            FastAPI, one codebase, two apps
  src/main.py       user API   :5000  (read-only routers + /simulation)
  src/admin.py      admin API  :5001  (also mounts the `admin` routers under /admin, /enum, /logs)
  src/server/
    database.py     Motor/MongoDB access, one collection per type, all queries
    migrations.py   ordered migrations per type (`schema_version` per document, stamped by database.py); run from the admin page, the loader waits for it
    errors.py       error responses {detail, code, error_id, action_index?, actor?, origin?} (`internal` hides its text outside the admin app);
                    tracebacks to alerts.log, failed simulations with their request to simulation.log
    tooltips.py     Riot's tooltips with a build's numbers (POST /simulation/tooltips): includes, placeholders through formula.py, markup as styled segments
    loader/         patchloader.py (orchestration) + <type>_source.py / <type>_builder.py per type + cdragon.py
                    (translator) + champion_patcher.py (diff, validation) + patch_source.py (which patches to load)
    models/         Pydantic v1 models (see below); enums.py is the import-free bottom layer (enums ← models ← simulation ← routes), result.py the response format
    routes/         every module exposes `router` (read) and `admin` (write, plus the editor's schema and raw data)
    simulation/     simulation.py (tick queue) + character.py (stats, formulas, applying effects) + pet.py (summoned units)
                    + events.py (queue events) + components.py (QueueComponent, Processed…Properties)
                    + data_checks.py (the admin PUT's dry run and warnings)
                    + setup_hooks.py (code that changes what a champion has before the fight: Hijack)
                    + target_dummy.py (the Practice Tool's dummy, `Setup.dummy` instead of a champion)
  src/tests/        pytest; static CDragon/wiki JSON and wikitext fixtures in tests/static
  src/conftest.py   shared fixtures
frontend/app/       user UI (Vue 3 + Vite + Tailwind + chart.js) :5173 -> proxies to :5000
frontend/admin/     admin UI (Vue 3 + Vite + Tailwind, new code in TypeScript) :5174 -> proxies to :5001
                    views/editor/schema/ = the schema-driven form (logic in utils/schema.ts)
.claude/skills/draft/  `/draft <type> <name>`: AI drafts through the admin API (SKILL.md rules, draft.py brief/format/show/put)
```

**Data flow:** Riot Data Dragon (lists, base stats, images) + League wiki (scraped details) → loader → MongoDB → the admin editor completes abilities/passives by hand → the user picks a combo → simulation → `effect_list` → chart.

**Patch versioning:** every document carries `patch` (its identity, with the name/id). A new patch copies all documents of the old patch forward; a hotfix overwrites its patch in place (`Patch.build` = CommunityDragon build, `Patch.updated_at` = last hotfix run). Champions are diffed against CommunityDragon (`loader/champion_patcher.py`): `changes` (`list[Change]`, source `data` or `patch_notes`) holds only this patch's changes, and an ability loses `validated` only where the change can break its hand-made rules (table in [docs/decisions.md](docs/decisions.md#automatic-patching)). Summoner spells, items and runes patch the same way (`loader/summonerspell_builder.py`, `loader/item_builder.py`, `loader/rune_builder.py`; one spell, item or rune = one slot; Smite's upgrades are spells of their own, taken by script name with Smite's and the pet's values copied in (`upgrade_of`, `pet`); an item's `values` are shared by its active and passives, a rune's are on its passive; stat shards are one document per row with loader-built stats). `validated` means "the manually maintained data is trustworthy for this patch"; `Champion.validated` is computed from its abilities. The admin PUT needs the GET's `ETag` (a hash of the hand-made part) as `If-Match` and refuses a stale one with 412. It copies a save forward into the later patches that still hold an untouched copy (equal hand-made part) of the slot, keeping their validation, and `/history` gives a slot's `changes` since its last validated patch (`routes/patch_history.py`). A patch with `loaded_total_count < total_count` is incomplete (the counters are counted from the documents of its lists' objects), and the next load finishes it first: patched forward from the live patch before it, or loaded fresh if it is the first; newer patches wait. A resumed patch keeps the `build` and `timestamp` of its first run, so a hotfix since then still shows. A hotfix with a failed object keeps the old `build`, so the next run repeats it, and newer patches wait for it. The PBE preview (`Patch.preview`, CDragon's `pbe/` patched forward from live under the coming name, e.g. `16.24.1`) is read-only, skipped by `fetch_patch_latest`, and replaced on each PBE build and on release.

**Models:**
- Every type has `New<Type>` (no id, what the loader writes), `<Type>` (with `_id`) and `Short<Type>` (projection for lists).
- The ability system (`models/rule.py`, see [docs/ability-system.md](docs/ability-system.md)) uses Pydantic 1.10's discriminated unions (`Literal` `type_` + `Field(discriminator="type_")`) and `extra = forbid`. Nested models need no `parse_obj` overrides; the routes take and return the models directly (tests in `tests/test_routes.py`). The hand-entered containers (Ability, Passive, Pet) are `extra = forbid` too, so a typo fails instead of vanishing. Formula fields are typed `Formula`, buff references `BuffName` (plain `str` values; the schema's `format` picks the editor widget), so new fields need them too.
- Champion stats are flat fields (all present), item stats are `dict[Stat, float]` (sparse). This is deliberate.

**Ability system:** abilities, passives and summoner spells hold `rules` (trigger → conditions → actions), `buffs`, `stats`, `inputs` and `stages`; see [docs/ability-system.md](docs/ability-system.md). Values are **formula strings** evaluated in `simulation/formula.py` (`evaluate_formula`, namespace with stats, `target_`/`owner_` prefixes, `stacks_<buff>`, `elapsed_<buff>`, `remaining_<buff>`, `hp_before_hit`, `crit` (in attack rules), `rank`, `level`, `cooldown`, `cooldown_multiplier`, `elapsed`, scenario inputs, and the loader's named values: `BaseDamage` from the container's `values`, `q.TumbleCDReduction` from another slot at that slot's rank). An ability without `stages` isn't entered yet and raises `NotEnteredError`; without `allow_drafts`, an unvalidated one does too, and unvalidated passives and abilities' own rules/stats are left out with a `warnings` entry in the response. Simulation errors are typed (`simulation/exceptions.py`: `ComboError`, `DataError`, `NotEnteredError`, `NotSupportedError`) and `located` adds where they happened.

**Game rules:** [docs/league-mechanics.md](docs/league-mechanics.md) collects the live League mechanics (mitigation order, crit, shields, CC, movement speed, ...) with what the simulation does today. Check it before building simulation logic.

**Simulation:** one tick is 0.033 s like the game server (`TICK_SECONDS`, `TICKRATE` ≈ 30.3). Convert seconds only with `to_ticks` (rounds up to whole ticks and removes float noise). `Simulation.do_combo` runs one lane per champion on one clock: each champion's actions in their order, the one that can start first goes next, and a cast only locks its own caster. `Character.do_action` returns `RuleEvent`s that the simulation queues by tick (delay, travel time); buffs add `BuffTick`/`BuffEnd` events, pets `PetAttackDue`/`PetExpire`. `_process_tick` runs the rules into `QueueComponent`s, and each target `take_effects` (resistances, shields, heals, CC). The simulation owns time; the Character only reacts. Besides the `effect_list`, the response carries the timeline (`actions`, `statuses`, `buffs`) and the stat timeline (`stats`: a snapshot per champion whenever health, resource, shield or stats changed); `Simulation.setup_info` (`POST /simulation/setup`) gives the setup panel's stats and evaluated input bounds; `POST /simulation/contribution` runs the combo once per item of one side without it and once without any (leave-one-out, the coloring "by item").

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
