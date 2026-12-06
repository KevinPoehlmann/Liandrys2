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

Done so far, see [docs/decisions.md](docs/decisions.md#phase-4-admin-side-complete): rule editor, pet snapshots, validating across patches, migration, translator leftovers, log view, the build in the simulation request, error display, editor breadcrumb, missiles and CC types, and the AI drafts pilot (17 objects; decisions "AI drafts pilot").

Order: the CDragon timing fields first (they change what the loader gives every ability, and the wiki values are only the next source in their chain), then the wiki values, then the format gaps one group per chat; the gaps the drafts need often go before Phase 6, so the AI learns the finished format.

- [ ] **CDragon timing fields**: done but for the migration (decisions "CDragon timing fields": the record's value is the cast bar and beats the wiki's number; InstantCast flag; animation graphs dropped; measuring protocol in docs/league-mechanics.md). Left:
  - Run migration champion v3 on the real DB (gives the Q/W/E/R not entered yet the new default), then close this item
- [ ] **Wiki values the drafts never see** (champions only, `wiki_text.py` is used by the champion loader alone; after the pilot, before Phase 7, since every recast ability is affected; found with Sylas, whose drafted values had to be measured although the wiki has them):
  - Recast templates: `_wiki_by_slot` stores only the template the slot page redirects to (`Data Sylas/E` → `Abscond`); `Template:Data Sylas/Abduct` (stun 0.5 s, dash speed 1800, cast time 0.25, `spellshield = True`) is fetched but never stored. Also store the templates named after the parts of Riot's name ("Abscond / Abduct"), like `_wiki_by_name` does for extras; check Lee Sin, Riven, Aatrox
  - The text cleaner drops what sits in template arguments: `{{pp|…|formula=1% per 0.6% of Sylas' missing health}}` became "0% to 100%", and `{{tt|text|hover}}` loses its hover text. Keep both, e.g. "0% to 100% (1% per 0.6% of …)" and "text (hover)"
  - The brief's `wiki_fields` hides fields longer than 120 characters, which are exactly the ones with `tt` explanations (Sylas Q's convergence ranges)
  - Then count how many abilities gain texts or fields, and spot-check a few drafted ones
- [ ] **Format gaps from the pilot.** What the pilot's drafts couldn't enter, sorted by building block. Each names the objects it affects: whoever closes a gap re-checks them, since some were validated with the gap noted in their `assumptions` (`Not entered: …`). Still unvalidated: Exhaust (its damage reduction is the important part) and Bone Plating (not entered at all)
  - Damage modifiers:
    - a "damage dealt percent" stat with a per-source switch for true damage (Exhaust, Liandry's Suffering, Press the Attack, which also needs "until 5 s out of combat"; league-mechanics "Damage and mitigation"; today's `damage taken percent` always skips true damage)
    - a flat damage reduction per incoming damage instance, after resistances, that uses up one of `BlockCount` charges per reduced spell or attack, only from the champion who triggered it, once per cast instance, not on the triggering hit, true damage included (Bone Plating; league-mechanics "Damage modifiers" and "Damage and mitigation"). Its trigger needs the dealer filter below
    - a status `Invulnerable`: every damage to the bearer is dropped, also from debuffs already on it, and no on-damage triggers fire (Zhonya's; today `Stasis` + `Untargetable`, so an Ignite or bleed on the bearer still deals damage; Kayle R and Taric R need it too). Read the wiki page "Invulnerability" first (still under "Still to read" in docs/league-mechanics.md), e.g. whether `Untargetable` stays needed next to it
  - Triggers:
    - `on_hit` can't tell an ability's `Attack` from a basic attack (its source is always `ba`; Aphelios' Duskwave volley and Calibrum marks work around it)
    - an attack-start trigger (`on_attack` fires at the end of the windup; Sylas' passive refreshes when an attack starts)
    - an `on_damage_taken` filter for the dealer, champion or pet (Banshee's Veil: Annul's recharge restarts only on champion damage; Bone Plating)
    - `on_spell_shield_block` doesn't say which shield broke, so a shield buff's rule fires for any block (Banshee's Veil next to Sivir E)
    - the target's health before the whole hit, e.g. an event value `target_hp_before` (Dark Harvest; league-mechanics "Triggers"); today `target_current_hp + health_damage` adds back only one damage part, so attack + on-hit or two spells in the same tick trigger wrongly
    - `on_takedown` waits for 2v2 (docs/ability-system.md, "Deferred"): Lux R's refund, Ahri's passive and R extension, Jinx' passive, Dark Harvest's cooldown reset, Darius R's reset
  - Attacks:
    - **the attack timer follows attack speed changes mid-timer** (league-mechanics "Basic attacks and attack speed"; today `cooldowns[BA]` is fixed at the attack's start; check the mechanic on the wiki first). Lich Bane's `SheenASBuff` waits for it (the trade-off is in its `assumptions`; most users empower attack resets, where only the faster windup counts); Sylas
    - a buff that replaces the basic attack's damage, damage type and crit multiplier (Sylas' Petricite Burst; today the empowered attack is a normal physical one)
    - the `Attack` action always fires on-attack effects (Aphelios R's and Onslaught's attacks shouldn't); no off-hand attacks (an ability attacking with another weapon's effects and missile; today Aphelios copies only marks, slows and chakrams)
    - pets can't crit (league-mechanics "Summoned units") and attack at once instead of after a delay (Aphelios' Sentry, x5's `assumptions`)
  - Casts, stages and locks:
    - `counts_as_cast` per stage (Lux E's recast, league-mechanics "Triggers"; today the whole ability counts)
    - a recast window counted from the first cast (Ahri R's 15 s; today each stage's window counts from the previous cast)
    - a cast condition (Aphelios' Gravitum Q needs a slowed target; here it spends its cooldown)
    - a lock that ends on a missile hit (Sylas: no Q while E2's chains fly)
    - a spell-shield block that cancels the rule's later effects (Sylas E2: a blocked chain means no pull and no knock-up; today the knock-up lands later, unblocked)
    - a delayed `ToggleBuff` makes the next cast wait for the old key's cooldown, since the combo resolves the key before the swap lands (Aphelios' Phase swaps instantly)
  - Buffs, stats and formulas:
    - a percent modifier on bonus attack speed, buffs included (Jinx' Fishbones; today a flat modifier that sees no buffs because of the stat recursion guard)
    - stacks that expire one by one (Jinx' Rev'd up; today the whole buff ends)
    - a shield that stacks onto the previous one and refreshes its duration (Lux W's return shield; today a longer first shield)
    - formula variables: `base_attackspeed` (Aphelios' Sentry has it as a literal), the current shield (Severum's overheal cap across shields); `Input.min`/`max` as formulas (Jinx E's bounds are literals instead of `GrenadeArmTime`/`GrenadeDuration`)
    - DoT intervals land on the 0.264 s buff update (league-mechanics "Damage over time"), so Liandry's Torment and Ignite carry a measured literal instead of their named value. Candidate: the simulation rounds every buff `interval` up to whole buff updates and the drafts write `TickFrequency`; first measure an interval that isn't a multiple of 0.25 (Darius' bleed 1.25 s would become 1.32 s), and square it with Garen E's spins, which land on server ticks instead
  - Loader and data check:
    - Aphelios: the editor's spell picker misses the four weapon Qs without a display name (added through the API), Calibrum's name stays `{{ Spell_ApheliosQ_Name_@f7@ }}`, the extras get no tooltip or wiki text, and the Sentry's CDragon record isn't linked (its stats don't fit the measurements)
    - the data check warns about a correct `… / cooldown_multiplier` on every save (Aphelios' weapon cooldowns: the loader's value already contains the haste factor; `static_warnings` flags any read of `cooldown_multiplier`). Fix idea: evaluate the cooldown at two values of `cooldown_multiplier` and warn only if the result changes
  - Elsewhere: Sylas' Hijack (Phase 5 setup hook), effects at cast start (Phase 5), Ahri Q/W's and Jinx R's distance-dependent flights (Phase 5 "Distance and hitboxes")
- [ ] **Search in the data overview:** a filter field above the lists of champions, items, runes and summoner spells, instead of scrolling (the pilot's remaining pain point; the rest of the editor ergonomics is in Phase 6)

## Phase 5: User side V1

Passing the build into the simulation and the error display moved before the Phase 4 pilot.

- [ ] Crits in the UI: pick crit/no crit per attack below a threshold (e.g. 5 attacks) and show how likely that number of crits is (pseudo-random algorithm, docs/league-mechanics.md); expected value above (`Action.crit` = None)
- [ ] Item groups from `limitations` ("Limited to 1 Spellblade item"): reject two items of one group when picking items
- [ ] Champion-bound items (`Module:ItemData`'s `champion`): Gangplank's R upgrades (3901–3903, bought with Silver Serpents; they buff his R), Kalista's Black Spear (also Sylas), Fiddlesticks' Scarecrow Effigy. They load as normal items today; show them only to their champion. Data Dragon names the upgrades with markup (`<rarityLegendary>Fire at Will</rarityLegendary><br><subtitleLeft>…`), which needs cleaning
- [ ] Scenario inputs in the UI: stack configuration (placeholder today, e.g. Veigar Q kills) and checkboxes like "wall behind the target" (Vayne E `terrain`)
- [ ] Starting form for form champions (Elise, Gnar, Jayce, Kayle, Nidalee): the user picks the form the fight starts in. The champion's stats are the form of its CDragon record (Jayce: hammer, melee, missile 0). The other form's range, range type and missile speed (Jayce's `JayceRangedAttack` 2000, Draven's script missiles `DravenAttackP_*` 1600, Aphelios' weapons: Calibrum 3000, Gravitum 1500, Infernum 1700, Severum none) aren't loaded yet; decide the data format (form stats per champion vs. stages with stat overrides) before
- [ ] Sylas' Hijack: setup hook `custom_setup` (docs/ability-system.md, "Escape hatch") puts the opponent's R into an extra slot (`rank_from: R`), plus an AD-to-AP switch in the `FormulaContext`. Check the stolen ult's cooldown on the wiki first. Oddballs (form-changing ults, Heimerdinger, Karma, Udyr, Kassadin, Kog'Maw) may stay missing
- [ ] Target kinds before data entry: a `target_kind` (champion / minion / monster / epic monster / structure) that conditions and formulas can read, so rules like "deals 300% to monsters", "capped at 400 against monsters" or "doesn't affect structures" get entered once in Phase 7 instead of re-entered later. Only the vocabulary for V1; the targets themselves are post-V1 (see "Other targets"). Cheap insurance: the values (e.g. Yone W against minions) already come from CDragon
- [ ] Effects before the end of the cast time (docs/league-mechanics.md "Cast time and channels"): a rule flag like `from_cast_start` that counts the rule's `delay` from the cast start instead of its end, the rule-side twin of `cooldown_starts_on_cast`. Covers Lux W (shield at cast start, return shield at 2.2 s; today a workaround of `cast_time` 0 + `Lock` + a buff for `cooldown_starts_after`, measured in 16.23), Akali Q at 3/4 of the cast, Jhin R shots, Gwen Q/E, Xin Zhao R. Format change (model, simulation, editor, skill); before Phase 6, so the AI drafts learn the clean form. Afterwards rebuild Lux W
- [ ] Ability points: lowering the level should drop excess points. The UI's fixed rules (rank n at level 2n−1, R at 6/11/16) are wrong for 15 champions, and CDragon has their real rules: the character record's `SpellLevelUpInfoList` gives the minimum level per slot and rank (missing for the other 158 = the default). Azir Q/E, Shen/Zilean/Zyra/Yuumi W, Xayah E, Zeri W/E from level 2; R at level 1 for Elise, Karma, Nidalee, Jayce (one rank); Udyr's R like a basic ability (6 ranks); Aphelios' stats rank 6 at level 9 (1/2/3/5/7/9). Loader: store it per ability (format to decide). Not in the data, set by scripts: Yuumi's free W at level 1, Aphelios' R ranks at 6/11/16 on top of a stat point every level (18). Hwei and Viego have buff requirements on top
- [ ] Distance and hitboxes: decide what `distance` means before the user enters it (League measures ranges edge to edge, e.g. attack range 550). A missile hits when its edge touches the target's hitbox, so it lands about half its width plus the target's radius early, and a returning missile hits from the far side (Ahri Q's measurement: league-mechanics "Basic attacks and attack speed"). Handle it once in the simulation, not per ability. Same step: missiles the format can only approximate today, with formulas over `distance` (a missile that turns around: Ahri Q's return; flames that orbit and fire once in range: Ahri W)
- [ ] Ignore outdated simulation responses (race when clicking fast)
- [ ] Unentered runes, items and summoner spells fail silently: their passives run whether validated or not, so a rune without rules (Bone Plating) just does nothing, while a champion ability without `stages` raises `NotEnteredError`. Make them honest too, e.g. a `NotEnteredError` or a visible warning for an unvalidated or empty passive when `allow_drafts` is off
- [ ] Decide how much of an error the user sees per `code`. Today `detail` carries the full message, internals included (fine in dev mode)
- [ ] Look over the simulation with the UI in hand. Open question: one timeline for both champions (today: the next action waits for the previous cast, so Red can't act during Blue's cast) or one per champion (defender actions like shields or Zhonya at the same time). Decides the `Action` format and whether the combo UI has one lane or two; `windup_cancel` resetting `self.tick` is already a workaround for per-champion timing
- [ ] UI layout via clickable mockups (after the timeline decision, before the Vue work): HTML mockups with fake data of the core view (champion setup, combo builder, chart): the current `frontend/app` design (screenshots from the Pi) plus two alternatives, compare by using them, then merge. Visual polish stays after V1

## Phase 6: AI drafts, improved and scaled

Builds on the Phase 4 pilot with what Phase 5 taught. Speeds up Phase 7.

- [ ] Fold the format changes from Phase 5 into the prompt and schema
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
- Patch comparison: run the same setup on the previous live patch, the current one and the PBE preview side by side in the chart, so you can see what a patch changes (data and mechanics, see backlog "Mechanics per patch")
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
- Validating across patches backward: also copy a save into older patches as long as the slot had no `changes` in between (a first entry in 26.30 also fills 26.29, … until the patch after which a change appears)
- Mechanics per patch (decided: exact only for the previous live patch, the current one and the PBE preview; older patches run with current mechanics and are marked approximate, since hardly anyone looks further back). The simulation gets its patch; a frozen `GameRules` dataclass with one field per changed mechanic and a `rules_for(patch)` table of `(since_patch, changes)`. Add a field only when a change lands inside that window (e.g. damage dealt modifiers additive since 16.9), and remove its old branch once the old patch leaves it, so at most two versions of a mechanic live in the code. A full overhaul (e.g. New Dawn) gets an engine version on `Patch` and swappable parts (e.g. mitigation) instead of `if`s; decide when its details are known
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
- Interval ticks rounded per step: the game schedules each tick a whole number of server ticks after the previous one (Garen E, league-mechanics "Damage over time"); `Simulation._next_interval` rounds the total instead (`start + to_ticks(k * interval)`), so late ticks land early (Garen E's last spin ~0.2 s). Fix: `start + k * to_ticks(interval)`. Touches every interval buff (Ignite's 5th tick at 5.1 s instead of 5.0 s, Darius' bleed), so first measure Ignite in the practice tool, then update the affected tests and docs/league-mechanics.md "Damage over time"
- Formula variable `crit` in rules triggered by an attack: 1 if this attack crits, 0 if not, the crit chance without a choice (expected value). For damage that crits by a factor other than `crit_damage`: Garen Q's bonus (league-mechanics "Critical strikes"). Today `Damage` only crits fully (`can_crit`) or not. Build it when a second champion needs it (Jhin, Yasuo, crit-triggered effects), then give Garen Q the formula. A format change: ask first
- Decide: champion stats `int` vs `float` (Pydantic v1 silently truncates floats in `int` fields)
- Roles (live patch): top laners reach level 20 (formulas already expect 20 values; the user UI still caps at 18), and each role brings small perks that the request has to ask for
- Mechanics gaps from [docs/league-mechanics.md](docs/league-mechanics.md) (each ⚠ there), build when a test group member or item needs it: resistance reduction with negative resistances, base/bonus resistance split, damage amplification/reduction, bonus crit damage, attack speed cap/floor, attack reset cancelling a windup, ultimate haste and haste cap, heal and shield power, Grievous Wounds, life steal/omnivamp stats, shield types (spell shields are in Phase 4), tenacity groups and tenacity from buffs, multiplicative movement speed bonuses and slow resist, channels, pets (effects before the end of a cast time: Phase 5)
- ARAM mode: per-champion modifiers (damage dealt/received, healing, shielding) applied by the simulation; items already have `maps`. Per-map ability values (e.g. Arena Aatrox R) are not planned for V1
