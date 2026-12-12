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

## Phase 4: Admin side complete ✅

Done, see [docs/decisions.md](docs/decisions.md#phase-4-admin-side-complete). The pilot's format gaps that only Aphelios or 2v2 need went to the backlog; reviewing the re-drafted pilot objects moved to Phase 5, to test them with the UI.

## Review at the end of Phase 4

`/code-review xhigh <path>`, one piece per fresh chat, most risky first. Baseline: the last review's fixes end at `59b96e9` (2026-12-01); everything after it is unreviewed. Findings get fixed with a regression test, or moved to Phase 5 / the backlog.

- [x] `simulation/character.py` (~450 changed lines: damage modifiers, triggers, attacks, casts/stages/locks, DoT ticks)
- [x] `simulation/simulation.py` + `events.py` + `components.py`
- [x] `simulation/pet.py` + `formula.py` + `data_checks.py`
- [x] Saving path: `routes/helpers.py`, the type routes, `routes/patch_history.py`, `database.py`, `migrations.py`, `models/ownership.py` (ETag, copy forward, migrations on the real DB)
- [x] Loader: `champion_builder.py`, `patchloader.py`, `cdragon.py`, `champion_patcher.py`, `wiki_text.py`
- [x] Optional, lower priority: admin editor (`utils/schema.ts`, `PatchLoader.vue`, `Migration.vue`) and the user app's `fetch.ts`/`errors.ts`

## Phase 5: User side V1

Passing the build into the simulation and the error display moved before the Phase 4 pilot.

**Order:** simulation and format changes first (they change what gets stored and what the UI has to show, and the Phase 6 drafts should learn the final format), then the UI design, then the Vue work. The pilot review needs the format changes and the scenario inputs, then runs alongside the rest.

### 5a: Simulation and formats (backend)

All steps done (decisions "Timeline" to "What the user sees when something can't run"), incl. the Practice Tool check of Hijack.

### 5b: UI design

All steps done (decisions "UI design"). The mockups stay in `docs/mockups/` as the reference for 5c.

### 5c: User UI (Vue, TypeScript)

Node 26, the user API for the new UI and the role quests done (decisions "Node 26", "User API for the new UI", "Role quests").

**Order** (decisions "UI design"): the backend changes the new UI needs come first, bundled, then the new UI's skeleton, so no UI work lands in the old layout. The pilot review starts once the skeleton and the scenario inputs work.

- [x] Skeleton of the new UI as in mockup B (decisions "UI design"): compact matchup, combo timeline (lanes with blocks as long as the action, delay by dragging/typing/"start at" with the preview line, CC/cooldown/buff layers, mouse wheel zooms), one chart on the same time axis with one crosshair. The UI state holds a **list of variants** from the start (see "Variants"). Charge time: slider and dragging the block's edge were both built in the mockup, keep whichever feels better. Request handling and old findings go in here, since the fetch layer is rebuilt anyway:
  - Progress (decisions "New UI skeleton"): done are the TS core (`frontend/app/src/views/combo/`: API types, variant state, lane layout, time axis, chart series, with tests), the timeline (lanes, palette, detail panel, dragging, "start at", wheel zoom), the chart (own SVG on the shared axis, crosshair with tooltip, tiles, legend with totals) and the matchup with the setup area (legacy pickers until "Setup panel"); the new view is `/`, the old one is gone, and the stat timeline (health line, stats at the crosshair)
  - ✅ Show the response's `warnings` and mark the failing combo action from the error's `action_index`
  - ✅ Ignore outdated simulation responses (`keepLatest` in `utils/fetch.ts`)
  - ✅ Re-check the 2026-10 review of the user app (gone with the old view)
  - ✅ Remove the unused `axios` (with `chart.js`/`vue-chartjs`)
  - ✅ The stats at the crosshair's moment: stat timeline in the response (decisions "New UI skeleton")
- [x] Scenario inputs in the UI: stack configuration (e.g. Veigar Q kills) and checkboxes like "wall behind the target" (Vayne E `terrain`), plus the per-cast inputs in the detail panel (decisions "Scenario inputs in the UI")
- [ ] **Review the re-drafted pilot objects (owner)** with the UI in hand (test each one in a combo) and set `validated` where they're right; can start once the skeleton and the scenario inputs work, alongside the rest of 5c; some carry a gap in their `assumptions` (`Not entered: …`). Must be done before Phase 6 measures accuracy against this set. Waiting: Exhaust, Bone Plating, Liandry's Torment (lost its `validated` with the Suffering re-draft), Press the Attack, Zhonya's Hourglass, Banshee's Veil (decisions "Damage modifiers"); Aphelios' Infernum, Dark Harvest (decisions "Triggers"); Sylas' passive with Petricite Burst's `attack_damage` (decisions "Attacks"); Lux E, Ahri R, Aphelios' Gravitum Q and W, Sylas E (decisions "Casts, stages and locks"); Ignite, Liandry's Torment (decisions "Buffs, stats and formulas"); Lux W, Riven W (decisions "Effects before the end of the cast time"); Ahri Q, Lux E (decisions "Distance and hitboxes")
- [ ] Setup panel, in parts (decisions "Setup panel"): ✅ 1. target dummy, champion picker, side marking; ✅ 2. item search with stat filter; ✅ 3. summoner spell and rune pickers (end of `legacy/`); ✅ 4. tooltips; 5. stats panel. The whole step: champion picker (search like items and runes, not a plain dropdown), skill points (pips, ▲▼ on hover), item search per slot with a stat filter, tooltips for items, runes, summoner spells and abilities, the stats panel. Mark which side the open setup belongs to (owner: with red open, Annie top left above Aatrox's abilities confuses): try a tint in the side's color or the champion's splash art as background
- [ ] Champion filter by position and class, right after the setup panel (owner: in V1, positions like in game): icons, no words. Positions from the wiki's `Module:ChampionData` `client_positions` (what the client filters by; `external_positions` are the stats sites'), classes from Data Dragon's `tags` (Assassin, Fighter, Mage, Marksman, Support, Tank). Icons from CommunityDragon: `rcp-fe-lol-clash/…/position-selector/positions/` and `rcp-fe-lol-champ-select/…/class-icon-*.png`. Two loader-owned fields on the champion (a migration), in `ShortChampion`, two icon rows above the picker's grid (ask about the format first)
- [ ] Item and summoner spell picking, right after the setup panel (same area; all are "which equipment is allowed"):
  - Item groups from `limitations` ("Limited to 1 Spellblade item"): reject two items of one group when picking items
  - Items that need a role quest (decisions "Role quests"): tier 3 boots only with the mid reward, Bounty of Worlds and its upgrades only with the support reward (today only the wiki's sentence in `requirements`). The setup shows the role quest slot (reward per role, jungle pet, Teleport variant) and the 7th slot for boots with the bot reward
  - Champion-bound items (`Module:ItemData`'s `champion`): Gangplank's R upgrades (3901–3903, bought with Silver Serpents; they buff his R), Kalista's Black Spear (also Sylas), Fiddlesticks' Scarecrow Effigy. They load as normal items today; show them only to their champion. Data Dragon names the upgrades with markup (`<rarityLegendary>Fire at Will</rarityLegendary><br><subtitleLeft>…`), which needs cleaning
  - From the backlog (`character.py` review): two copies of an item whose non-unique passive or active defines a buff fail with "Buff is defined twice" (DataError); the same summoner spell in S1 and S2 too. Decide: one definition per document, or duplicate equipment is a `ComboError`. The UI already swaps a summoner spell instead of taking it twice (decisions "Setup panel")
- [ ] Crits, in the timeline's detail panel: pick crit/no crit per attack below a threshold (e.g. 5 attacks) and show how likely that number of crits is (pseudo-random algorithm, docs/league-mechanics.md); expected value above (`Action.crit` = None)
  - From the backlog: formula variable `crit` in rules triggered by an attack: 1 if this attack crits, 0 if not, the crit chance without a choice (expected value). For damage that crits by a factor other than `crit_damage`: Garen Q's bonus (league-mechanics "Critical strikes"). Today `Damage` only crits fully (`can_crit`) or not. Then give Garen Q the formula. A format change of stored rules (ask first), so before Phase 6
- [ ] Charts per actor: damage dealt / damage taken (with mitigated) / healing & shielding, colored by ability or damage type
- [ ] Item contribution (owner: in V1, moved from "After V1"; needs the charts): contribution to damage, healing and mitigation (the defender's items: damage taken with vs. without), plus gold efficiency (contribution per gold, "which item paid off most"). Direct procs via the result's origin (see Phase 2). Stat contribution through extra simulations: leaving one item out double-counts or loses synergy (stats amplify each other), Shapley values split it fairly (average marginal contribution over all item subsets, the parts add up to the total; 6 items = 64 runs, check the run time). Cheaper default: leave-one-out per item in this build (n + 1 runs, synergy counted in each item's value); a "split synergy" checkbox switches to Shapley. Decide when we get there; in the charts as a third coloring "by item"
- [ ] Variants in the UI: compare several builds, combos or patches (owner: comparing two patches after a release). One request each, charts pick "Aatrox combo 1/2"; thanks to the skeleton's state mostly UI work

### 5d: Close

- [ ] **UI polish to the owner's taste:** the look (colors, spacing, sizes, order) once all parts of 5c are in, so nothing gets polished twice; handling and behavior get fixed right away in the step that built them. Collect here what comes up while using it:
  - Champion picker: the owner's notes (written in that step's chat)
  - Scrollbars in the page's style (they stand out today): thin, in the theme's colors (`scrollbar-width`/`scrollbar-color`, `::-webkit-scrollbar` for older browsers), for light and dark
  - Item shop: the order of the stat filters like the in-game shop (a screenshot from the game), an icon for "Has an active"; what the detail column on the right shows and how (today name, gold, stats; the description comes with the tooltips)
- [ ] Raspberry Pi: deploy the V1 user side (pull and rebuild in one step, check that Pillow installs on ARM), and deploy without swapping lines (env vars / override file; from the backlog)

## Phase 6: AI drafts, improved and scaled

Builds on the Phase 4 pilot with what Phase 5 taught. Speeds up Phase 7.

- [ ] Fold the format changes from Phase 5 into the prompt and schema
- [ ] Remove the dead `Rule.cooldown` once it's certain nothing needs it (the simulation never reads it; internal cooldowns are a cooldown buff, decisions "Damage modifiers"). Needs a migration that drops the field from the stored rules
- [ ] Measure accuracy: draft the hand-checked set (test group + pilot) again and compare with the stored rules (method tried in Phase 4: normalize both through the models before diffing, decisions "AI drafts pilot")
- [ ] Claude API from the admin backend (API key, billed per token: a few dollars to tens of dollars for the initial load, cents per patch)
- [ ] Admin editor: a "Draft with AI" button fills the form
- [ ] **Editor ergonomics** (before the bulk drafts, because the mass review is where every saved click pays off; the pilot's big pain points are fixed, the rest shows when reviewing in bulk): Phase 7 means hundreds of objects plus the rework every patch, so every saved click pays off many times. Collect the pain points while working, then fix them; e.g. collapsible sections, jumping between champions, validation errors at the field, an overview of what is still unvalidated. Visual polish of the admin UI stays after V1
  - Idea: the named-value marker also for `SummonProps.pet` (the document's pets), `Rule.for_each` (its `many` inputs) and `Rule.outcome` (the stage's outcomes); `stacks_<buff>`/`elapsed_<buff>` as chips
  - The missile dropdown shows the flight next to the name (`VeigarBalefulStrikeMis · 2200 units/s`), which reads like a stored value; mark it as coming from `Champion.missiles`
  - Dark mode for the admin UI (an exception to "polish after V1": the editor is where the long data-entry hours go). Colors as CSS variables on `:root` with a dark set, Tailwind mapped to them, instead of `dark:` on every one of the ~170 hard-coded color classes; follows the system setting with a toggle. After the ergonomics rework, so the components are touched only once
- [ ] Draft in bulk for everything that is still missing; a human reviews, and only a human sets `validated`
- [ ] Per patch, draft only new or structurally changed abilities automatically (which ones changed is detected by the loader, Phase 3)

## Phase 7: Data entry ⏱️

The clock starts here. Enter champions, items and runes, working from the "only show invalid" list.

- Enter the free ranks (decisions "Ability points"): Yuumi W `free_rank_levels: [1]`, Aphelios R `[6, 11, 16]`, Nidalee R `[1]`; check Elise, Karma and Jayce R (also "R from 1" in CDragon) on the wiki
- Forms (decisions "Forms"): Jayce, Elise, Gnar, Kayle (ranged from level 6, no choice) and Draven's attack missile; add `start_form` to Nidalee in the real DB (the test group fixture has it). Check each form's attack windup against the wiki; a different one needs a buff field
- Re-test Aphelios' Sentry: its first attack came 0.733 / 0.367 / 0.400 s after the spawn at 0.67 / 1.11 / 2.02 AS (entered as 0.37; timelines in Crescendum's `assumptions`). Maybe a coarse target scan; more measurements at the same attack speed would show a spread

---

## After V1: user comfort

Ideas collected for later; mostly frontend.

- Item shop like in game: tag filters (Data Dragon item `tags`) and a build tree from `from`/`into`. Plus a short pick list per slot with the most built items (needs Riot API match data: API key, collecting matches)
- Damage summary: total physical / magic / true taken, and a breakdown per source
- Quick rune pages: first by hand in the admin editor or "recently used" in the browser; later aggregated from the Riot Match-V5 API, which would also give positions for a position filter (needs a production API key, rate limits, a collector job). Riot offers no recommended pages through the API
- Import from a past game: Riot ID → match list → pick a match and a minute → champions, levels, runes, summoner spells, items and ability points of both sides are filled in. Sources: Match-V5 match details (champion, runes, summoners) and timeline (per-minute frames with level; item purchase/sell/undo/destroy and skill level-up events, replayed up to the chosen time). Not in the data: stacks (Veigar Q, Mejai's), so they stay manual. Needs the same production API key as the rune pages, and data for the match's patch (older patches may be missing or unvalidated)
- Build comparison: run the imported state and one or more variants ("Item X instead of Y") side by side in the chart, so you can see which item would have been better at that point
- Patch comparison: run the same setup on the previous live patch, the current one and the PBE preview side by side in the chart, so you can see what a patch changes (data and mechanics, see backlog "Mechanics per patch")
- Preset combos per champion, in this order: (1) generated without data: "every ability once" and "everything on cooldown for n seconds", ranked by damage through the simulation; (2) saved by the user ("my combos", browser storage first); (3) hand-made ones in the admin editor for well-known combos (e.g. Riven fast combo), maybe drafted by the AI from the wiki's ability descriptions; (4) later shared user combos with votes, like the feedback page. Waits for the `Action` format decision in Phase 5 (one or two lanes), since a stored combo is a list of actions
- Other targets instead of a champion, in this order: (1) dummy with editable HP, armor, MR (and maybe level), close to the Phase 4 dummy of the data checks; (2) jungle monsters, dragons and Baron: stats scale with game time / level, Smite and jungle items react to them, plus their own mechanics (elemental dragons, Baron's damage reduction; check the wiki); (3) turrets: mostly basic attacks only, many abilities and on-hits don't affect structures, plus plating, fortification and resistances over time. Monster and turret stats from CDragon's map data or the wiki (unverified). Rules already read the unit-kind flags (decisions "Target kinds"); needs a target that is a stat block with its `kind` instead of a champion, and a data check that runs the rules against each kind. Check then whether "against minions" effects hit pets
- Tooltips: hovering an ability, item, rune or summoner spell shows its description and values (from the raw data, see Phase 3). Riot's tooltip placeholders are our named values, so they can be filled with the current rank and stats ("220 magic damage" at 100 AP); a few (`@f1@`) are computed by the game at runtime and stay unknown
- Viego's possession (low priority): in a 1v1 the kill ends the fight, so only as a start scenario "Viego as X". Mostly the Character of X with Viego's R, but Viego's level, runes and summoner spells, no mana costs, X's passive lost, Viego's Q passive kept. Ending it mid-fight (10 s or R cast) needs a Character rebuild; watch active buffs from slots that disappear
- About page: what the app does, how to use it, how the simulation works and its limits; also the home of the Riot disclaimer
- Feedback / bug report page (once things run roughly): pick champion (or item/rune) + ability, the patch is filled in automatically. Before submitting, show the open reports for that selection with a "same problem" (+1) button, so duplicates become votes instead of new reports. Admin UI gets a list to work through (open / fixed / rejected). Note: this is the first write endpoint on the user API, so it needs spam protection (rate limit, maybe a captcha) and its own collection with insert rights only (fits the separate Mongo users in the backlog)
- Production: disclaimer "not affiliated with Riot Games", register the project in the Riot Developer Portal

## Backlog (after V1 or when needed)

- Items: `ByItemEpicnessCountCalculationPart` ("per legendary item") stays reported. In 16.23 only the old mythic passives' leftovers use it (Goredrinker, Galeforce, …; also Guinsoo's, Evenshroud, Radiant Virtue), none in a live tooltip; translate it once a tooltip uses it again

- Pilot format gaps left for later (no V1 need: Aphelios is an allowed oddball, takedowns only matter with more than one enemy):
  - `TriggerFilter` naming an extra ability by its key or leaving one slot out: extra abilities sit on positional `x1`…`x9`, and on `on_get_hit` the filter resolves homes with the bearer's extra abilities, not the attacker's (Calibrum marks: every attack but Onslaught's; today `stacks_onslaught == 0`, practically exact)
  - `on_takedown`, together with 2v2 (docs/ability-system.md, "Deferred"): Lux R's refund, Ahri's passive and R extension, Jinx' passive, Dark Harvest's cooldown reset, Darius R's reset. A new trigger, not a format change, so only these abilities get re-entered then
  - Off-hand attacks: an ability attacking with another weapon's effects and missile (today Aphelios copies only marks, slows and chakrams)

- From the `character.py` review, needs a design decision first: a stacking shield (`Shield.stack`) adds onto any shield of the same slot and actor, so an item's active and passive shields (both I1) or a buff rule's shield merge. Needs a shield identity (origin or rule), maybe a format change
- Stat timeline speed (decisions "New UI skeleton"): a snapshot evaluates every stat formula (`main_stats`), which doubles a short simulation (80 → 170 ms) and adds ~45 % to a long one. Options: all stats in one pass over the modifiers instead of one `get_stat` each, or recompute only when something stats depend on changed (buffs, health, time formulas: risky), or split `stats` (rare) from `pools` (every event). Extra runs that need no timeline (item contribution's Shapley runs) pass `record_stats=False`
- Pydantic v2, only once everything else is polished
- Validating across patches backward: also copy a save into older patches as long as the slot had no `changes` in between (a first entry in 26.30 also fills 26.29, … until the patch after which a change appears)
- Mechanics per patch (decided: exact only for the previous live patch, the current one and the PBE preview; older patches run with current mechanics and are marked approximate, since hardly anyone looks further back). The simulation gets its patch; a frozen `GameRules` dataclass with one field per changed mechanic and a `rules_for(patch)` table of `(since_patch, changes)`. Add a field only when a change lands inside that window (e.g. damage dealt modifiers additive since 16.9), and remove its old branch once the old patch leaves it, so at most two versions of a mechanic live in the code. A full overhaul (e.g. New Dawn) gets an engine version on `Patch` and swappable parts (e.g. mitigation) instead of `if`s; decide when its details are known
- Security/production: separate Mongo users (`read` for the user backend, `readWrite` for admin), `.env` instead of credentials in compose, no public Mongo/admin ports, production build + nginx, safer `eval`
- Housekeeping: `requirements.txt` as UTF-8 with direct deps only, Python 3.11 locally too
- Tests: replace hand-made fakes with real models or `Mock` (Pylance warnings)
- Stopping dashes: airborne is built (decisions "CC during casts"). Left: Poppy W (knock-up, then grounded and slowed), knockdowns, and root/polymorph for the dashes the wiki lists (Akshan E, Camille W, Kalista's hop, Yasuo E, …; a `Dash` flag). Build it when Poppy, a knockdown or one of them is entered
- Channels, left from decisions "CC during casts": the caster ending a channel early by its own action (Katarina R by moving, Vladimir E's release by Q or R; a per-cast input or an action field), root/ground breaking movement channels, a stage that channels and then dashes (Fiddlesticks R), and whether a CC still running from the cast time breaks the channel that follows (measure)
- Crit windup: a crit uses the timing of its `critAttacks` slot (practice tool: Karthus' crit leaves ~0.07 s later, see decisions "Windup checked"). Load a `crit_windup` per champion and use it when an attack crits; a new champion field, so decide the format first
- Locks after the cast time: about a dozen abilities lock attacks, movement or one ability for 0.05–0.5 s after the cast time (wiki notes; Riven Q has no numbers at all, but measured: Q1/Q2 deal their damage on the first animation frame, Q3 on landing 0.400 s = 12 ticks after the cast; animations 0.774 / 0.677 / 0.903 s, see decisions, "Dashes"). Enter them by hand as a rule when the ability is entered; a `Lock` kind like "attacks only, X s after the cast" once several need it (see decisions, "Cast times and animations")
- Interval ticks rounded per step, for ability timers only: Garen E's spins land a whole number of server ticks after the previous one (league-mechanics "Damage over time"), while `Simulation._next_interval` rounds the total (`start + to_ticks(k * interval)`), so his last spin comes ~0.2 s early. DoT debuffs must keep the total: Darius' bleed, Ignite and Liandry's lie on the exact grid (measured 2026-12-07). So it needs a way to tell the two apart (a buff field?); a format change, ask first, and only once a second ability timer like Garen's shows up
- Tooltips, left from decisions "Setup panel": an included text (`tooltip_strings`) isn't part of the patch diff, so its change doesn't unvalidate (Kha'Zix's tooltips are nothing but an include); a per-rank breakdown ("50/80/110 (+100% AD)") next to the build's numbers; tooltips on the equipped items, spells and runes outside the pickers; numbers the client computes that we could too ("?" today: Conqueror's AD per stack, Dark Harvest's and Press the Attack's damage, the health shards' health, all by level)
- Roles (live patch): top laners reach level 20 (formulas already expect 20 values; the user UI still caps at 18), and each role brings small perks that the request has to ask for
- Mechanics gaps from [docs/league-mechanics.md](docs/league-mechanics.md) (each ⚠ there), build when a test group member or item needs it: resistance reduction with negative resistances, base/bonus resistance split, damage amplification/reduction, bonus crit damage, attack speed cap/floor, attack reset cancelling a windup, ultimate haste and haste cap, heal and shield power, Grievous Wounds, life steal/omnivamp stats, shield types (spell shields are in Phase 4), tenacity groups and tenacity from buffs, multiplicative movement speed bonuses and slow resist, pets (effects before the end of a cast time: Phase 5)
- Positions, from decisions "Distance and hitboxes": out-of-range casts aren't checked (a cast at 2000 units still lands); missiles that orbit and fire once in range (Ahri W's flames one after another at 550, together up close); `Displace` and dashes changing the distance
- ARAM mode: per-champion modifiers (damage dealt/received, healing, shielding) applied by the simulation; items already have `maps`. Per-map ability values (e.g. Arena Aatrox R) are not planned for V1
