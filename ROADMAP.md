# Roadmap to V1

`ToDo.md` stays the idea collection. This file is the plan: what V1 means, and the order to get there.

## What V1 means

- **User side:** nearly all champions, items, runes and summoner spells work. Real oddballs (e.g. Aphelios) may be missing. Click a combo together and see the damage in the graph.
- **Admin side: complete.** Every ability/passive, except the weirdest, can be clicked together in the editor. Migration is complete.
- **Data checks:** every manual change sent to the server is checked automatically, so no ability gets entered that the simulation can't run.

**The constraint that sets the order:** Riot patches every 2 weeks. Once real data entry starts, `changes` pile up whenever work pauses. So data entry comes **last**. Everything that changes the data format or the amount of manual work per patch has to be done first.

---

## Phase 0: Safety net ✅

Done, see [docs/decisions.md](docs/decisions.md#phase-0-safety-net).

## Phase 1: Simulation correctness ✅

Done, see [docs/decisions.md](docs/decisions.md#phase-1-simulation-correctness).

## Phase 2: Ability system (data model) ✅

Done, see [docs/decisions.md](docs/decisions.md#phase-2-ability-system-data-model). Design in [docs/ability-system.md](docs/ability-system.md).

## Phase 3: Loader with little manual work per patch ✅

Done, see [docs/decisions.md](docs/decisions.md#phase-3-loader-with-little-manual-work-per-patch), incl. the PBE preview and the review at the end. Throwaway DB for real runs: `liandrys-patchtest`, port 27018, kept for further runs and Phase 4.

## Phase 4: Admin side complete

- [x] **Rule editor** for the new format: rules (trigger, conditions, actions), buffs, stats, inputs, stages, pets, `Custom`. Values reference the named values from the loader. Shows the texts next to it: the `tooltip` and the raw data. Schema-driven (decisions "Rule editor"), in parts:
  - [x] Backend: `GET /admin/<type>/schema` (editor schema) and `GET /admin/<type>/{id}/raw` (raw data per container)
  - [x] Generic `SchemaForm`: one recursive component for objects, lists, enums, optional fields and the action union; replaces the old effect components, which are deleted
  - [x] Widgets: formula fields show the named values (the container's and the other slots' `q.X`), buff names are a dropdown of the document's buffs; a click on a named value inserts it at the cursor of the last focused formula field
    - Idea: the same marker for `SummonProps.pet` (the document's pets), `Rule.for_each` (its `many` inputs) and `Rule.outcome` (the stage's outcomes); `stacks_<buff>`/`elapsed_<buff>` as chips
  - [x] Editor page layout: one `EditorPage` (tabs per container, texts and named values | form), readable tooltips, the wiki's texts from the raw route
  - [x] Damage classification and counters as a text next to the notes (see decisions "Rule editor")
- [ ] Aphelios: only Q, W and R, and his abilities don't rank up; he levels stats instead (`ApheliosPBuffAD/AS/AP` stacks × `ADPerRank` …), his Q cooldowns scale with level, and his weapons are five Q spells of their own. Check how `rank`, the slots and the editor fit him before his data entry
- [ ] **Spell shields** (V1: one blocks the damage of a whole spell, e.g. Banshee's Veil, Sivir E, Morgana E, Edge of Night, Nocturne W). Before data entry, because every ability needs to say whether it is blocked:
  - Data: a "blocked by spell shields" flag per ability (format to decide: per ability or per rule/action; Darius W blocks its whole attack), defaulted by the loader from the wiki's `spellshield` field (a plain boolean, less affected by the wiki's classification rework), editable by hand
  - Simulation (rules in docs/league-mechanics.md, "Shields"): a spell shield buff that blocks all instances of one hostile ability within 0.1 s, then breaks; secondary effects (stacks, refunds) still happen; it takes priority over damage shields
- [ ] Loader defaults for `cost_resource` and `cast_time` (`initial_structure` sets only `cost`, `cooldown`, charges): `cost_resource` stays `NONE`, so champion abilities cost nothing in the simulation until entered by hand. Default it from `Champion.resource_type`; take `cast_time` from CDragon if it has it
- [ ] Pet stats from CDragon: pets are characters of their own (`annietibbers`) with a `CharacterRecord`, so `champion_stats` almost fits (windup, range, movement speed). Their real health comes from the summoning ability's calculation (`TibbersTotalHP`), the record's 850 + 150 per level look like placeholders. Tibbers' base attack speed 1.736 is the top of the enrage table (decays through `TibbersAttackSpeedDecay`?)
- [ ] Pet snapshots: Tibbers keeps Annie's AP from the moment he spawns, but today every pet formula reads the owner's current stats. The pet instance should hold its owner-dependent values, evaluated once at the summon; the pet definition says which ones snapshot (other pets may scale live)
- [ ] **Validating across patches** (`changes` only holds the changes of its own patch, see Phase 3):
  - Editing an ability whose previous patch is unvalidated shows a warning (not a block) with the `changes` of every patch since the last validated version, so they can be built in one go. A patch can be skipped (e.g. Riot reverts a change one patch later)
  - No warning for abilities that were never validated: they are entered from the current data
  - Validating copies the hand-made part (rules, buffs, stages, …) forward into every later patch that is still unvalidated; `values` stay per patch. A later patch that was already edited by hand is not overwritten silently (hint, you decide). The later patches stay unvalidated, they have their own `changes`
  - Idea: also copy backward into older patches as long as the ability had no `changes` in between (first entry in 26.30 also fills 26.29, … until the patch after which a change appears)
- [ ] Migration (needed from the fresh load on): `schema_version` per document, an ordered list of migrations, `update_many` instead of one-by-one updates, migrations for all types
- [ ] Translator leftovers that need the editor or the extra abilities (all reported by the loader, see decisions "Translator: what stays reported"): 39 hashed buff names (two K'Sante buff counters, Elise R's `{e6fdcc5d}`), Elise R's `ExternalNamedDataValue` (her spider E)
- [ ] Log view: probably fixed once the loader is async (Phase 3); also handle the polling race at start
  - Idea: load progress ("Champions 87 / 173"). The loader stores the patch document with its totals at the start (like the PBE preview), and `/patch/load/status` counts the patch's documents on each poll (`database.count_patch_documents`, the same query the loader uses at the end), so there is no second counter. Today the counters only reach the DB when the load is done

Open findings of the simulation review (the review and the fixed ones: [docs/decisions.md](docs/decisions.md#simulation-review)).

Findings in `character.py` (repro combos in brackets; fix each with a regression test):
- [ ] `_action_delay` calls `_remove_expired_status_effects` with the future candidate tick and deletes statuses early (untargetable, Grievous Wounds, slows). [Vayne BA, Vladimir W then Q: the attack hits him in the pool]
- [ ] Expired slows, cripples and blinds still count when no action was checked since (`_get_slow_value`, `_get_cripple_value`, BLIND in `_basic_attack`): filter by `end > current_tick`
- [ ] Damage and heals go negative after an overkill (current-health formulas like Mist's Edge below 0 HP; life steal drains). Clamp at 0
- [ ] Two executes in one tick each take the full remaining health: use `current_hp - total_damage`. [Riven + Collector + BotRK vs Darius at 150 HP]
- [ ] Current HP doesn't follow max-HP changes (heals fill buff-made "missing" HP, current > max after the buff). [Vladimir + Conqueror, Q E R]
- [ ] Dead characters keep regenerating (shrinks the overkill in the chart)
- [ ] Damage sub type `Adaptive` is dealt as true damage: resolve it or raise NotSupported
- [ ] A recast pushed past its window (delay, waiting for mana) starts as a new first cast while on cooldown. [Riven Q, Q(delay=5)]
- [ ] Every recast stage pays the full cost again (only stage 0 should; a costly recast can use a PayCost rule). [Urgot W, W]
- [ ] Rank-0 abilities can be cast: ComboError in `_do_ability`
- [ ] A cooldown deferred until a buff ends uses the value from the cast start, ignoring later reductions: compute it in `remove_buff`. [Vayne Q, R, BA]
- [ ] `cooldown_starts_after` only works for buffs on the caster (`pending_cooldowns` is looked up on the bearer)
- [ ] Extra slots (Nidalee cougar `x1`…) fail trigger filters, `Buff.blocks` and lock/dash exceptions written for their home key: Sheen doesn't proc from cougar spells
- [ ] A blinded attack still applies on-hit/on-get-hit (BotRK, Sheen, Thornmail)
- [ ] `resource_ready` predicts health regen without Grievous Wounds, so the cast starts and then fails with "Not enough health"
- [ ] `PetCharacter` inherits `_get_bonus_attackspeed`, which reads `self.champion`: a pet formula with `bonus_attackspeed` crashes
- [ ] Dash, buff-duration and cast-time formulas see `distance` as 0
- [ ] Stasis uses the first status entry instead of the latest end

Findings in `simulation.py` (repro combos in brackets; fix each with a regression test):
- [ ] The `Attack` action ignores blind: a blinded Urgot's Purge shots deal full damage and apply on-hit (league-mechanics: blind prevents the hit). Use amount 0 like `_basic_attack_rule`
- [ ] `on_interval` rules run directly in their tick (`_run_tick`), so their `delay`, `speed` and `for_each` are ignored. Queue them through `_queue_rule`
- [ ] `for_each` isn't expanded for rules that skip `_queue_rule`: zero-delay on-hit/on-get-hit rules (`_on_hit_components`) and zero-delay arrival rules (`_arrival_events`) run once without `each` (FormulaError)
- [ ] An action's `actor` and `target` aren't checked. An id that isn't in the simulation (`blue.tibbers`, also before the summon) raises a raw KeyError inside the `except` of `do_action` (no ComboError, no location); a self-target (`blue` → `blue`) hits itself. ComboError in `_check_slot`
- [ ] `_attack` reads `owner.champion.missile_speed`: a pet's `Attack` crashes (pets have no `champion`), and a melee form (Nidalee cougar, `range_type`) still gets the champion's missile travel time. Use the speed logic of `_basic_attack_rule`
- [ ] `_attack` copies `damage_factor` and `crit` of the triggering event (`replace(event, ...)`): an `Attack` in an on-attack/on-hit rule of a Purge shot deals 50 % base damage and takes over the shot's crit choice. Reset both
- [ ] `Character.lock` replaces the running lock, so a `Lock` rule or a windup cancel that ends earlier than a dash lock cuts the dash lock short. [Riven Q3 once it dashes, `riven_q_cancel` 1: the next action starts mid-dash] Keep the later end
- [ ] The slot is resolved before waiting (`resolve_slot` in `do_action`): if a replacing buff ends or starts during the wait, the action casts the wrong ability. [A Hwei-style short subcast buff, then Q(delay=…)] Resolve again after the wait
- [ ] Rules queued into the current tick (damage triggers, `on_stack`, `on_dash_end`, a summon's start rules) run in a later pass, after that tick's `BuffEnd`/`PetExpire`, while interval rules and pet attacks on an end tick still see the buff. [Electrocute: a hit on the end tick of its counter starts over at 1 stack] Handle buff ends once the tick's queue is empty
- [ ] Endless durations crash: `to_ticks(inf)` raises OverflowError for a pet's, shield's, status' or lock's duration, and a pet `duration` of 0 expires at once (a buff's 0 means endless). Pick one convention
- [ ] `on_debuff_dealt` decides "DoT" by the interval string (`!= "0"`): an interval formula that evaluates to 0 (`by_rank(0, 0, 0, 0, 1)`) still counts as a DoT. Use the evaluated interval
- [ ] `Equal` conditions compare floats exactly (`_holds`): a full-HP check can fail after a heal or regen by float noise. Use `math.isclose`
- [ ] `travel_time` treats a decelerating missile (negative acceleration) as constant speed and one that starts at speed 0 as instant. Solve it or raise NotSupported
- [ ] The comment on `Simulation.cast_gates` says the key holds the rule; it holds the slot (per container)

Findings in `pet.py`, buffs and `formula.py`:
- [ ] A pet's passive buff runs in the context of whoever applied it. Applied by the owner (Annie's stun puts `tibbers_enrage` on the `pet`), its formulas read the owner's stats, `owner_ap` is unknown (FormulaError) and its rules belong to the owner (`self` is Annie); applied by the pet, they read the pet. A refresh keeps the first applier (`BuffInstance.source`). [A Tibbers buff with `0.1 * owner_ap`, applied by Annie] Make the pet the source of its own buffs
- [ ] Pet formulas read `rank_q` … `rank_r` as 0, and `cooldown` raises "r has no cooldown": `FormulaNamespace` asks the pet (no abilities), while `rank`/`by_rank` come from the owner. [`rank_r` in a Tibbers formula at R rank 2: 0] Delegate `get_rank`, `get_max_rank`, `get_cooldown`, `get_cooldown_multiplier` to the owner, like `get_penetration`
- [ ] Pet passive inputs can't work: `PetCharacter` builds its own `scenario` from them, but its formulas read the owner's (FormulaError) and the owner rejects them (ComboError); the dry run passes because it never reads a pet's armor or MR. A pet rule's `for_each` reads the pet's scenario, not the owner's. Use the owner's scenario and let the owner declare its pets' inputs (also in `reject_reserved_inputs`)
- [ ] A pet without an `attackspeed` stat crashes at its first attack with a raw "ZeroDivisionError" (`1 / _get_attackspeed()`). Require it in the `Pet` model or raise a DataError
- [ ] `elapsed` counts from the first application (`BuffInstance.start`): a refresh restarts the duration and `elapsed_<buff>` but not `elapsed`, and a slowed buff (`slowed_while`) still decays at full speed. [Annie E's `MoveSpeedCalc * max(0, 1 - elapsed / MovementSpeedDuration)` stays 0 after a refresh] Decide; e.g. keep the tick of the last (re)application in `BuffInstance` (the interval rhythm keeps `start`)
- [ ] `by_level` doesn't check the level: level 0 silently reads the level-20 value (`values[-1]`), 21 raises a raw IndexError, and `V1Request` takes any level. Check `1 <= level <= MAX_LEVEL` in `by_level`, bound the request's levels (request format, decide first)
- [ ] `evaluate_formula` lets other errors through untyped and without the formula (`floor(inf)`: OverflowError, `ad.x`: AttributeError, a cooldown formula reading `cooldown`: RecursionError), and a NaN result (`0 * inf`) passes into the response, where the JSON encoder refuses it (500). Catch those too and reject NaN
- [ ] The comment "An empty __builtins__ keeps eval away from open/import" is wrong: `q.__class__.__init__.__globals__['__builtins__']['__import__']` reaches everything. Fine in dev mode, but fix the comment, or check the formula's AST (names, numbers, operators, calls of the known functions, attributes only after slot prefixes), which also gives the PUT clearer errors

AI drafts as a pilot, in Claude Code sessions on the Pro subscription (no API key, no app integration yet; the rule editor stays for review and for the cases the AI gets wrong):
- [ ] Workflow: Claude Code reads the raw data, writes the rules and sends them through the admin PUT, so the data checks apply like for manual entry
- [ ] The AI writes only the **structure** (trigger, conditions, actions) and references the scraped named values. It never writes numbers itself
- [ ] Output is validated by the PUT: the rule models (`extra = forbid`), then the dry-run simulation of the data checks
- [ ] A human reviews in the editor, and only a human sets `validated`
- [ ] Pilot: draft a handful of champions, items, runes and summoner spells, so Phase 5 has finished objects to test the frontend with

- [ ] **Editor ergonomics** (after the pilot, because reviewing the drafts is the first real work in the editor and shows what actually slows it down): Phase 7 means hundreds of objects plus the rework every patch, so every saved click pays off many times. Collect the pain points during the pilot, then fix them; e.g. collapsible sections, jumping between champions, validation errors at the field, an overview of what is still unvalidated. Visual polish of the admin UI stays after V1

## Phase 5: User side V1

- [ ] Pass runes, summoner spells, item passives/actives and distance from the route into the simulation
- [ ] Crits in the UI: pick crit/no crit per attack below a threshold (e.g. 5 attacks) and show how likely that number of crits is (pseudo-random algorithm, docs/league-mechanics.md); expected value above (`Action.crit` = None)
- [ ] Item groups from `limitations` ("Limited to 1 Spellblade item"): reject two items of one group when picking items
- [ ] Champion-bound items (`Module:ItemData`'s `champion`): Gangplank's R upgrades (3901–3903, bought with Silver Serpents; they buff his R), Kalista's Black Spear (also Sylas), Fiddlesticks' Scarecrow Effigy. They load as normal items today; show them only to their champion. Data Dragon names the upgrades with markup (`<rarityLegendary>Fire at Will</rarityLegendary><br><subtitleLeft>…`), which needs cleaning
- [ ] Scenario inputs in the UI: stack configuration (placeholder today, e.g. Veigar Q kills) and checkboxes like "wall behind the target" (Vayne E `terrain`)
- [ ] Starting form for form champions (Elise, Gnar, Jayce, Kayle, Nidalee): the user picks the form the fight starts in. The champion's stats are the form of its CDragon record (Jayce: hammer, melee, missile 0). The other form's range, range type and missile speed (Jayce's `JayceRangedAttack` 2000, Draven's script missiles `DravenAttackP_*` 1600) aren't loaded yet; decide the data format (form stats per champion vs. stages with stat overrides) before
- [ ] Sylas' Hijack: setup hook `custom_setup` (docs/ability-system.md, "Escape hatch") puts the opponent's R into an extra slot (`rank_from: R`), plus an AD-to-AP switch in the `FormulaContext`. Check the stolen ult's cooldown on the wiki first. Oddballs (form-changing ults, Heimerdinger, Karma, Udyr, Kassadin, Kog'Maw) may stay missing
- [ ] Target kinds before data entry: a `target_kind` (champion / minion / monster / epic monster / structure) that conditions and formulas can read, so rules like "deals 300% to monsters", "capped at 400 against monsters" or "doesn't affect structures" get entered once in Phase 7 instead of re-entered later. Only the vocabulary for V1; the targets themselves are post-V1 (see "Other targets"). Cheap insurance: the values (e.g. Yone W against minions) already come from CDragon
- [ ] Ability points: lowering the level should drop excess points
- [ ] Ignore outdated simulation responses (race when clicking fast)
- [ ] Error display: show what doesn't work instead of a blank page. A `getJson(url, what)` wrapper in `utils/fetch.ts` for every fetch (today `onMounted`/`loadPatchData` check neither `res.ok` nor errors), an error bar naming the function ("could not load items for patch 25.1", error id), reactions per `code` (e.g. "Veigar Q isn't entered yet"), and `app.config.errorHandler` as the last net for render errors
- [ ] Decide how much of an error the user sees per `code`. Today `detail` carries the full message, internals included (fine in dev mode)
- [ ] Look over the simulation with the UI in hand. Open question: one timeline for both champions (today: the next action waits for the previous cast, so Red can't act during Blue's cast) or one per champion (defender actions like shields or Zhonya at the same time). Decides the `Action` format and whether the combo UI has one lane or two; `windup_cancel` resetting `self.tick` is already a workaround for per-champion timing
- [ ] UI layout via clickable mockups (after the timeline decision, before the Vue work): HTML mockups with fake data of the core view (champion setup, combo builder, chart): the current `frontend/app` design (screenshots from the Pi) plus two alternatives, compare by using them, then merge. Visual polish stays after V1

## Phase 6: AI drafts, improved and scaled

Builds on the Phase 4 pilot with what Phase 5 taught. Speeds up Phase 7.

- [ ] Fold the format changes from Phase 5 into the prompt and schema
- [ ] Measure accuracy: draft the hand-checked set (test group + pilot) again and compare with the stored rules
- [ ] Claude API from the admin backend (API key, billed per token: a few dollars to tens of dollars for the initial load, cents per patch)
- [ ] Admin editor: a "Draft with AI" button fills the form
- [ ] Draft in bulk for everything that is still missing; a human reviews, and only a human sets `validated`
- [ ] Per patch, draft only new or structurally changed abilities automatically (which ones changed is detected by the loader, Phase 3)

## Phase 7: Data entry ⏱️

The clock starts here. Enter champions, items and runes, working from the "only show invalid" list.

---

## After V1: user comfort

Ideas collected for later; mostly frontend.

- Champion selection: class filter with the Data Dragon `tags` (Fighter, Mage, …; not positions, the champion model doesn't store them yet)
- Item shop like in game: tag filters (Data Dragon item `tags`) and a build tree from `from`/`into`
- Damage summary: total physical / magic / true taken, and a breakdown per source
- Item contribution to damage, healing and mitigation (the defender's items: damage taken with vs. without), plus gold efficiency (contribution per gold, "which item paid off most"). Direct procs via the result's origin (see Phase 2). Stat contribution through extra simulations: leaving one item out double-counts or loses synergy (stats amplify each other), Shapley values split it fairly (average marginal contribution over all item subsets, the parts add up to the total; 6 items = 64 runs, check the run time). Cheaper default: leave-one-out per item in this build (n + 1 runs, synergy counted in each item's value); a "split synergy" checkbox switches to Shapley. Decide when we get there
- Quick rune pages: first by hand in the admin editor or "recently used" in the browser; later aggregated from the Riot Match-V5 API, which would also give positions for a position filter (needs a production API key, rate limits, a collector job). Riot offers no recommended pages through the API
- Import from a past game: Riot ID → match list → pick a match and a minute → champions, levels, runes, summoner spells, items and ability points of both sides are filled in. Sources: Match-V5 match details (champion, runes, summoners) and timeline (per-minute frames with level; item purchase/sell/undo/destroy and skill level-up events, replayed up to the chosen time). Not in the data: stacks (Veigar Q, Mejai's), so they stay manual. Needs the same production API key as the rune pages, and data for the match's patch (older patches may be missing or unvalidated)
- Build comparison: run the imported state and one or more variants ("Item X instead of Y") side by side in the chart, so you can see which item would have been better at that point
- Preset combos per champion, in this order: (1) generated without data: "every ability once" and "everything on cooldown for n seconds", ranked by damage through the simulation; (2) saved by the user ("my combos", browser storage first); (3) hand-made ones in the admin editor for well-known combos (e.g. Riven fast combo), maybe drafted by the AI from the wiki's ability descriptions; (4) later shared user combos with votes, like the feedback page. Waits for the `Action` format decision in Phase 5 (one or two lanes), since a stored combo is a list of actions
- Other targets instead of a champion, in this order: (1) dummy with editable HP, armor, MR (and maybe level), close to the Phase 4 dummy of the data checks; (2) jungle monsters, dragons and Baron: stats scale with game time / level, Smite and jungle items react to them, plus their own mechanics (elemental dragons, Baron's damage reduction; check the wiki); (3) turrets: mostly basic attacks only, many abilities and on-hits don't affect structures, plus plating, fortification and resistances over time. Monster and turret stats from CDragon's map data or the wiki (unverified). Needs `target_kind` (Phase 5) and a target that is a stat block instead of a champion
- Tooltips: hovering an ability, item, rune or summoner spell shows its description and values (from the raw data, see Phase 3). Riot's tooltip placeholders are our named values, so they can be filled with the current rank and stats ("220 magic damage" at 100 AP); a few (`@f1@`) are computed by the game at runtime and stay unknown
- Viego's possession (low priority): in a 1v1 the kill ends the fight, so only as a start scenario "Viego as X". Mostly the Character of X with Viego's R, but Viego's level, runes and summoner spells, no mana costs, X's passive lost, Viego's Q passive kept. Ending it mid-fight (10 s or R cast) needs a Character rebuild; watch active buffs from slots that disappear
- About page: what the app does, how to use it, how the simulation works and its limits; also the home of the Riot disclaimer
- Feedback / bug report page (once things run roughly): pick champion (or item/rune) + ability, the patch is filled in automatically. Before submitting, show the open reports for that selection with a "same problem" (+1) button, so duplicates become votes instead of new reports. Admin UI gets a list to work through (open / fixed / rejected). Note: this is the first write endpoint on the user API, so it needs spam protection (rate limit, maybe a captcha) and its own collection with insert rights only (fits the separate Mongo users in the backlog)
- Production: disclaimer "not affiliated with Riot Games", register the project in the Riot Developer Portal

## Backlog (after V1 or when needed)

- Items: `ByItemEpicnessCountCalculationPart` ("per legendary item") stays reported. In 16.23 only the old mythic passives' leftovers use it (Goredrinker, Galeforce, …; also Guinsoo's, Evenshroud, Radiant Virtue), none in a live tooltip; translate it once a tooltip uses it again

- Pydantic v2, only once everything else is polished
- Security/production: separate Mongo users (`read` for the user backend, `readWrite` for admin), `.env` instead of credentials in compose, no public Mongo/admin ports, production build + nginx, safer `eval`
- Raspberry Pi: deploy without swapping lines (env vars / override file)
- Housekeeping: `requirements.txt` as UTF-8 with direct deps only, Python 3.11 locally too, node 18 → current LTS, unused `axios` in the user app
- Tests: replace hand-made fakes with real models or `Mock` (Pylance warnings)
- `database.py`: wrong logger name, extra `id` field on update, `clear_patch` ignores `patch_left`
- `logger.py`: duplicate formatter, handlers attached twice, `read_text` without encoding
- Routes: duplicate `parse_from_request`, enum endpoints duplicating `/enum`
- Stopping dashes: Poppy W (knock-up, then grounded and slowed), knockdowns and airborne stop a dash mid-way; root stops a few (wiki, Dash). Take the `DashEnd` out of the queue, so the arrival rules never run. Build it when Poppy or a knockdown is entered
- Crit windup: a crit uses the timing of its `critAttacks` slot (practice tool: Karthus' crit leaves ~0.07 s later, see decisions "Windup checked"). Load a `crit_windup` per champion and use it when an attack crits; a new champion field, so decide the format first
- Locks after the cast time: about a dozen abilities lock attacks, movement or one ability for 0.05–0.5 s after the cast time (wiki notes; Riven Q has no numbers at all, but measured: Q1/Q2 deal their damage on the first animation frame, Q3 on landing 0.400 s = 12 ticks after the cast; animations 0.774 / 0.677 / 0.903 s, see decisions, "Dashes"). Enter them by hand as a rule when the ability is entered; a `Lock` kind like "attacks only, X s after the cast" once several need it (see decisions, "Cast times and animations")
- Decide: champion stats `int` vs `float` (Pydantic v1 silently truncates floats in `int` fields)
- ~~Manual effect data lives per patch: fixes in older patches don't reach newer ones~~ (Phase 4: validating copies forward)
- Roles (live patch): top laners reach level 20 (formulas already expect 20 values; the user UI still caps at 18), and each role brings small perks that the request has to ask for
- Mechanics gaps from [docs/league-mechanics.md](docs/league-mechanics.md) (each ⚠ there), build when a test group member or item needs it: resistance reduction with negative resistances, base/bonus resistance split, damage amplification/reduction, bonus crit damage, attack speed cap/floor, attack reset cancelling a windup, ultimate haste and haste cap, heal and shield power, Grievous Wounds, life steal/omnivamp stats, shield types (spell shields are in Phase 4), tenacity groups and tenacity from buffs, missing CC types (root, polymorph, charm, flee), multiplicative movement speed bonuses and slow resist, effects before the end of a cast time, channels, pets
- ARAM mode: per-champion modifiers (damage dealt/received, healing, shielding) applied by the simulation; items already have `maps`. Per-map ability values (e.g. Arena Aatrox R) are not planned for V1
