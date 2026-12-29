# Reference set review

The checklist for ROADMAP 5c "Review the reference set". One chat per champion (all its abilities) or per small group of items and runes. Start each with:

```bash
backend/.venv/Scripts/python scripts/check_reference.py --only <name>
```

The numbers below are from the first run (16.24.1). "Unsourced" means a number in a formula that no `assumptions` line names.

**An object is done when:**
1. The script shows no error and no unexplained `CHECK` (the harmless patterns are in the script's docstring)
2. Every unsourced number has its source in `assumptions` (wiki, measurement) or became a named value
3. Its timings and interactions are checked in the Practice Tool, where it has any (cast to hit, missile flight, on-hit, Sheen, spell shield, CC)
4. Its rules are read once against their `assumptions`
5. It is `validated`, even if it already was

What needs a format change or a simulation fix goes into the ROADMAP, not into a workaround in the data. Once everything here is ticked: go over the `assumptions` of all reviewed objects and remove the ones that only confirm the data (see Veigar), tick the ROADMAP item, move the findings to docs/decisions.md and delete this file.

## 1. Warm-up

- [x] **Veigar** (script all `ok`)
  - [x] W: delay `1.221 - 0.25` is fitted; measure cast to impact
  - [x] R: the source of `1.5` in the missing-health scaling
  - Measured (Practice Tool, 550 range, cast start to effect): Q 0.50 s, W 1.217 s (now `ImpactDelay` with `from_cast_start`), R 0.70 s and 344 damage against 25 MR, all as the data gives. All four are blocked by a spell shield, the stack still comes. Measurements that confirm the data don't go into `assumptions` (owner): those are for what we assumed or added.
  - Finding, deferred (owner): E's first stun comes 0.85–0.93 s after cast start (mean 0.90; dummy and minion wave, HP bar stops), the data gives 0.75 (`CageDelay` after the cast). The wiki notes an old-style area check that misses fast units, so the cage likely checks in intervals and the first check lands after it erects. Interval and phase are unknown, a fitted `+ 0.15` would bake one sample of them into the delay. Kept at `CageDelay`; area checks in intervals wait until zones are modelled.

## 2. Test group champions

Phase 2 fixtures: written before missiles, CDragon cast times and hitboxes, without `assumptions`.

- [x] **Riven**
  - [x] W (unvalidated): the rebuild to `cast_time` 0.25 + `from_cast_start` (decisions "Effects before the end of the cast time"); stun `0.75`
  - [x] Q: still the old 0.25 s cast time; measured Q1/Q2 hit in the first frame and Q3 on landing 0.4 s later (decisions "Dashes"); recast window `4`, recast delay `0.3125`, Q3 knock-up `0.5`
  - [x] E: shield duration `1.5`; passive: buff duration `6`
  - [x] R: delay `0.25`, recast window `15`, recast delay `0.5`, Wind Slash speed `1600` (missile?), the `8 / 3` in its scaling; `CHECK` 212.7 vs 200 (probably her own +AD, not in the tooltip)
  - Not a re-draft: Riven was entered by hand in Phase 2, and CDragon has no more values (her helper spells `RivenTriCleaveDamage`/`…Buffer`, `RivenIzunaBlade` have no DataValues), so the remaining numbers come from the tooltip text and the wiki and are named in `assumptions`. Saved (unvalidated): named values, the Wind Slash missile, passive crit + life steal (wiki), W `cast_time` 0.2667 (record lock), R's buff 0.5 s from cast start
  - Measured: R's bonus AD stays for the whole duration after Wind Slash and the cooldown starts after it (as the data). Q3 knock-up 0.500 s (wiki; the tooltip's 0.75 is wrong). Every Q cast gives a passive charge, also without a hit (on cast, like Sheen). A spell shield blocks all three Q casts, W and Wind Slash. Open: Wind Slash's flight, see below
  - Measured, Q to the next attack's damage (lock + windup), without / with move cancels: Q1 0.733 / 0.733, 0.633; Q2 0.900 / 0.700, 0.834; Q3 damage to attack 0.567 / 0.634, 0.617. The spread is larger than any cancel effect (a whole BA-Q-BA-Q-BA-Q-BA round: 3.117 / 2.967, 3.017)
  - Measured again (level 1, 0.625 AS, BA at max attack range, 4 runs each, Q resets the attack timer): Q to the attack's damage Q1 0.767, Q2 0.758, Q3's hit 0.588 on average (single runs ±0.1). Q hits farther enemies later, when the dash reaches them; the data assumes the target at attack range. Saved (unvalidated): `cast_time` 0, Q1/Q2 a 225-unit dash over 0.462 s with the damage at its start (the dash is the whole lock, assumed; entered as a dash so that effects that stop dashes can act on it later), Q3 a 225-unit dash in 12 ticks with damage `on_dash_end` + Lock 0.297, no cancel input. The locks are fitted on the tick grid (lock + the 9-tick windup = the measured 23 / 23 / 18 ticks); the simulation now gives 0.759 / 0.759 / 0.594
  - Measured, Wind Slash against Caitlyn at her attack range (650 edge to edge): cast time 0.250 / 0.267, cast end to damage 0.416 / 0.400. The simulation flies from Riven's center (715 units, 0.462 s on the tick grid), about 2 ticks late; 650 / 1600 = 0.406 would fit a start at her edge. The missile starts at the `chest` bone (`mStartBoneName`), which CDragon has no position for; Ahri Q measured a center start. Finding, deferred: one sample of a spawn offset is not enough for a model change
- [x] **Darius**
  - [x] Q: entered as a 0.75 s cast time, the wiki says a delay he can move in (decisions "Loader defaults for cost and cast time"); heal `0.15 * missing_hp`
  - [x] Passive: bleed interval `1.25` (measured 1.2517 on average, decisions "Buffs, stats and formulas"), duration `5`, `/ 4`, 5 stacks with Noxian Might
  - [x] W: buff `4` s; E: CC `0.5` and delay `0.5`
  - Phase 2 fixture without `assumptions`. Saved (unvalidated): Q's heal `MissingHealthHeal` (17 %, the fixture had an old 15 %); `MaxStacks`, `BleedDuration`, `SlowDuration` instead of literals; bleed interval `BleedDuration / 4` (CDragon's `SecondsPerTick` 1.26 is within the measurement's spread); W `uncancellable_windup` (wiki); Q without cast time: a 0.75 s delay with the buff `decimate` blocking attacks, E and R, cooldown after it (wiki: he can move, cast W, summoner spells and items); the wiki's locks after E (Q/R 0.4 s) and R (Q/E 0.25 s) as buffs with `blocks`. Simulated: Q hits at 0.759 s, E → Q at 1.452 s, R → Q at 1.419 s
  - Measured (16.24): Q cast start to damage 0.767 (simulation 0.759). R's damage 0.367 after the cast start, up close and at 475 range alike (the leap adds no time; the cast bar ends a frame later, like Riven W). Noxian Might refreshes on every hit at 5 stacks. E then Q: E start to Q damage 1.250, so the wait after E's cast time was at most 0.233 s, not the wiki's 0.4; `apprehend_lock` is now 0.231 (7 ticks, one run, simulation 1.254). Open (owner): the 0.4 s may count from the cast start; then this run's Q came 0.083 s late. Several runs with Q spammed during E's cast time decide it: the earliest Q start is the lock (0.40 or 0.48 s after E's start). R's 0.25 s lock (same wiki source) is unmeasured: locks are hard to measure by hand (keys pressed fast enough)
- [x] **Vayne**
  - [x] E: speed `2200` instead of the missile, knock-back `KnockbackDistance / 2000`, wall stun `1.5`
  - [x] Q: buff `3` s; W: buff `3.5` s, the 3rd hit
  - The real DB still had the pre-dash Q (`cast_time 300 / (500 + movespeed)`), decisions "Dashes" had only changed the fixture. Saved (unvalidated): Q as a dash (300 at `500 + movespeed`, R allowed, buff and reset `on_dash_end`), tumble `uncancellable_windup` (wiki); E's rules fly `VayneCondemnMissile`; R's stealth starts `on_dash_end` of Q (wiki: not invisible during the dash) and ends `on_attack_start` (wiki: at the windup start; was `on_attack`, 8 ticks late); named values `Duration`, `DebuffDuration`, `StunDuration`, `TumbleStealthDuration`; W's monster cap `DamageVsMonsters`; sources and gaps (takedown +4 s, stack reset on a new target, wall distance, terrain-shortened dash, Night Hunter) in `assumptions`. Simulated, unchanged: level 1 Q start to the empowered hit 0.759 s at the default 100 units (dash 11 ticks, windup 9, flight 3)
  - Night Hunter entered (owner; unvalidated): passive stat `movementspeed` from the yes/no input `night_hunter` (default yes), `MovementSpeed` 30 or `r.MovementSpeed` 90 while `final_hour` is active (R's "instead grants"). Simulated: 360 / 419 move speed (90 hits the soft cap at 415); the Q dash stays 11 ticks at 360, 10 in R
  - Measured (16.24, 550 units): Q start to the projectile 0.733 / 0.600, to the hit 1.066 / 0.967 (simulation 0.660, 0.990; the distance after the dash varies). Night Hunter 360 toward, 330 away. E cast 0.267 / 0.250, cast start to damage 0.600 / 0.534 (simulation 0.264, 0.561); airborne debuff shown 0.250 (simulation 0.264). BA, BA, E: W procs with E's hit. A spell shield blocks E
  - Measured: Q's cooldown starts when the empowered attack launches (R rank 1: Q ready 4.2 s after the projectile appeared). Saved (unvalidated): `tumble` ends `on_attack` and hands the bonus to `tumble_hit` until the hit; simulated Q ready 4.224 s after the launch
  - Finding, deferred (format): with 2 stacks, a spell-shielded E still procs W (the third stack), but at 0 or 1 stacks it gives none. The stack application is blocked, the proc isn't (W isn't blocked by spell shields, wiki). Our rules can't express "only if blocked": a condition reads the live stacks, so a blocked and an unblocked rule see each other's stack. Kept as blocked entirely (E against a shield at 2 stacks misses the proc)
  - E with the dummy at a wall: damage 0.534 after the cast start, stun shown 0.100 after the damage, ends 1.533 later; the data waited the full knockback (0.264). Saved (owner, unvalidated): input `wall_distance` (0 to `KnockbackDistance`, default 0) next to `terrain`; stun and wall damage `wall_distance / 2000` after the hit, airborne until the wall. Simulated: stun with the hit at 0, 0.132 later at 200 units
  - Tumble's duration, without R (4 runs: Q start, buff icon, icon gone, Q ready): the buff appears 0–0.116 s after the Q start (the dash takes 0.36), so it starts with the cast; it ended 2.767 / 2.934 / 3.000 / 2.767 s after the Q start (2.784 in R), and Q was ready 6.0 s after the icon disappeared (where the timer ran out earlier than the icon, the icon counts). The spread fits one 0.264 s buff update below `Duration` (3 s), which the simulation doesn't model. Saved (unvalidated): the buff on the cast, the reset on arrival; simulated Q ready 9.009 s after the Q start without an attack (measured 8.78–9.0)
  - Earlier plan (simulated at 550 units, Vayne's attack range; level 1 unless noted): Q start to the empowered hit 0.990 (dash 0.363, windup 0.297, flight 0.330); Night Hunter in the stats panel, 360 moving toward the dummy, 330 away (the dash is 11 ticks either way); E start to damage 0.561 (cast 0.264), airborne 0.264; E with the dummy at a wall: stun 0.264 after the hit as entered, or at once; spell shield blocks E and its W stack; level 2 BA, BA, E: W procs with E's hit; level 6 R, Q: Q ready 4.2 s after the empowered hit (rank 1, 6 s − 30 %), 7.26 s after Q without a hit (the buff runs its 3 s)
- [x] **Annie**
  - [x] Q: speed `1400` instead of the missile: now `missile: Disintegrate`
  - [x] Passive: stun after `5` stacks (input max `4`): the stun comes after `MaxStacks` (4); the `5` are Tibbers' enrage stacks (wiki: his next 5 attacks). Input max is now `MaxStacks`
  - [x] Tibbers: armor/MR `5 * level` → `TibbersTotalResists` (equal from level 6, wiki 30–90); enrage `3.036` → `EnrageDuration` (3, wiki; 3.036 had no source since Phase 2); attack speed list, `350 + …` and the aura's `0.25` / `/ 4` sourced from the wiki (Annie: Pets) in R's `assumptions` (`CHECK` per second, harmless)
  - [x] Found: Tibbers' passive (aura, enrage) was unvalidated, so without `allow_drafts` it was left out; `snapshot_owner` and `character: annietibbers` were missing (decisions "Pet snapshots", "Pet stats from CDragon"; the record comes with the next loader run, until then the PUT warns); R `cooldown_starts_on_cast` (wiki "on-cast")
  - Measured (owner): energized Q in flight, then W: W stuns, the stack is consumed on the hit (the design "first ability that lands"). A spell shield blocks Q/W/R, Annie still gets the stack or loses Energized; the simulation does the same
  - Saved (unvalidated): passive, Q, W (only the `5`'s source), R. Not entered: Q's refund on a kill (ROADMAP `on_takedown`), Revenge, the Molten Shield on summon
  - [x] Practice Tool (owner, level 6, times after the R cast start): cast end 0.250, Tibbers and the burst 0.283 (simulated 0.264, one tick), first aura hit 0.367 = 0.084 after the summon (simulated 0.264 after it; one sample, the phase may be a global grid like Veigar's cage: kept), Tibbers' hits 0.667, 1.333, 2.150, 3.133, 4.817, 6.417 (simulated 0.495, 1.188, 2.046, 3.102, 4.983, 6.600). Enrage again by Q's stun 10.067: hits 0.283, 0.950, 1.750, 2.767, 4.433, 6.033 after the stun (simulated 0.924, 1.617, 2.475, 4.422, …)
    - Confirmed: 4 enraged attacks in the 3 s, the 5th stack runs out; each timer runs at the next stack's speed (0.651, 0.765, 0.959 s, measured 0.666, 0.817, 0.983); the enrage ending mid-timer stretches it to a full 1.6 s (measured 1.684)
    - [x] Finding (simulation): **the enrage resets Tibbers' attack timer.** After the stun he hits 0.283 s later; the simulation waited for the running 1.6 s timer (0.924). Fixed: `ResetAttack` in a pet's buff queues its attack at once (`Simulation._reset_pet_attack`; `PetCharacter.attack_due` makes the old timer's due stale), but only while a timer runs: the summon's enrage keeps the first attack delay and gives no double first hit; tests in `test_pets.py`. Data: `on_stack` → `ResetAttack` in `tibbers_enrage` (saved, R unvalidated)
    - [x] Finding (format): **Tibbers' windup stops growing at 0.4 s.** Measured animation start to damage (owner): 0.417 s at 0.625 attack speed (4 attacks; the data gave 0.64), 0.25 / 0.22 / 0.30 / 0.35 s while enraged (40 % of the attack time: 0.23 / 0.26 / 0.31 / 0.38). CDragon has only the 40 % (`mAttackDelayCastOffsetPercent` 0.1) and `castFrame` 11 (0.367 s at 30 fps, a hint, not used). New optional `PetAttack.windup_max` (seconds, no migration: absent = no cap), Tibbers 0.4; his first attack starts 0.15 s after the summon (`first_attack_delay`, animation start 0.134 after it). Rejected: the windup in seconds (doesn't fit the enrage), a formula with the attack time (more than needed)
    - Simulated now (after R's cast start): 0.660, 1.353, 2.211, 3.267, 4.917, 6.534 (measured 0.667, 1.333, 2.150, 3.133, 4.817, 6.417); after the stun 0.231, 0.924, 1.782, 2.838, 4.488, 6.105 (measured 0.283, 0.950, 1.750, 2.767, 4.433, 6.033). The summon series drifts up to 0.13 s because every timer rounds up to whole ticks (0.651 → 0.660, 0.765 → 0.792, 0.959 → 0.990)
  - [x] Loader run (2026-12-22): the hotfix of 16.24.1 was wiki-only and hotfixed only Sion, so 16.24.1 still has no `annietibbers` record; the 17.1.1 preview has it (windup 0.4, range 150, movement 350, as entered). No effect on the results: every stat the simulation reads has a formula or the windup override. The record reaches the live data with 17.1
  - [x] Validate passive, Q, W, R and Tibbers' passive
- [x] **Nidalee**
  - [x] Q: speed `1300` instead of the missile: now `missile: JavelinToss`; distance scaling `0.45` per `155` units, max `5`: now linear over 775 units beyond `RangeThreshold`, center to center (new formula variables `center_distance`, `flight_distance`, decisions "Distance and hitboxes"). Measured (rank 1, 0 AP): 92 at attack range, 172 after flashing 400 back, 227 at max range; simulated 96 / 178 / 227.5 (edge to edge would give 70 at attack range, so center it is)
  - Measured and saved (unvalidated): W 4 ticks 0.8 s apart, the first 0.8 s after springing, springs 1.45 s after the cast end (simulated 2.508 / 3.300 / 4.092 / 4.884 after the cast start, measured 2.500 / 3.317 / 4.100 / 4.900). Pounce lands 0.367 / 0.383 s after the cast (now a dash, from the fixture: simulated 0.363; lock to the 0.433 s animation). Takedown at level 3 (AD 63.16, rank 1): 52 / 116 crit, with 25 AD or 45 AP more 71 / 159, 70 / 134, 89 / 177, all as simulated (crit adds 1 × AD, unamplified). A spell shield doesn't block Takedown (wiki says it does), Pounce and Swipe yes. Start form (`start_form`) and R's `free_rank_levels: [1]` taken from the fixture (decisions "Ability points", "Forms")
  - [x] Hunted Pounce from 750: 0.466 / 0.500 s, fits 1650 (14 ticks)
  - [x] Takedown at a Hunted target: 72 at 930/1000 HP and 98 at 552/1000 HP (63 AD) fit ×1.3 (72.85 / 98.58), not an additive +30 % (71.75 / 91.54)
  - [x] Validate everything
  - [x] Hunt `4` s (passive, W), E `7` s, W input min `1.5`, Takedown `10` s and its `0.3`: `DotDuration`, `ASDuration`, `BuffDuration`, the rest sourced in `assumptions`
  - Found and saved (unvalidated): **Takedown replaced nothing**: the basic attack plus a critting on-hit Damage, about one AD too much and a crit over the whole Takedown. Now the buff's `attack_damage` (magic, `can_crit: false`, crit adds `(crit_damage - 1) * ad` unamplified, wiki) with the new `AttackDamage.dmg_type` (basic + ability damage, format change, no migration: optional with a default), `uncancellable_windup`. E reached its maximum at 100 % missing health instead of 95 % (`MaxHealThreshold`). Pounce and Swipe weren't blocked by spell shields (wiki: yes). Pounce at a Hunted target extends Hunted (and an unused Takedown bonus) by 1.5 s up to 4 s (wiki)
- [x] **Urgot** (only W and the passive; Q, E and R are not entered, they come in Phase 7)
  - [x] W: recast window and buff duration `Duration` (CDragon's 25000 s at rank 5 = the toggle; a buff still active at the end has `end: None`, so it shows like `inf`), recast delay `0.5` sourced (wiki), `on_hit_factor` → `OnHitDamageReduction`, `attack_speed` → `WAttacksPerSecond`; cooldown `max(cooldownTime, 0.25)` (wiki: toggle-off static cooldown 0.25 s at rank 5). Not modelled (in `assumptions`): −125 movement speed, slow resistance, the minion floor, target priority
  - Found: **rank 5 Purge fired one shot.** The DB still had the buff duration `by_rank(4, 4, 4, 4, 0)`; decisions "tick order and endless durations" changed only the fixture to `inf`, and the later script fix (decisions, "Old data fixed by script") took only a literal `"0"`. No other buff duration in the reference set reaches 0. Now rank 1–4: 13 shots (wiki: 13), rank 5 until recast
  - [x] Passive entered (unvalidated): on every hit (BA and Purge's shots), `ADDamage + PercentHPRatio * target_max_hp` physical (ability + area tags: spell effects and spell vamp, no life steal, wiki), `MonsterCap` against monsters, one leg facing the target, so the cooldown buff `leg_cooldown` (`PerLegCD`, no haste) after each shot. Simulated level 1: BA 63 + shotgun 45.2, the next BA without it
  - [x] Found: **`Rule.cooldown` did nothing** (the passive entered with it fired on every hit). Removed with a migration (decisions "Damage modifiers")
  - Found (data checks): the warning about a `duration "0"` sees only the literal; a formula that is 0 at some rank (Urgot's `by_rank`) slipped through. In the ROADMAP (Phase 7)
  - Measured (16.24, level 1, 63 AD, W rank 1): BA 63, with the shotgun 108 (simulated 108.2), the shotgun lands with the BA; 30 s per leg. W cast (HUD timer) to the first hit 0.300 s a bit inside max range, projectile visible after 0.133 (simulated hit 0.264 at 350 units, 0.297 at 450). Rank 5: off to on 0.260 s, on to off 0.500 s (simulated 0.264, 0.528)
  - [x] Finding (format): **Purge doesn't halve the shotgun.** Shot 24, with the shotgun 69 = 24.6 + 45.2. Real on-hits are halved, also those that skip hits (measured, bonus from a BA / from a shot): Sheen 63 / 31, Kraken Slayer 210 / 105, BotRK 60 / 30; Press the Attack is full (40 / 40, as simulated). New optional `Damage.ignores_on_hit_factor` (no migration: a default), set on the passive. Rejected: deriving it from the "Ability damage" tag (the default tag, so an on-hit with a forgotten tag would count fully unnoticed)
  - [x] Validate passive and W
- [x] **Vladimir**
  - [x] E: the fixture's channel with `release` now flies `VladimirEMissile`, `MaxChannelTime`, `TimetoRampMaxDamage`, `MaxHealthCost / 100 / 4`; the 12 % sourced (wiki). The real DB has the channel now too
  - [x] W: slow `-MoveSpeedMod`, damage tagged as area DoT (wiki); `2` s, `0.5` s and `/ 4` sourced (tooltip, wiki)
  - [x] Q: heal `EmpoweredHealTooltip` (by level), surge `FrenzyDuration`; the `0.5` s sourced (tooltip)
  - [x] R: `Duration`, `DamageAmp / 100`, the heal flies `VladimirRHealMissile` (0.4 s) instead of the delay `4.4`
  - Not a re-draft: no damage or heal value changed, only R's heal lands one tick later (burst and flight round up separately). Saved and validated
  - [x] Finding (simulation): **a channel's `exceptions` never applied**, so W waited out the charge. Fixed (decisions "One lane per champion", tests in `test_interrupts.py`)
  - [x] Finding (simulation): Crimson Pact's health raised current health (6 Conqueror stacks at level 6: 500 → 523), the wiki says it doesn't. Fixed: health from a `conversion` raises only the maximum (`follow_max_hp`; only Vladimir has conversions). Rejected: a field of its own on the modifier, until a conversion needs the other behavior
  - Measured (16.24): a Q whose cast outlasts the surge isn't empowered (one run, as simulated); the empowered Q gives a point (owner: known)
  - Measured, E: full charge 1.533 s; release to damage 0.150 (three runs: tap, 1.05 s, 1.53 s; simulated 0.132 at 450 units); a tap charges 0.050 (simulated 0.033)
  - Measured, E then Q 0.033 s later (one run): Q's damage 0.300 and heal 0.333 after its start, E's release 0.367 (wiki 0.25), E's damage 0.533. Not modelled (ROADMAP "Channels")
  - Measured, W (one run, after the cooldown start): cost and untargetable 0.033, ticks 0.067, 0.600, 1.133, 1.783, targetable again 2.233 (simulated 0, 0.528, 1.023, 1.518, 2.013). Late by up to 0.27 s, like the wait for the next 0.264 s buff update, which the simulation doesn't model. Kept at the nominal 0.5 s and 2 s
  - Measured, R: damage 4.067, heal 4.534 (simulated 4.026, 4.455)
  - Measured: a spell shield blocks Q, E and R completely, R's amplification too. The data blocked nothing of R: now `blocked_by_spell_shield`, burst and heal `cancelled_by_block`. The wiki's "does not negate the detonation" is read as a shield that comes later
  - Measured: a spell-shielded Q gives no heal either, but the Crimson Rush point. The heals are rules of their own now (`cancelled_by_block`); a surge is used up by a blocked cast (assumed)
  - [x] Validate everything

## 3. Test group items, runes and summoner spells

- [x] **Sheen**
  - [x] Spellblade buff `10` s: sourced (wiki). Against the wiki's Spellblade notes nothing else to change (granted at the cast start, a cast refreshes it, cooldown from the empowered hit, life steal).
  - [x] Validate
- [x] **Thornmail**: read against the wiki's notes, nothing to change (reactive damage, not blocked by a spell shield, also through shields and invulnerability, Grievous Wounds before the attack's heals)
- [x] **Blade of the Ruined King**
  - [x] 3rd hit (`3`): sourced (tooltip, wiki); slow duration `1` → `MoveSpeedDuration`; the 100 cap against minions and monsters entered (`MonsterDamageCap`, wiki). `CHECK` harmless (percent of current health). The 30 % slow for ranged champions was measured before (decisions, Sivir)
  - Simulated (Garen level 1 against the dummy): Mist's Edge 90, 72.1, 55.8; the slow with the 3rd hit.
  - [x] Validate
- [x] **The Collector**
  - [x] Finding (simulation): **against the target dummy it broke the simulation** ("rules keep triggering each other"): the dummy stays at 1 health, so below 5 %, and each execute triggered the next. Fixed: an execute takes the health only down to `min_health` (test in `test_target_dummy.py`)
  - Not entered, in `assumptions`: Energized bonus damage doesn't trigger it, mounted Kled (wiki); Taxes is gold only
  - Measured (16.24): below 50 health the dummy gets an extra 999 true damage on every hit. The 999 is only the display (wiki); the simulation shows the health the execute really takes, and 0 once the dummy is at 1
  - [x] Validate
- [x] **Hextech Gunblade**
  - [x] Found: a spell shield didn't block it (wiki: it does): now `blocked_by_spell_shield`. The loader sets the flag only for champion abilities and the draft brief lacks the item page's notes (ROADMAP Phase 6)
  - Measured (16.24, about 500 units): damage in the frame of the activation, so no missile (wiki; CDragon's `missileSpeed` 1600 is unused). The slow's icon comes 0.233 s later, within one 0.264 s buff update. Pressed during Lux R's cast time it comes at the end, together with R (as simulated). A spell shield blocks it
  - [x] Validate
- [x] **Conqueror**
  - [x] Stacks `1 if ranged else 2` and `2`: sourced (tooltip, wiki); the level curve past 18 was measured before (Aatrox). `CHECK` harmless (heal in percent of the damage). The draft skill's outdated line about a level cap is gone
  - [x] Found: Ignite gave no stacks (its damage is tagged as proc), and its ticks refreshed them. Measured (16.24, owner): 2 stacks on the cast, the ticks don't extend them. Saved (unvalidated): a rule on Ignite's Grievous Wounds from a summoner slot. Tests in `test_runes.py`
  - [x] Measured (16.24, owner): Malzahar E gives 2 stacks, its ticks don't refresh them; sometimes the last tick gives 2 more and restarts the timer (4 s of ticks against the 4 s per cast). Liandry's burn doesn't refresh, Smite and Challenging Smite's burn give nothing. Saved (unvalidated): the refresh rule is gone, only gaining stacks refreshes (the wiki says any damage does)
  - [x] Measured (16.24, owner): Ahri Q's stacks end 5 s after the first hit, so its return doesn't refresh either. Liandry's burn gives no stacks of its own, item actives give 2, both as simulated (Lux Q with Liandry's; Hextech Gunblade)
  - [x] Validate
- [x] **Electrocute**
  - [x] 3 hits, the `0.25` s delay: sourced (tooltip, wiki). Against the wiki's notes nothing else to change (window from the first stack, one stack per cast, Ignite gives one)
  - [x] Validate
- [x] **Ignite**
  - [x] Read against the wiki's notes: 5 ticks 1 s apart (measured before), Cleanse removes the damage but not Grievous Wounds, not amplified. Its Conqueror stacks: see Conqueror
  - [x] Validate
- [x] **Cleanse**
  - [x] Found: **the DB's list lacked Charm, Flee, Polymorph and Root** (added only to the fixture), so Ahri's Charm ran its full time through a Cleanse. Saved (unvalidated); simulated: Charm and Root end with the cast. Compared all test group fixtures with the DB: the other items, runes and summoner spells are equal; the champions differ by their reviews
  - [x] Validate

## 4. Pilot re-drafts (changed after their first review)

- [x] **Press the Attack**
  - [x] 160 at level 18 is right (wiki 40–160; the tooltip's `?` is a value only the client knows). Simulated: the third attack, its on-hits (Blade of the Ruined King) and the proc aren't amplified, everything after is ×1.08; the 6 s cooldown starts on the proc
  - [x] Measured (16.24, owner): Darius' bleed keeps the amplification up, as simulated (every tick refreshes the 5 s, unlike Conqueror's stacks)
- [x] **Exhaust**: nothing to change. Simulated: Darius' attacks and bleed ticks 35 % lower for 3 s, both debuffs gone with a Cleanse
- [x] **Bone Plating**
  - [x] Simulated: the triggering hit is full, the next 3 cast instances are reduced within 1.5 s (true damage too). The cooldown from the end of the window was measured (16.23, 56.7 s); its `assumptions` line still calls it open, remove it in the final pass
  - [x] Measured (16.24, owner): of Ignite and Malzahar E only the second tick is reduced, as simulated (once per cast instance, wiki). The `assumptions` line on DoTs still says unverified, remove it in the final pass too
- [x] **Liandry's Torment**
  - [x] Simulated: 6 burn ticks per hit, a refresh keeps the rhythm; Suffering 1, 2, 3 stacks a second apart, ending 3 s after the last damage. Hextech Gunblade's active triggers the burn, an attack doesn't. `CHECK` harmless (percent of health, Suffering's bonus)
  - [x] The cap against monsters (`MonsterDamageCap`, 40 per second, wiki: 20 per tick) was missing: saved (unvalidated)
  - [x] Validate
- [x] **Zhonya's Hourglass**: nothing to change (`Stasis` alone). Simulated: a running bleed and a missile already in the air deal nothing for 2.5 s, the bleed's later ticks count again; usable while rooted, not while stunned
- [x] **Banshee's Veil**: nothing to change. Simulated: blocks one ability (Hextech Gunblade's active too), attacks and Ignite go through; back 40 s after the last champion damage, DoT ticks restart it, a pet's don't
- [x] **Dark Harvest**: nothing to change. Simulated: the hit that crosses 50 % doesn't trigger, the next one does; Liandry's burn doesn't; a soul after 1.75 s, +11 on the next proc after the 35 s cooldown; magic for Lux, physical for Garen with AD. The script's "no damage or heal" is harmless (its runs stay above 50 %)
- [x] **Lich Bane**: nothing to change. Simulated: only the empowered attack's windup is shorter (4 instead of 5 ticks for Lux), the next attack keeps its time; one proc per attack, the cooldown from the hit, a cast during it gives nothing; no Conqueror stacks of its own
- [x] **Aphelios**: Infernum's `[ba, r]` filter, Gravitum Q's stage condition, W's 0.25 s swap, the Sentry (`first_attack_delay 0.37`, `can_crit`), Severum's stacking shield, R's `on_attack: false`; unsourced `0.7` in x2 and x4
  - [x] Read against the wiki's notes and simulated. Nothing to change: passive, the Sentry, Severum's stacking shield, Gravitum Q's stage condition, W's swap
  - [x] Found. Saved (unvalidated):
    - Spell shield: Calibrum Q, Gravitum Q and Duskwave's wave went through it (wiki: all three blocked). The flag sits on the rules, or the mark's proc and Gravitum's slow from attacks would be blocked too
    - R read its weapon at the impact, so R then W gave the other weapon's effects. The buff `vigil_weapon` keeps the weapon of the cast; Duskwave's volley does the same with the off-hand (`volley_weapon`)
    - R: `cast_time` 0.5 (measured in 16.23, was still 0.6); Gravitum's 99 % slow and Crescendum's chakrams come with the attack, not the blast; its attack no longer gains from chakrams (87 damage from the six it had just made); with Severum the blast heals too, at the ability rate; Infernum's 110 % AD crits like the rest of the attack; `free_rank_levels`
    - Severum Q: the cooldown starts after Onslaught (wiki: post-effect); the last shot, landing after its end, healed at the basic rate and used up a Calibrum mark
    - Duskwave: the volley fired on-attack effects, its marks, slows and chakrams came before its hit, and Aphelios could attack before it. The wave hit after the cast instead of during it, and the volley had a windup and the main weapon's missile
    - Crescendum: attacks refresh the chakrams. W: static cooldown, haste divided out (the data check warns about it, intended)
    - `0.7` in x2 and x4 sourced (wiki, Gravitum's initial slow)
  - [x] Measured (16.24, owner, attack range 550): R's blast 0.734 s after the cast start, 0.950 one Flash further (2050/s, not the wiki's 1000/s, launched 0.44 s after the cast start); the attack after the blast 0.300 s with Severum, 0.467 with Crescendum, 0.566 with Gravitum (0.467 one Flash further), so it doesn't fly from Aphelios. Saved: 0.3 s with Severum, else 0.5, without windup and flight (`attack_speed` 100 and a Melee buff only while the attack is made; no format change needed). Calibrum and Infernum not measured
  - [x] Measured (16.24, owner, attack range 550): Duskwave's wave hits 0.267 s after the cast start, the Gravitum volley at 1.000, the next attack at 1.500 (simulated 0.297 / 1.023 / 1.518). The volley keeps the old off-hand weapon after W; W can't be used during the cast
  - [x] Measured (16.24, owner): R's attack deals the same 118 with 0, 6 and 12 chakrams; with Severum the blast heals too, at the ability rate (level 6: +12 and +250, then +6), and at full health the flat heal becomes a shield too (301 at level 18, the maximum); a spell shield on Gravitum Q uses up the debuff, one on Duskwave stops the volley too; R and one attack trigger Electrocute, so blast and attack are separate cast instances
  - [x] Found: attack and W mixed two weapons (the missile from the attack's start, the effects from the hit): an attack followed by W lost Gravitum's slow, Infernum's +10 % and the chakram bonus. Measured (16.24, owner, 550 units): W then attack hits 0.734 to 0.767 s after W with the new weapon's projectile (simulated 0.726), without W 0.57 to 0.65 s after the attack's start, so attacks aren't locked during W's 0.25 s; R starts at once and is the new weapon's. So W stays a delay, not a cast time. Fixed in the code (missile chosen at the launch) and the data, saved (unvalidated): each shot carries its weapon's effects
  - [x] Validate W, R and the five weapons
- [x] **Sylas**: passive refresh (`on_attack_start`, `remaining_`), Petricite Burst's `attack_damage` and crit formula, E's chains and cancellable pull, R (Hijack)
  - [x] Read against the wiki's notes and simulated. Nothing to change: the refresh, Petricite Burst's crit (within 1 damage of the 16.23 measurements), Sheen and Blade of the Ruined King stay physical, life steal, Conqueror stacks once per Q, E's blocked chain (no pull, no knock-up), Hijack's cooldown restart, AD ratios as AP (Darius, Riven)
  - [x] Found. Saved (unvalidated):
    - Passive: a stun during Petricite Burst's windup cancelled the attack (wiki: uncancellable windup). The `assumptions` line saying the simulation never cancels windups is outdated: `uncancellable_windup`
    - R: casting the hijacked ultimate gave no Unshackled stack (wiki: every ability cast does). An `on_cast` rule while `hijacked` is active, one stack per cast, so also per recast
    - Unit kinds were missing: Petricite Burst's 115 % against monsters, Q's detonation 40 % against minions, W heals only off champions
  - [x] Found, simulation: a stolen ultimate's own stats and rules count from the fight's start (Annie's 20 % magic penetration on a Q before the steal). Fixed (decisions "Hijack")
  - [x] Measured (16.24, owner), saved (unvalidated):
    - Q: at about maximum range the chains hit at the end of the cast (0.416 s after its start), not 0.86 s: no missile. Detonation 1.000 s after the cast start (simulated 1.056)
    - A spell shield blocks W's heal with the damage (it healed before); Q's detonation still hits after a blocked chain, as simulated
    - W, then Q: Q's cast starts 0.117–0.133 s after the strike, also when pressed during the dash (five runs): a 0.125 s lock for everything. The 0.22 s of 16.23 for attacks contained the click
  - [x] Measured (16.24, owner), nothing to change:
    - E2: chain hit to knock-up 0.300 and 0.384 s. The range follows from the chain's flight (0.267 and 0.400 s: about 490 and 680, edge to edge), and the entered model gives 0.304 and 0.410 s there. The 0.567 s of 16.23 is the outlier (0.44 s expected); E's `assumptions` line calling it open can go in the final pass
    - E, E: Abduct's cast starts 0.267 s after Abscond in both runs, the end of a full dash (0.276 s), not the wiki's 0.2 s; an earlier start isn't ruled out
  - [x] Found: R resets the attack timer (CDragon tags `Trait_AttackReset`). Measured (16.24, owner, 0.73 attack speed, three runs clicking on after R): the empowered attack hits 0.283 / 0.367 / 0.284 s after R's cast end, not a full attack time after the last one (a first run without the clicks looked like no reset). Saved (unvalidated): `ResetAttack`, no lock (the time after R is the slow windup and the click, see below)
  - [x] Measured (16.24, owner): casting the stolen Tibbers gives an Unshackled stack, as entered. One per recast (Ahri, Riven) isn't measured
  - [x] Measured (16.24, owner, stats panel, level 6): Annie's magic penetration is 0 % before the steal, 10 % while Sylas holds the ultimate and while Tibbers lives, 0 % after Tibbers' end, as the wiki says
  - [x] Found: Unshackled's attack speed came too early. Measured (16.24, owner, Q then attack, level 1, 0.645 attack speed): the attack hits 0.383 / 0.350 / 0.333 s after Q's cast end, so it has the windup without the bonus (0.260 s, with it 0.116 s) plus the click; the same after R. Its damage is empowered all the same. Saved (unvalidated): the attack speed is its own buff `unshackled_speed`, 0.132 s after the stack. An attack right after a cast doesn't get it, one after W's strike or with stacks left does
  - [x] Validate passive, Q, W and R
- [x] **Lux**: E's recast (`counts_as_cast: false`, stage condition), W's stacking return shield and `from_cast_start`
  - [x] Script all `ok`. Read against the wiki's notes and simulated. Nothing to change: R, W (the measured 2.2 s for the return fits CDragon's wand missiles, 1175 units out and back from the cast start: 2.209 s), the mark's order with R, no mark after a blocked Q
  - [x] Found: against a spell shield E's zone never exists, because it is a debuff on the target and the shield blocks it. The recast then waits for the whole cooldown and casts a new E (simulated with Banshee's Veil at 500 units: second E at 8.019 s)
  - [x] Found: a recast in flight waits for the zone and holds up the rest of the combo (E, E, Q at 500 units: Q starts at 0.990 s instead of 0.264). The wiki allows the recast in flight, it detonates on arrival
  - [x] Found: both "Not entered" mark refreshes (attack windup to 0.25 s, R's cast to 1.25 s) can be entered now, like Sylas' passive (`remaining_`, `ApplyBuff` with `stacks: "0"` and `duration`). Simulated: a mark with 0.76 s left at R's cast start isn't consumed. The attack's 0.25 s covers only the windup, not the flight
  - [x] Q: `speed` 1200 as a literal instead of `missile: LuxLightBindingMis` (same speed)
  - [x] Measured (16.24, owner):
    - E against a spell shield: the zone slows, the shield breaks only at the detonation (manual or automatic), which deals no damage. The wiki's general rule (Spell shield: persistent area damage isn't blocked)
    - E at maximum range: the slow starts with the missile's arrival (debuff 0.95 / 0.933 s after the cast end), the early recast detonates 1.100 s after the cast end, without a recast 5.2 s after the arrival
    - An attack in flight when E detonates consumes the new mark, so the mark is checked at the hit, as simulated
  - [x] Saved (unvalidated): E with the zone on Lux instead of the target, recast in flight, Q's missile, the mark's refreshes. Simulated against the measurements (from the cast start): slow 1.188 (1.200), early recast 1.386 (1.367), automatic detonation 6.402 s (6.400)
  - [x] Found: E's recast detonates during R's cast time (measured 16.24, owner), ours waited for it. New field `Stage.usable_during_casts` (decisions), set on the recast. Simulated E, R, E: the detonation at R's start, R consumes E's mark and sets a new one
  - [x] Measured (16.24, owner): E's recast also detonates during Q's cast time and during an attack's windup, and the attack goes on (ours waited for the launch; `usable_during_casts` covers windups now). A press in flight detonates on arrival; one during E's own cast time is ignored, as simulated (our recast waits for the cast's end)
  - [x] Validate passive, Q and E
- [x] **Ahri**: Q's returning missile (`turn_at 900`), R's `recast_window_from: first`
  - [x] Found: Q went through a spell shield completely (the wiki says "Special", so the loader set no flag). Measured (16.24, owner): the shield blocks only the first pass, the return hits. Saved (unvalidated): `blocked_by_spell_shield` on Q; the return lands after the 0.1 s window. Only near the turning point (simulated at 800 units) both passes land within it and both are blocked, as the wiki's rule says; not measured
  - [x] Simulated: Q's return 1.22 s after the cast start at 550 units (`turn_at` measured before, 16.23). R's three dashes cost mana once; a recast 14.0 s after the first cast still dashes, one after more than 15 s waits for the cooldown, which counts from the first cast. A spell shield blocks Charm with its CC and only the first of R's three bolts
  - [x] Found: W's second and third flame were always reduced. Measured (16.24, owner): a spell shield blocks only the first flame, then the second deals the full damage and the third the reduced, so only a flame that hit reduces the next ones. Saved (unvalidated): each hit marks the target with the buff `fox_fire_hit`, the later flames read it. Simulated at rank 5: 120 / 48 / 48 without a shield, blocked / 120 / 48 with one
  - [x] Validate Q and W
- [x] **Jinx**: Q (Fishbones' percent modifier, Rev'd up's `stack_decay`), E's input bounds
  - [x] Q read against the wiki's notes: nothing to change. Simulated: Rev'd up's stacks fall 2.5 s after the last attack, then every 2.64 s; Fishbones' attack is 110 % AD, 220 % as a crit (the script's `CHECK` 11 is harmless, a split hit)
  - [x] Found: W's cooldown started after the cast time, the wiki's list (page Cast time) has it at the cast start. Saved (unvalidated): `cooldown_starts_on_cast`
  - [x] Found: R ignored the scenario's distance (an input `rocket_flight_time`, default 1 s, from before `flight_distance`): the same damage at 100 and at 1500 units. Saved (unvalidated): input removed, damage grows over 1500 units and the flight is 1700/s, 2200/s beyond 1350 (wiki), which fits the four shots measured in 16.23. Simulated at rank 3 without items: 99.5 at 100 units, 227 at 525, 500 from 1435 (1500 from her center)
  - [x] E's input bounds are formulas (`GrenadeArmTime`, `GrenadeDuration`); the `assumptions` line saying they can't be is removed
  - [x] Found: E and R went through a spell shield (wiki: "special"). Measured (16.24, owner): it blocks E's damage and root on contact and R's explosion, but not the chompers' explosion at the end of their lifetime. Saved (unvalidated): the flag on both, and that last explosion as E's new outcome `expires` (damage without root, 5 s after the landing, not blockable)
  - [x] Found: E armed too early. Measured (16.24, owner, 5 runs, target standing still in the last three): landing about 0.4 s after the cast as entered, then the chompers light up after 0.733 to 0.750 s and the damage comes with it (0.70 to 0.80 s; one outlier at 0.933), not after `GrenadeArmTime` 0.5. Saved (unvalidated): `GrenadeArmTime + 0.2`, also as the step-in input's minimum and default; simulated 1.155 s from cast to damage, measured 1.146 on average without the outlier
  - [x] Validate W and R
  - [x] Validate E

## 5. Pilot, unchanged since its review

Lower risk, but validated without a full read is possible.

- [x] **Arcane Comet**
  - [x] Found: **it never dealt damage.** Its delayed damage rules asked for "not on cooldown", but conditions are checked at the impact, 0.8 s after the cooldown started. Saved (unvalidated): the falling comet is a buff on the target like Electrocute's strike; lands 0.825 s after the hit (measured 0.85), blocked by a spell shield. `check_reference.py` now reports objects whose rules never deal damage or heal
  - [x] Validate
- [x] **Heal** and **Barrier**
  - [x] Script all `ok`. Simulated at level 18: Heal 318, 191 under Ignite's Grievous Wounds; Barrier 460 for 2.5 s
  - [x] Found: both waited for the end of a stun (simulated with Riven W: 0.759 s), and so did **Exhaust** and **Ignite** (already reviewed); only Cleanse had `usable_during_cc`. The wiki (Summoner spell, Crowd control): only stasis and suppression disable all summoner spells, other CC only the movement ones (Flash, Teleport, Hexflash, Mark). Saved (unvalidated): the flag on all four
  - [x] Measured (16.24, owner): all four work during Lux R's cast time and during an attack's windup, ours waited for the end. Saved (unvalidated): `usable_during_casts`. Simulated: the spell at once, R's and the attack's hit unchanged
  - [x] Measured (16.24, owner): **Cleanse** (already reviewed) does too. Saved (unvalidated): `usable_during_casts`
  - [x] Validate Barrier, Exhaust, Ignite and Cleanse
  - [x] Heal's debuff entered (owner): the buff `recently_healed` halves a Heal within `DebuffDuration` (30 s) of the last one. Saved (unvalidated). No 1v1 combo reaches it (240 s cooldown, no second Heal allowed); an ally's Heal (2v2) must read the target's buff instead
  - [x] Validate Heal

## 6. Unvalidated, newest

- [x] **Garen** (whole champion): Q's partial crit `×1.146 / ×1.126` (decisions "Crits")
  - [x] Read against the wiki's notes and simulated. Nothing to change: passive, W, R, Q against a spell shield (only the silence is blocked), E through a spell shield, the armor shred from the 6th spin. The script's `CHECK`s are harmless (split hit, nearest enemy's bonus)
  - [x] Found: a stun during Q's attack windup cancelled it (wiki: uncancellable). Saved (unvalidated): `uncancellable_windup`
  - [x] Found: E's recast procced Sheen (wiki: it doesn't), W's input `courage_stacks` had no `max`. Saved (unvalidated): `counts_as_cast: false` on the recast, `max` 150 (`ResistMax / ResistGainOnKill`)
  - [x] Measured (16.24, owner): R during E starts at once and ends E, Q and W don't (ours spun on through R). Saved (unvalidated): an `on_cast` rule in `judgment`, and the recast needs `judgment` running
  - [x] Measured (16.24, owner), nothing to change: R's damage 0.466 / 0.467 s after the cast start (simulated 0.462), one frame after the cast bar's end, so no flight at 900
  - [x] Measured (16.24, owner): Q's activation to its hit 0.434 / 0.350 s at level 1 (0.625 attack speed) and 0.367 / 0.350 / 0.334 s at level 18 with 6 Daggers (1.388); simulated 0.297 and 0.231, without the wiki's attack lockout. Saved (unvalidated): the buff `decisive_strike_lockout` blocks attacks for 0.099 s (3 ticks), now 0.396 and 0.330. "Shortened with attack speed" (wiki) didn't show beyond the shorter windup
  - [x] Measured with it: Q's hit to the next attack's hit 1.616 / 1.600 s and 0.766 / 0.734 / 0.783 s (simulated 1.617 and 0.726), a normal attack time. So CDragon's own attack time for `GarenQAttack` (`mOverrideAttackTime`, 1.7 s − 0.2 × bonus attack speed) doesn't set the timer
  - [x] Measured (16.24, owner, E's tooltip at level 18 with the attack speed shard): 9 spins with 1 Dagger (1.138), 10 with 2 (1.200), so the shard doesn't count (wiki: only item stats and level growth). New formula variable `item_growth_attackspeed` (decisions), saved in E (unvalidated); simulated 9 and 10
  - [x] Measured (16.24, owner): every spin gives 2 Conqueror stacks (ours only once per cast), but E alone doesn't trigger Electrocute. So the spins share one cast instance and Conqueror makes an exception. Saved (unvalidated) in Conqueror, with its fixture: `cast_cooldown` is 0 while `judgment` runs. The data check knows `judgment` as a buff read from outside its object (`data_checks.FOREIGN_BUFFS`), so it doesn't warn
  - [x] Validate Q, W, E and Conqueror
- **All Smites**, read against the wiki's notes (Smite and the pets' buffs) and simulated
  - [x] Found: all four upgrades waited for the end of a stun and of Lux R's cast time (wiki: usable during cast times and channels). Saved (unvalidated): `usable_during_cc`, `usable_during_casts`
  - [x] The damage to monsters and minions entered with the unit-kind flags; the slow only for champions and pets
- [x] **Smite**: not entered on purpose (it can't target champions), the reason is in `assumptions`
- [x] **Unleashed Smite**: 40 true damage, 20 % slow for 2 s, blocked by a spell shield
  - [x] Validate
- [x] **Primal Smite** (Scorchclaw, 1101): the script's `CHECK` (burn 4 × 32.4) is harmless: 1.25 % max health per tick, 4 ticks (wiki)
  - [x] Found: an attack with full Ember against a spell shield lost its burn and used up the shield, so the next Smite went through. The spell's `blocked_by_spell_shield` also covered its Ember rule; the wiki names only Smite itself as blocked. Saved (unvalidated): the flag is off on that rule
  - [x] Measured (16.24, owner), nothing to change: the first burn tick lands with the hit, the slow lasts 3 s (CDragon, tooltip; the wiki says 2)
  - [x] Measured (16.24, owner): Tibbers' damage triggers the burn, again about 17 s later (ours excluded pet damage). Saved (unvalidated): the trigger takes pet damage like Liandry's; simulated 16.8 s
  - [x] Measured (16.24, owner): the spell shield stays up after an attack with full Ember and the burn still comes, as now simulated
  - [x] Validate
- [x] **Primal Smite** (Gustwalker, 1102): only the active counts, the movement speed needs brush
  - [x] Validate
- [x] **Primal Smite** (Mosstomper, 1103): shield 200 up to level 10, 220 at 11, 360 at 18, as in the wiki and the tooltip. The script's `CHECK` was its own bug (it read the first Primal Smite's tooltip), fixed
  - [x] Validate
