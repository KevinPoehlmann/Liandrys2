# League mechanics reference

The general game rules the simulation has to follow, collected from the League wiki (live state, read 2026-11-19). Champion and item details live in the fixtures, not here.

Each section ends with **Simulation:** what the code does today. ⚠ marks a gap or a deviation. Points marked *(unverified)* came from parts of a wiki page that could not be read word for word; check them before building on them. Points marked *measured* or *checked in game* come from the practice tool (patch 16.23 unless dated otherwise); they win over the wiki. Facts about one ability only stay in that object's `assumptions`; this file keeps what holds beyond it.

Wiki base URL: `https://wiki.leagueoflegends.com/en-us/<Page>`

---

## Ticks
Pages: Tick_and_updates (edited 2024-11, marked "needs clean-up")

- The server ticks every **0.033 s** (33 ms), i.e. 30.30 per second. Under load ticks can take longer (the game slows down).
- Anything that would end in the middle of a tick happens on the **next whole tick**: a 0.25 s cast time takes 8 ticks = 0.264 s.
- Some things only update every n-th tick: buffs every 8 ticks (0.264 s) and health regen every 16 ticks (both from the Damage_over_time page; the Tick page itself lists no cadences). The phase of these cadences runs from game start.

**Simulation:** `TICK_SECONDS = 0.033`; `to_ticks` rounds every duration up to whole ticks. ✓ ⚠ No update cadences; effects that wait for the next buff update (Ignite's first tick) happen right away, because the game clock's phase is unknown.

## Champion stats and level growth
Pages: Champion_statistic

- Stat at level n: `base + bonus + g × (n − 1) × (0.7025 + 0.0175 × (n − 1))`, g = growth per level. Level 1→2 adds 0.72 g, 17→18 adds 1.28 g, 19→20 adds 1.35 g.
- Growing stats: AD, armor, MR, HP, HP regen, mana, mana regen, attack speed. Everything else is base-only or bonus-only.
- Growth counts as **base** for AD/armor/MR/HP (`bonus_ad` = total − base excludes it). Attack speed growth counts as **bonus** attack speed (see below).

**Simulation:** `get_base_stat` uses exactly this formula. ✓

## Levels 19 and 20
Pages: none (practice tool, levels 19/20 exist there)

- Rule of thumb: **what scales linearly with level keeps scaling past 18** at the same step. Measured: Tibbers' HP and Annie E (level 20), Conqueror's adaptive force per stack (tooltip at 19 and 20: 2.5 and 2.6 AD with Aatrox), Electrocute's CDragon curve (250, 260), Barrier's shield (100–460 over 1–18, measured 502 at level 20). The wiki rarely says so; its "1 – 18" ranges end at 18 only because the normal game does.
- CDragon's level interpolations carry `mScalePastDefaultMaxLevel: false` where they stop at 18; without the field they continue.
- Levels 19 and 20 give an ability point like every level (owner). With 5/5/5/3 ranks everyone is maxed at 18; only Udyr (4 × 6 ranks) can spend them. Which level each rank needs comes from CDragon (decisions "Ability points").

**Simulation:** the translator continues interpolations past 18 unless `mScalePastDefaultMaxLevel` is false. ✓ Hand-made formulas write level curves as `start + (end - start) * (level - 1) / 17`, without `min(level, 18)`; a cap only where a measurement shows one. Level lists (`values` per level) and breakpoints come from CDragon as they are.

## Role quests
Pages: [Role Quests](https://wiki.leagueoflegends.com/en-us/Role_Quests) (edited 2026-11-08, newest entry V26.19); CDragon `items.cdtb.bin.json` (`RoleQuestGroup`)

- The role picked in champion select gives a quest; finishing it gives a reward, which is an item in the inventory's role quest slot (slot 8). The quest's progress itself (points, gold, XP) doesn't touch a fight.
- Top: level cap 20; Unleashed Teleport as a bonus summoner spell, or with Teleport equipped a shield of 35 % max health for 10 s after its channel and 30 s less cooldown.
- Jungle: Unleashed Smite becomes Primal Smite (one reward per pet); bonus movement speed in the jungle and river. The jungle role needs Smite in one slot. The upgrade comes when the pet item has no stacks left; then the pet leaves the inventory (owner). CDragon names a reward's pet only by its icon (1209 Mosstomper, 1210 Gustwalker, 1211 Scorchclaw). Smite grows with the pet: Unleashed Smite once it has eaten enough treats (40 true damage and a 20 % slow for 2 s against champions), Primal Smite when fully grown (the same against champions, plus the pet's passive: Scorchclaw's burn and slow, Mosstomper's shield, Gustwalker's movement speed). The numbers live on Smite's record and the pet item's.
- Mid: **8 % bonus AD and 8 % AP** (tooltip: "bonus Attack Damage", so it scales the bonus like a percent modifier; AP has no base). Tier 2 boots upgrade for free into exclusive tier 3 boots (Gunmetal Greaves, Swiftmarch, Immortal Path, Crimson Lucidity, Chainlaced Crushers, Armored Advance, Spellslinger's Shoes).
- Bot: the role quest slot holds the boots, which frees a 6th slot for other items; gold.
- Support: Runic Compass becomes Bounty of Worlds, which upgrades for free into Bloodsong, Celestial Opposition, Dream Maker, Solstice Sleigh or Zaz'Zak's Realmspike.

**Simulation:** the reward is `Setup.role_quest`, an item in the slot `rq` whose passive holds its effect (mid: two `mode: percent` modifiers with `BonusADAP`). ✓ Levels 19/20 need the top reward. ✓ `i7` holds boots with the bot reward. ⚠ Tier 3 boots and Bounty of Worlds aren't refused without their quest yet (item picking). ⚠ Primal Smite waits for Smite's data.

## Damage and mitigation
Pages: Damage, Armor, Magic_resistance, Armor_penetration, Magic_penetration

- Three damage types: physical (armor), magic (MR), true (not mitigated).
- Multiplier for resistance R: `100 / (100 + R)` if R ≥ 0, else `2 − 100 / (100 − R)` (at most 2×, i.e. −100 armor = 1.5×).
- Order, per damage type:
  1. flat resistance reduction (stacks additively, can go below 0)
  2. percent resistance reduction (stacks multiplicatively, skipped if R ≤ 0)
  3. percent penetration (stacks multiplicatively, skipped if R ≤ 0); bonus-only percent pen (Lord Dominik's style, K'Sante R, Yasuo R) applies to bonus resistance only
  4. flat penetration / lethality (stacks additively, can't push below 0, skipped if R ≤ 0)
- Reduction changes the target's resistance for everyone; penetration only changes the value used for this attacker's damage.
- Base and bonus resistance are tracked separately (for bonus-only pen). The page contradicts itself on how flat reduction splits between them; its examples split proportionally.
- Damage amplification and reduction (percent, flat) exist; they stack multiplicatively with resistances, but the page gives **no fixed order** *(unverified)*.

Damage modifiers (page Damage_modifier, marked outdated):
- A modifier changes the whole damage instance by a percent or flat value, optionally only for one damage type. It is not extra damage.
- **Damage dealt** modifiers stack **additively** (since V26.09, before multiplicatively). **Damage received** modifiers stack **multiplicatively**, also with the reduction from armor/MR.
- Flat reduction: some before resistances (Fizz passive, Leona, Amumu, Guardian's Horn), some after (Bone Plating, Warden's Mail); how often a DoT is reduced is per source (Bone Plating: one tick per cast, see below). It can reduce **true damage**: Bone Plating does (wiki, checked in game 2026-12-06), against the older reading "never against true damage".
- Whether a percent modifier touches true damage is per source: Press the Attack's 8 % amplification includes it (checked in game 2026-12-06), Hemoplague's doesn't, Exhaust's 35 % less damage dealt leaves it out except some on-attack true damage (wiki).
- Ignite and Smite are unaffected by damage modifiers. Some amplifiers deal their bonus as a separate damage instance (Zed R, Illaoi E). *(unverified)*
- Sources (wiki, read 2026-12-06): Exhaust −35 % damage dealt for 3 s, not true damage (a bug lets it reduce true damage from basic attacks). Liandry's Suffering +2 % per second in combat with champions, up to 6 %, not true damage (since V8.5); its page still says it stacks multiplicatively, but the additive rule above is measured (in game 2026-12-06, Lux R on the practice dummy: Liandry's + Press the Attack 1534 → 1749 = ×1.14, not ×1.1448; with Haunting Guise and Riftmaker at full stacks too, 8 + 6 + 6 + 8 % = ×1.28: 1405 → 1799, multiplicative would be 1842). The dummy counts as a champion for both, and Liandry's and Haunting Guise stack with each other: their passives have different names (Suffering, Madness), and only passives with the same name are unique. Press the Attack +8 % damage against champions until 5 s after leaving combat with them, true damage included except Smite (V25.S1.3); not on the attack that procs it.
- Bone Plating (wiki): after damage from an enemy champion, the next 3 spells or attacks from **that** champion deal 30–63.5 (level) less, for 1.5 s, 55 s cooldown. Reduces the post-mitigation damage, true damage included, **once per cast instance** (not per damage instance; a later instance of the triggering cast can be reduced, Kled; measured 16.24: of Ignite and Malzahar E only the second tick, the first one triggers it). The triggering instance isn't reduced; damage reduced to 0, dealt to shields or absorbed by invulnerability doesn't trigger it.

Invulnerability (page Invulnerability): all damage taken becomes 0, true damage included (only Ivern's Friend of the Forest and the Nexus Obelisk get through). Life steal, vamp, drain and pre-mitigation effects (Zed R's mark) have no effect, effects that trigger from damage are prevented. An invulnerable champion with Thornmail still reflects. Stasis = invulnerable + untargetable, and no moving, attacking or casting. Kayle R and Taric R give invulnerability alone, so the bearer can still be attacked. CC on an invulnerable unit: not on the page.

**Simulation:** `Character._calculate_damage` applies percent pen, then flat pen, then clamps at 0. Percent pen stacks multiplicatively (`MULTIPLICATIVE_STATS`). ⚠ No resistance reduction yet. ⚠ When it comes, the clamp at 0 is wrong: a negative resistance from reduction must stay negative and use the negative formula. ⚠ No base/bonus split for bonus-only pen. Damage amplification: stat `damage taken percent` on the target, multiplied after resistances, sources multiply, true damage excluded (Hemoplague). ✓ Damage dealt: stats `damage dealt percent` (physical and magic) and `all damage dealt percent` (true damage too) on the dealer, sources add up, summoner spells unaffected ✓. Flat reduction after resistances: `Buff.damage_block`, once per cast instance (Bone Plating) ✓. `Invulnerable` and `Stasis` drop all damage before anything else ✓. ⚠ No flat amplification, no flat reduction before resistances (Fizz passive, Leona W, Amumu), no per-type percent modifier (Kassadin's passive); the owner's damage dealt modifiers don't reach a pet *(unverified)*.

## Damage tags
Pages: Damage (marked "substantially incomplete" by the wiki)

The engine tags each damage instance; tags imply default properties:

| Engine tag | Meaning | Default properties |
|---|---|---|
| BasicAttack | basic attacks | life steal, on-hit |
| ActiveSpell | most abilities and item actives | triggers ability effects (spell effects) |
| AOE | area damage | usually penalized vs single target |
| Periodic | DoTs, channels | does not break sleep |
| Proc | secondary damage (on-hit, spell effects) | does not chain further effects |
| Indirect | not directly caused by the player | rare |
| Pet | summoned units, credited to the owner | |
| Item | item and summoner spell damage | |
| OnHit | all on-hit effects | |

Untagged damage is called "default damage" (executes, zero-value instances). Per-instance properties include `ApplyLifesteal`, `ApplyOmnivamp`, `ApplyCritical`, `TriggerOnHitEvents`, `RespectDodge`, `EnableKill`.

**Simulation:** `DamageType` uses the tooltip names (Basic, Ability, Area, Proc, …), close to but not identical with the engine tags (e.g. no Periodic, Item, OnHit). ⚠ Only the first tag reaches `ProcessedDamageProperties`. Nothing reacts to tags yet. Decided: the final tag list follows the **engine tags**; switch when the first item/rune reacts to them.

## Triggers (on-action effects)
Pages: On-action_effects (incomplete), On-damage_effects (stub), Attack_effects/Abilities, Ability_effects (redirect from Spell_effects)

The game's trigger categories:

| Category | Fires when | Examples |
|---|---|---|
| on-attack | the windup completes (some: when the attack starts) | Kayle passive waves, Rageblade, Runaan's |
| on-cast | an ability is cast, **some at the start of the cast time, others at the end** | Annie passive, Lucian passive, Sheen gaining its buff |
| on-hit | together with the attack's damage (on-hit formulas see the target before the hit); any basic damage applies on-hit unless it is an on-hit effect itself | BotRK, Sheen proc, Thornmail (on being hit), Urgot W, Ezreal Q |
| on-damage | any damage instance lands (also blocked damage; not if invulnerable, dodged or blinded) | Darius bleed, Conqueror, Black Cleaver, Liandry's |
| on-spell | an ability lands ("on-hit for abilities") | Luden's |
| on-cc / on-immobilization | a CC is applied | Aftershock, Volibear Q |
| on-crit | an attack crits | Tryndamere E cooldown |
| on-death | a kill, sometimes an assist or own death | Triumph, Master Yi passive refund |
| on-heal / on-shield | a heal or shield is given | Aery, Ardent Censer |

- **Spell effects** (Liandry's, Luden's, Rylai's, Arcane Comet, Dark Harvest, …) trigger on any ability damage, **including attacks that count as abilities**. A second group (Muramana, Shojin, Horizon Focus, …) triggers only on champion ability damage.
- **Attacks that apply on-hit *and* spell effects:** Darius W, Vayne Q, Blitzcrank R passive, Camille Q, Garen Q, Jax W, Nasus Q, Trundle Q, Volibear Q, … (Attack_effects/Abilities).
- Rageblade's phantom hit repeats on-hit effects, not on-attack effects.
- Proc damage doesn't trigger spell effects, ability DoTs do (checked in game 16.23 and 2026-12-05): Liandry's burn triggers neither Dark Harvest nor itself again; Cassiopeia Q's and Rumble Q's DoTs trigger Liandry's and Dark Harvest.
- Health thresholds read the target's health **before the whole hit** (Dark Harvest's 50 %, checked in game 2026-12-05): a Jax W attack whose physical part alone takes the target from above to below 50 % doesn't trigger, although W's bonus part isn't proc damage; same with Lich Bane. The triggered damage lands together with the hit.
- Not every recast counts as a cast for on-cast effects: Lux E's detonation doesn't proc Sheen (measured), Garen E's recast doesn't (wiki notes).

**Simulation:** triggers `on_start`, `on_cast`, `on_attack_start` (the windup starts), `on_attack`, `on_hit`, `on_damage_taken` (also when a shield absorbs everything), `on_stack`, `on_interval` work; `on_get_hit` fires together with `on_hit`, from the side of the one hit (the attacker is its `target`); the attack triggers' source is `ba` for basic attacks and the ability's slot for an ability's attack or basic damage, so `filter: {source: [ba]}` skips Duskwave's volley; `on_damage_dealt` fires for every damage above 0, from the side of the one who dealt it, and for a pet's damage also for its owner. Every action is a cast instance; rules can be gated per cast instance (`cast_cooldown`, Conqueror's 4 s). `on_debuff_dealt` fires when a status or a DoT lands on an enemy (Electrocute). `on_cast` fires at the start of the cast time (Spellblade is granted then, and stays if the cast is cancelled). ⚠ No on-spell, on-cc, on-crit, on-death, on-heal/shield. ⚠ The trigger filter only knows slots, not damage tags (needed for spell effects and for "physical damage only" like Black Cleaver). Health thresholds read `hp_before_hit`, the health at the start of the tick, so the whole hit counts (two spells landing in the same tick count as one hit too). `counts_as_cast` per ability with a per-stage override (Lux E's recast).

## Basic attacks and attack speed
Pages: Basic_attack, Attack_speed, Attack_effects

- Attack timer = `1 / attack speed`. It has two phases: windup (attack is executed), then cooldown.
- Melee attacks hit at the end of the windup; ranged attacks launch a missile there.
- Missiles travel at their speed over the distance (the simulation assumes 100 units, `DEFAULT_DISTANCE`). Some accelerate up to a max speed (Veigar R: 500 → 4000 units/s at 4000 units/s², from CommunityDragon); the simulation models that, also from a start speed of 0. Decelerating missiles slow down to a minimum speed (Ahri Q: 2500 → 400 units/s at −3200 units/s²). The numbers come from each champion's CDragon missile objects (`Champion.missiles`), not the spell's outdated `missileSpeed`; they matched every practice-tool measurement (16.23; Lux E: ~0.9 s over 1100 units, like `LuxLightStrikeKugel`'s 1200/s, not the spell's 1300). A buff can swap the attack's missile (`Buff.attack_missile`: Jinx' rockets 2000/s instead of 2750/s). Missiles that turn around fly `Rule.returning` (Ahri Q's return). ⚠ Orbiting ones (Ahri W) not yet.
- Ranges and hitboxes (wiki Range, Unit radius): basic attacks measure edge to edge, the edge being the *gameplay radius* (most champions 65, small ones 55, big ones 80); edge range 550 = centered 680. Skillshots measure from the caster's center to the target's edge, unit-targeted spells mostly center to center. A missile hits when it touches the hitbox, and a returning missile hits from the far side. *(measured, Ahri Q against Cho'Gath)*: the missile's **center** counts, not its edge (out hit ~0.29 s, back ~0.93 s after launch at attack range); CDragon's `mLineWidth` is the half-width. Feast's stacks changed nothing measurable, although the wiki says they grow the gameplay radius. **Simulation:** ✓ `distance` is edge to edge; missiles start at the caster's center and land when their center touches the target's hitbox (decisions "Distance and hitboxes"). Ahri W's flames fire together up close, one after another at 550 range.
- Total attack speed: `base + ratio × (growth bonus + other bonus AS)`; growth uses the level formula. Most champions have ratio = base. A percent change of bonus attack speed scales all of it, growth and buffs included (Fishbones, measured: see Jinx Q's assumptions); the simulation's percent `StatModifier` does that for any additive stat. ✓
- Cap 3.003 attacks/s, floor 0.2. Some champions change the cap (Bel'Veth, Jinx' passive, Varus, Hail of Blades, Sion, Zeri, Urgot W fixed at 3.0).
- Windup: `currentWindup = baseWindup + windupModifier × (attackTime × windupPercent − baseWindup)` with `baseWindup = windupPercent / baseAS` (level 1, no bonus AS). With `windupModifier = 1` (default) this is simply `attackTime × windupPercent`.
- Cancelling: a new command during the windup cancels the attack (no damage) and resets the timer. Inside the last tick before the hit the attack can't be cancelled any more. After the hit, everything is free again (the rest of the animation is cosmetic).
- Since V25.24, casting an ability **without cast time** no longer interrupts an attack.
- Attack reset: sets the timer to 0. During a windup it cancels the current attack.
- On-attack effects fire when the windup completes (launch); on-hit effects when the attack hits. Blind, dodge (Jax E, Nilah W) and block (Shen W) prevent the hit. **Simulation:** the missile ✓, chosen at the launch (measured 16.24, Aphelios W during the windup); blind ✓, checked at the launch (the attack has no damage, so no on-hit and no on-get-hit); dodge and block ⚠ not yet.
- Cripple (attack speed reduction) stacks multiplicatively *(unverified)*.
- **Attack speed changes during the attack timer** *(measured, 4 Tristana Q tests 2026-12-07; not on the wiki pages read)*: a loss stretches the running timer to a full attack time at the new speed, counted from the attack's start; a gain only counts from the next attack. So the next attack starts at `start + max(attack time at the start, attack time now)`. Tristana level 1 (0.66 / 0.93 AS): Q pressed 16 %, 29 %, 34 % and 83 % into a slow timer never brought the next attack earlier; Q's attack speed vanishing 30–90 % into a fast timer made the next attack wait a full slow period from the last start (3 tests), vanishing after the fast timer had run out changed nothing (2 tests). Fits the older measurements too: Sylas' attack that spends his last Unshackled stack starts at 1.5 AS, the next waits for the timer at 0.7; Lich Bane's Spellblade attack speed speeds up only the empowered attack; Jinx' first Fishbones rocket after a switch comes about a full rocket period after the last Pow-Pow attack.
- **When a buff's attack speed changes** *(measured, same tests)*: the HUD's attack speed rises within 0–0.07 s of pressing Q (the buff icon and animation sometimes ~0.2 s later), but falls 0.2–0.55 s after Q's 7 s timer, after the icon and animation are gone. The attack timings fit the HUD value, not the icon. A late removal on the 0.264 s buff update fits part of it, not the 0.55 s. All measured periods are ~3.5 % shorter than 1 / attack speed (1.47 s instead of 1.52 s); probably the video clock, the tests compare measured periods.

**Simulation:** windup locks the attacker, then abilities may start at once, the next attack waits for the full timer. ✓ ✓ The timer follows the rule above (`Character._cooldown_end`; a reset or `ModifyCooldown` on `ba` sets it explicitly). ⚠ Buff attack speed ends exactly with the buff, not 0.2–0.55 s later. `on_attack` fires at the end of the windup, `on_hit` when the damage lands. ✓ Cripple multiplies. ✓ Cap 3.003 and floor 0.2 for champions and pets (`clamp_attackspeed`, formulas see the clamped value); ⚠ effects that move the cap (Hail of Blades, Jinx' passive, …) not yet. ✓ Windup uses `windup_modifier` (`Character.windup_time`; base = windup percent / base attack speed, level growth counts as bonus; Darius 0.5, default 1). Item and ability attacks (Urgot's Purge) use the same formula. ⚠ An attack reset during a windup doesn't cancel the attack (only reachable if a combo casts a reset during a windup).

## Adaptive force
Pages: Adaptive_force

- 1 adaptive force = 0.6 bonus AD or 1 AP. It goes to whichever the champion has more **bonus** of; a tie goes by the champion's adaptive type (physical/magic, listed on each champion's wiki page). Sources: the two shards, Conqueror, Gathering Storm, Absolute Focus, Waterwalking, Jack of All Trades.
- The comparison doesn't count the champion's own passive AD/AP; item passives mostly count (exceptions on the wiki page, e.g. Archangel's, Manamune, Riftmaker). Rabadon's Magical Opus counts, including the part it adds to uncounted sources: Veigar's 10 Phenomenal Evil stacks count as 3 AP through Opus.

**Simulation:** ✓ `Champion.adaptive_type`, adaptive force goes to AD or AP in `get_stat`; the comparison leaves out everything from the champion's passive and abilities. ⚠ Simplified on purpose (owner): all item passives count, and the Opus share of champion sources doesn't. Only matters when bonus AD and AP are nearly equal.

**Adaptive damage** (Dark Harvest, Summon Aery, Press the Attack, Lethal Tempo, Shield Bash, Infernal Soul): physical with more bonus AD than AP, magic with more AP; a tie (also both 0) goes by the adaptive type. The wiki says nothing about leaving sources out, so all bonus AD and AP count. Arcane Comet and Electrocute don't use it: they compare their formula's AD-ratio part with its AP-ratio part, and a tie is magic.

**Simulation:** ✓ `DamageSubType.ADAPTIVE` is resolved to physical/magic when the damage is created (`Character.resolve_damage_sub_type`, pets ask their owner), before penetration. Electrocute/Comet are entered as two rules with a condition on their formula parts.

## Critical strikes
Pages: Critical_strike

- Crit damage 200% (since V26.01; 175% before). Bonus crit damage stacks additively (Infinity Edge +30%). Some champions differ: Ashe's crits deal no extra damage (CDragon `critDamageMultiplier` 1.0), her passive adds `crit chance × (1 + bonus crit damage)` to every attack instead, crits included, and her crits stay at 100 % with Infinity Edge too (practice tool, 2026-11-25: 139 AD, 25 % crit chance, 184 normal / 185 crit); Jhin, Yasuo and Yone deal reduced crit damage through their passives.
- Crit chance stacks additively, max 100%.
- Crits are pseudo-random, not independent rolls (wiki "Algorithm"): an attack crits with `min(luck_modifier × streak, cap)`, where `streak` counts the attacks without a crit **against the same target** (capped at 5) and `cap = 1 − 0.2 × (1 − chance)` (20 % of the missing chance always applies). Riot defines the luck modifier every 0.5 % of crit chance; the wiki doesn't list the table, only that 63 % chance gives 0.5. Expected value per attack: `1 + chance × (critMultiplier − 1)`.
- Some abilities always crit (Ashe Q, Jhin 4th shot, …), some never (Fiora's first passive attack, …). Ability damage that scales with crit chance is not a crit.
- Some ability bonuses crit with their own factor although the wiki says they can't: Garen Q's bonus deals ×(1 + 0.29 / crit_damage) on a crit (measured, 9 hits: ×1.146 without, ×1.126 with Infinity Edge). ✓ The formula variable `crit` (1/0 by the attack's crit choice, else the crit chance) covers such factors.

**Simulation:** ✓ `Action.crit` picks a crit per attack (True/False); without a choice the expected value is used. Only damage with `can_crit` crits (the attack itself, Darius W's bonus; not Vayne Q's bonus, not on-hit damage). ✓ The UI shows the odds of the picked number of crits (decisions "Crits"; Riot's luck table is estimated, the streak starts fresh). ✓ Crit damage is a stat (`Stat.CRIT_DAMAGE`): the champion's base from CDragon (`crit_damage`, default 2.0) plus bonus from items and buffs. ✓ A base of 1.0 (Ashe) means crits deal no extra damage, even with bonus crit damage; formulas still see the bonus (her passive).

## Ability haste and cooldowns
Pages: Haste (redirect from Ability_haste)

- Cooldown: `base × 100 / (100 + haste)`. Haste stacks additively, cap 500.
- Separate ultimate haste and summoner spell haste exist.
- Haste does not shorten static cooldowns (e.g. item passives) unless stated.
- A cooldown is fixed when it starts: haste gained or lost later doesn't change a running cooldown. A cooldown that starts when a buff ends (Vayne Q) uses the haste at that moment.

**Simulation:** `_cooldown_ticks` uses the formula, plus our per-slot reduction stats. ✓ ⚠ No cap, no ultimate haste.

## Healing, vamp and Grievous Wounds
Pages: Healing, Heal_and_shield_power, Life_steal, Vamp (Omnivamp), Grievous_Wounds

- Healing can't exceed max HP. Max HP gains are not healing.
- Max HP changes (Health): a higher maximum raises current HP by the same amount; a lower one doesn't change current HP unless it is above the new maximum, then it is capped.
- Heal and shield power: additive with itself, multiplicative with other heal modifiers. Affects self/outgoing heals, shields and drain; **not** life steal, omnivamp or incoming heals.
- Life steal: % of post-mitigation damage of basic damage (and anything tagged "applies life steal", on-hit item damage). Omnivamp: % of all post-mitigation damage; 33% effectiveness for area/pet/persistent damage against minions and monsters. Neither benefits from heal power.
- Drain (damage-based heals like Vladimir Q/E): benefits from heal power; pre-mitigation drains are calculated before damage modifiers.
- Grievous Wounds: −40% healing and HP regen received, does not stack. Affects all heals including life steal and omnivamp; does **not** affect shields.
- Grievous Wounds from being hit (Thornmail) lands before the attack's life steal, so the triggering attack already heals less (wiki, owner-confirmed). Keep this order when life steal is built.
- Open in the wiki: whether vamp counts damage absorbed by shields.

**Simulation:** heals are capped by missing HP in `_apply_heals`. ✓ `follow_max_hp` follows max HP changes (on buff changes and clock moves). ✓ The dead (HP ≤ 0, kept for the overkill) get no heals, regeneration or max-HP gains; formulas see their current HP as 0, and negative damage or heal amounts count as 0. ✓ Grievous Wounds is a status whose strength is the reduction; the strongest counts, it reduces heals and health regeneration (heal results keep the unreduced value in `raw`). ✓ ⚠ No heal power. ✓ Life steal heals from basic and on-hit damage after the tick's damage (origin `vamp / life steal`). ✓ Omnivamp heals from all damage except Ignite/Smite (summoner spells), origin `vamp / omnivamp`. ⚠ The 33 % omnivamp against minions and monsters for area/pet/persistent damage comes with minions. `vamp` on a damage action is a per-rule vamp.

## Resources and regeneration
Pages: Health_regeneration, Mana, Mana_regeneration, Energy, Ability_resource, Grievous_Wounds

- Health and mana regenerate in 0.5 s intervals (the Damage_over_time page: every 16 engine loops = 0.528 s, which is `to_ticks(0.5)`). Disabled while the value equals the maximum. The wiki shows the stat "per 5 seconds"; we store it per second like Riot's data, and each interval restores half of it (energy: "5 energy per 0.5 seconds").
- Base regen grows per level like the other growing stats. Flat and "% base regen" bonuses are additive, 1:1: regen = base × (1 + % base) + flat. Multiplicative regen modifiers stack additively with each other.
- Some mana sources depend on missing or maximum mana (Meditation, Crest of Insight, Howling Abyss).
- Energy: 200 maximum (Shen 400, Akali up to 300), doesn't grow; 50 per 5 s; only Crest of Insight raises it. Restored by abilities (Lee Sin, Shen, Zed, Akali, Kennen, Ambessa) and Presence of Mind.
- Only mana and energy are real casting costs. Fury, Rage, Heat, Flow, Grit, Ferocity, Blood Well, Crimson Rush and the like are empowerment or consumable stacks (buffs with stacks in our model).
- Regen counts as healing only for healing modifiers: Grievous Wounds reduces it by 40%; heal and shield power, Revitalize etc. don't affect it.
- No explicit in-combat/out-of-combat timer for regen; some sustain only works out of combat (Garen, Warmog's).

**Simulation:** `Character.regenerate` catches up every 16 ticks when the clock moves (`Simulation._set_clock`), counted from tick 0, so regeneration never keeps the simulation alive. Health, mana and energy (max from the champion's mana fields) start full. Results of type `Regen` with a `resource`. ✓ ⚠ No in-/out-of-combat, no level-up mana restore, no missing/max-mana regen sources.

## Shields
Pages: Shield, Spell_shield

- A shield absorbs damage **after** resistances.
- Several shields: the one that **expires soonest** absorbs first (exceptions: Camille's Adaptive Defenses and Morgana's Black Shield go first).
- Types: normal (all damage), magic-only, physical-only.
- Heal and shield power increases shields; Grievous Wounds doesn't reduce them.
- Some effects destroy shields before dealing damage (Blitzcrank R, Rell, executes).
- A spell shield is not a damage shield: it blocks a hostile ability (all instances within 0.1 s), but secondary effects (stacks, refunds) still happen. It takes priority over normal shields.

Spell shields in detail (Spell_shield): they block what a hostile ability does **to the target** (damage, CC, debuffs); effects on the caster still happen (Camille, Ezreal CDR, Pyke refund, Yasuo stacks). All instances of one cast within 0.1 s (estimated) are blocked, but since 7.19 not several abilities at once. Not blockable: runes and summoner spells (except Arcane Comet, Unleashed/Primal Smite), basic attacks, persistent damage (DoTs) and debuffs already applied (Zed R, Malzahar E). Neither are persistent area effects (wiki; measured 16.24, Lux E: the zone slows through the shield, only its detonation is blocked and breaks it). Blockable: champion abilities, pets, item actives (Tiamat/Hydras, Gunblade, Rocketbelt, Stridebreaker, Randuin's). Delayed follow-ups are blocked even after the first part landed (Zilean bomb, Brand Ablaze, Fizz R, Tristana E). A missile that hits again on its way back is blocked only on the first pass, the return hits (measured 16.24, Ahri Q; wiki: Sivir Q too). A blocked hit doesn't count for "reduced beyond the first": after a blocked flame Ahri W's next one deals the full damage (measured 16.24). Empowered attacks are case by case. Ability spell shields go before item ones; several break together unless the ability applies CC. DoT damage doesn't break a spell shield but still counts as damage taken (checked in game 16.23, owner): Rumble Q leaves Banshee's Veil up, Liandry's burn restarts its recharge.

**Simulation:** `_use_shields` absorbs post-mitigation damage; `_apply_shields` keeps the shields sorted by expiry, so the one that expires first absorbs first. ✓ A shield can add onto the active one from the same slot and actor and refresh its duration (`Shield.stack`: Lux W's return), with a cap on the total (`Shield.max`: Severum's overheal). ✓ Spell shields: a buff with `spell_shield`. `Simulation._blocked_by_spell_shield` drops each action of a blockable rule that hits the shielded enemy (the owner's own actions run), breaks the shield, fires `on_spell_shield_block` and blocks the same cast instance for 0.1 s; a rule with `cancelled_by_block` drops out for the rest of that cast (Sylas E2: no pull, no knock-up). Since nothing lands, no on-hit/on-damage triggers fire, so it goes before damage shields by construction. ✓ ⚠ No shield types (every shield absorbs everything), no Adaptive Defenses/Black Shield priority; several spell shields: the one ending first breaks, alone; Darius W's whole attack isn't blocked (only rules of W are).

## Crowd control and tenacity
Pages: Crowd_control, Types_of_Crowd_Control, Tenacity

| CC | Move | Attack | Cast | Tenacity |
|---|---|---|---|---|
| Airborne (knock-up/back/pull) | no | no | no | no |
| Stun, Suspension | no | no | no | yes |
| Suppression | no | no | no | no |
| Stasis | no | no | no | no |
| Sleep (breaks on damage) | no | no | no | yes |
| Root | no | yes | partly (no dashes) | yes |
| Silence | yes | yes | no | yes |
| Polymorph | slowed | no | no | yes |
| Disarm | yes | no | yes | yes |
| Taunt / Berserk / Charm / Flee | forced | forced/no | no | yes |
| Blind | yes | misses | yes | yes |
| Cripple | yes | slower | yes | yes |
| Slow | slower | yes | yes | yes |
| Ground | partly | yes | partly | yes |
| Nearsight, Drowsy | – | – | – | no |
| Kinematics | partly | yes | yes | no (always bound to an area) |

- **Interrupts** (wiki Crowd_control and Channel; measured 16.23 by the owner: Alistar Q against Karthus' attack and R, against Lux Q and R; Soraka E against Lux Q; Tristana W):
  - A **cast time goes through** every CC, and so does what follows it: Tristana W stunned during its cast still jumps, and the stun's rest runs after the landing.
  - An **attack's windup** is cancelled by every CC that blocks attacks (airborne, stun, suspension, suppression, stasis, sleep, polymorph, disarm, charm, flee); the attack starts over after the CC. Uncancellable windups (Kalista's attacks, Jhin's 4th shot, Camille Q, Jax W; Kalista's own Rend still cancels hers) only break on polymorph.
  - A **channel** breaks on airborne, stun, suspension, suppression, stasis, sleep, silence, polymorph and the forced actions; root and ground only break movement channels. An enemy's interrupt usually refunds nothing. A charge (Vladimir E) is released at the interrupt with the charge so far (owner).
  - A **dash under way** is stopped by airborne (and knockdowns); root and polymorph stop only a listed few (Akshan E, Camille W, Kalista's hop, Yasuo E, …).
- Stasis from Zhonya's starts the moment it is activated and makes the bearer invulnerable: debuffs already on it keep running their duration but deal no damage (checked in game 16.23). The wiki page Invulnerability is still to read.
- Tenacity: `duration × (1 − T)`, minimum 0.3 s, fixed at application. Stacking in three groups: multiplicative inside a group, additive across groups, capped at 100%.
  - A: items/runes (Mercury's, Sterak's, Wit's End, …, Chemtech Blight)
  - B: Cleanse, Milio, mode adjustments (ARAM)
  - C: Garen passive, Brittle (−30%)

**Simulation:** `check_action_delay` blocks by CC (stasis and every other status until its latest end); expired statuses stay in `status_effects` and every check filters by `end > tick`; `_apply_tenacity` keeps the 0.3 s minimum. ✓ Tenacity comes from items and buffs (Cleanse) and stacks as one multiplicative product (`MULTIPLICATIVE_STATS`); `get_stat(TENACITY_P)` is the tenacity itself. ⚠ No stacking groups yet. Root and Ground delay dash stages (and count for tenacity); a dash under way goes on unless airborne lands. Interrupts of windups, channels and dashes: "Cast time and channels". Charm, Flee and Polymorph block attacks and casts (the forced walk doesn't matter without positions); taunt and berserk only block casts, since the forced attack hits the 1v1 target anyway. Silence, polymorph and the forced actions block only the mobility summoner spells (Flash, Teleport, Mark's dash, Hexflash), so the simulation lets every summoner through. ⚠ Root doesn't interrupt the few dashes the wiki lists (Akshan E, Camille W, …). ⚠ Stasis is `Stasis` + `Untargetable`, not invulnerable, so an Ignite or bleed already on the bearer still deals damage.

**Summoner spells during CC** (wiki, Summoner spell and Crowd control): only stasis and suppression disable all of them; other cast-inhibiting CC disables only the movement ones (Flash, Teleport, Hexflash, Mark). **Simulation:** a stun, airborne, sleep or suspension holds up every summoner spell without the ability flag `usable_during_cc`. Heal, Barrier, Exhaust, Ignite and Cleanse also work during cast times and attack windups, which go on (measured 16.24 with Lux R; stage flag `usable_during_casts`).

**Cleanse** (wiki): removes all disables except airborne, nearsight, suppression and stasis, plus summoner spell debuffs (Ignite's damage, Exhaust); Ignite's Grievous Wounds stays (Cleanse and Ignite notes; the owner remembers it differently, not testable in the practice tool). Usable during CC except suppression and stasis. 75% tenacity for 3 s, 240 s cooldown. **Simulation:** action `Cleanse(target, statuses, buff_tags)` with the lists in the fixture, buff `tags`, ability flag `usable_during_cc`. ✓

## Movement speed and slows
Pages: Movement_speed

- `(base + flat) × (1 + Σ additive %) × Π(1 + multiplicative %) × (1 − strongest slow)`, then soft caps:
  - 415–490: `R × 0.8 + 83`; above 490: `R × 0.5 + 230`
  - below 220: `110 + R × 0.5`; below 0: `110 + R × 0.01`
- Only the **strongest** slow counts. Slow resist reduces each slow: `slow × (1 − resist)`.

**Simulation:** `Character._get_movespeed`: (base + flat) × (1 + additive %) × (1 − strongest slow), then `soft_cap_movespeed`. ✓ ⚠ No multiplicative bonuses, no slow resist.

## Damage over time
Pages: Damage_over_time (no patch stated, edited 2026-10)

- Common intervals: 1 s, 0.5 s, 0.25 s, rarely 0.125 s. The engine runs every ~0.033 s (like our `TICK_SECONDS`).
- **First tick:** some DoTs tick immediately on application, others only after the first interval. Defined per effect.
- Most DoT debuffs can be refreshed; whether they stack is per effect (Darius and Briar bleed up to 5, Skarner up to 3, Brand explodes at 3).
- Persistent (engine: Periodic) damage is "generally restrictive" for triggers and does not break sleep.
- Tether DoTs end when the tether breaks; area DoTs when the target leaves the area (some linger briefly).
- Buffs/debuffs are internally updated every 8 engine loops (0.264 s); health regen every 16 loops (0.528 s).
- **DoT ticks lie on the exact interval grid and land on the next buff update** *(measured 2026-12-07, owner)*: the ticks are scheduled at `first application + k × interval` (a refresh keeps the grid), and each waits for the next 0.264 s update. So the gaps are mostly the interval rounded up to updates, now and then one update shorter, and they average the nominal interval. Darius' bleed (1.25 s; hits 9.767, 14.817, 19.217): ticks 11.250, 12.550, 13.883, 14.950, 16.283, 17.617, 18.983, 20.033, 21.367, 22.700, 23.767 and the end tick 24.233 (= last hit + 5 s): gaps 1.30–1.37 (5 updates) and every third or fourth 1.05–1.07 (4 updates), 1.2517 s on average; each tick 0.18–0.47 s after its grid point (one update's spread plus a constant ~0.18 s). A grid from the last refresh doesn't fit (20.033 would come before it). **Ignite** (1 s): cast animation 9.300, ticks 9.433, 10.500, 11.567, 12.633, 13.433 (gaps 4, 4, 4, 3 updates), 1.0 s on average, no tick at the end. **Liandry's Torment** (0.5 s, 3 single-ability tests): 6 ticks, the first ~0.2 s after the hit, the last ~2.7 s after it (2.5 s for 5 gaps); with Rumble Q refreshing it every 0.267 s it keeps its rhythm and ends ~2.7 s after the last refresh, and one gap of only 0.267 s is the update catching up. The old reading "Ignite every 1.056 s, Liandry's every 0.528 s" (intervals rounded up) was the common gap, not the average.
- **Stack losses wait for a buff update too** *(measured from an older video, Jinx' Rev'd up, 2.5 s, stacks expire one by one)*: after the last refresh at 6.567 the stacks fell at 9.233, 11.917 and 14.583. Each step counts from the previous loss, which lies on an update, so every step after the first is 10 updates = 2.64 s (measured 2.67–2.68). The HUD's attack speed fell 0.27–0.35 s after each stack, like the HUD delay in "Basic attacks and attack speed". **Simulation:** `Buff.stack_decay`, steps rounded up to whole buff updates (`BUFF_UPDATE_TICKS`); the first loss comes at the nominal end.
- **Ability intervals** land on whole server ticks counted from the previous tick (Garen E, measured: 8 spins over 3 s = 0.375 s apart came 0.400 s = 12 ticks apart, very even; 9 spins = 0.333 s came ~0.356 s apart). The first spin comes on the cast, the last one interval before the end. Ability DoT debuffs don't: Darius' bleed follows the buff update grid above, so Garen E's spins (the ability's own timer on Garen) are the exception, not the rule.
- Ability DoTs trigger spell effects despite the Periodic tag (see "Triggers").
- So DoTs differ in both ends: Darius' bleed has no tick on application but one at the end, Ignite the other way round.
- Not on the page: final tick at expiry, snapshot vs. live stats, rhythm on refresh. Our rules (tick at expiry, keep the rhythm) come from the user's game knowledge; keeping the rhythm on refresh is measured for Liandry's.

**Simulation:** DoTs are buffs with `interval` and `on_interval` rules. The rhythm comes from the first stack, a refresh keeps it, the buff ticks once more at its end, damage is computed live at each tick. `tick_on_apply` and `tick_on_end` choose the two ends per buff. ✓ The ticks lie on the exact grid (`Simulation._next_interval`: `start + to_ticks(k * interval)`), so the nominal interval is right and the averages match. ⚠ The wait for the next buff update (0–0.264 s per tick) isn't modelled: its phase depends on the game clock (same for Ignite's first tick 0–0.264 s after the cast and Liandry's ~0.2 s). Where a regular tick lands on the end, the rule skips it with `elapsed < Duration` (Ignite, Liandry's).

## Cast time and channels
Pages: Cast_time, Channel (both marked partly outdated)

- Cast time is a lockout: no moving, no attacks, no other abilities or item actives (a few exceptions, Flash usually allowed; Lux E's detonation works during Q's and R's cast and during an attack's windup without cancelling it, measured 16.24). Most are 0.25 s, the range is 0.1–1.25 s.
- **It cannot be interrupted**, except by death. What happens after it happens regardless of the caster's state. Confirmed in 16.23 (owner): Lux Q and R go through Alistar Q's knock-up and Soraka E's silence.
- **Cooldown and cost start after the cast time** by default. Exceptions start at cast start (wiki list: Jinx W, K'Sante Q, Kayle R, Kindred R, Senna Q, Syndra R, Thresh Q, Veigar W, Viego, Yasuo Q, Yone Q/W, Yunara, Zeri Q). Darius R is not on that list, although its ability page says "starts on cast"; the ability page wins. The ability templates name it in `cdstart` (16.23.1: 134 `on-cast`, 116 `post-effect`, the rest free text): with recasts it starts on the first cast (Riven Q, Lee Sin), restarts on every recast (Aatrox Q, Udyr, Sylas R) or starts after the last recast or when the window runs out (Akali R, Yone E, Vex R); some restart on an effect (Shyvana Q, Skarner Q: each empowered attack).
- The effect lands at the end of the cast time, except a list of abilities whose effect comes earlier (Akali Q at 3/4 of the cast, Jhin R shots at 0.2 s, Gwen Q/E, Xin Zhao R, …). Lux W too (measured): the first shield comes at the cast start, but the cooldown starts after the 0.25 s cast. The mana is paid at the end of the cast time like everywhere else (owner, several abilities checked).
- **The cast time in CommunityDragon's spell record** (decisions "CDragon timing fields"): a spell with the InstantCast flag (`flags` bit `0x4`) locks nothing itself; where its ability still locks, the server script casts a second spell that holds the lock (Lux R: `LuxRMis` 1.0, Jinx W: `JinxWMissile` 0.6), which only the wiki or a measurement can name. Otherwise `mCastTime` if set, else `spellCastTime` (default 0.5, left out of the files); this is the cast bar, i.e. the lock. The effect usually lands at its end, but a script can fire it earlier (Riven W at once, Maokai Q at 0.3 of 0.375). `castFrame` is an animation frame, not the lock: Zhonya's (25), Exhaust and Heal (10) act instantly (checked in game; Exhaust's debuff icons appear in the frame the animation starts), and all three are InstantCast.
- Some cast times scale with attack speed or windup (Jinx W, Kai'Sa W, Yasuo/Yone Q, Zeri Q, Smolder Q, …); some can be done while moving (Kayle, Samira R, Swain R, …).
- Channels are different: the caster is occupied, the channel can be interrupted by stun, airborne, silence, suppression and so on (or by the caster's own action, e.g. Katarina R), interruption usually doesn't refund the cooldown (Alistar Q breaks Karthus R, measured). Cooldown start for channels is not stated. CommunityDragon's `mChannelDuration` holds the channel time per rank, but also charge times (Vladimir E 1.0), so it isn't loaded.

**After the cast time nothing locks** *(measured 16.24, Lux)*: a spell pressed during the cast is queued and starts 0–1 frame after the cast's end (Q → E, R → Q, three runs each). Attacks aren't queued: one click during the cast doesn't bring the attack at once, so a measured attack after a cast contains the player's clicking. Spamming the click, Lux' attack came on average 0.04 (R) and 0.09 s (W) later than a plain attack takes. So a gap of up to 0.1–0.2 s before an attack is no lock; measure a suspected lock with a queued spell.

An attack speed buff given at the end of a cast doesn't speed up the attack started right after it *(measured 16.24, Sylas Q and R; other champions not checked)*: the windup is the one without the buff, while the buff's damage already counts. The stats panel shows the bonus 0.08–0.22 s after the cast.

**Animation locks:** the wiki's cast time is the lock for most abilities. Some abilities lock longer than their cast time unless the animation is canceled (Riven's Q with a move command), and the wiki has no numbers for that; CommunityDragon's `spellTotalTime` looks like a default value. Riven's Q has measured locks without a cancel (16.24: 0.462 s after Q1/Q2, 0.297 s after Q3's hit); move cancels showed no measurable gain by hand, so there is no cancel input (docs/reference-review.md, later decisions).

**Measuring protocol** (for every timing measurement): Practice Tool, recorded at 60 fps (or a replay in slow motion), stepped frame by frame. Note the frame the cast animation starts and the frame the effect shows (damage number, debuff icon, missile leaving the hand); the difference is the time. The cast bar (shown for many abilities) disappears at the end of the lock, which is what CommunityDragon's record holds; note it too, since the effect can come earlier. ±1 frame ≈ 0.017 s, finer than a server tick (0.033 s), and the game lands an effect on the first tick at or after its time, so 0.25 s shows as 0.264 s. A target dummy close by keeps travel time out unless travel is what is measured.

**Measured cast timings** (16.23, times from the cast start). The `CDragon` column says which field held the measured value; InstantCast means the slot spell itself has no lock.

| Ability | Measured | Wiki | CDragon |
|---|---|---|---|
| Lux R | damage after 1.0 s | 1.0 ✓ | InstantCast; `LuxRMis` `spellCastTime` 1.0 ✓ |
| Lux W | shield at 0, cooldown after 0.25 | cast time note ✓ | `spellCastTime` 0.25 ✓ |
| Aphelios Calibrum Q | missile out after 0.367 s | 0.4 ✗ | `mCastTime` 0.35 ✓ |
| Aphelios Gravitum Q | root and damage after 0.267 s | 0.3 ✗ | `mCastTime` 0.25 ✓ |
| Jinx W | 0.60 / 0.53 / 0.42 s at 0 / 106 / 256 % bonus AS | "0.6 to 0.4" ✓ | InstantCast; `JinxWMissile` `mCastTime` 0.6 ✓ (scaling scripted) |
| Ahri W | flames leave after 0.55 s = `mCastTime` 0.25 + `InitialDelay`, no lock | no cast time ✓ | InstantCast ✓; its `mCastTime` 0.25 delays the effect |
| Sylas Q | chain hit after 0.4 s (end of the cast), also at about maximum range | 0.4 ✓ | `mCastTime` 0.4 ✓ |
| Sylas W | damage after 0.2 s at max range (dash ~2000/s); Q queued during the dash starts 0.12–0.13 s after the damage, at any distance: a real lock | | InstantCast ✓ (dash) |
| Sylas E2 | chains fly after 0.25 s; pull ~0.033 s after the chain hit; knock-up 0.300 / 0.384 s after the hit at ~490 / ~680 range, as distance / 1800 gives (an older run had 0.57 s at ~800) | 0.25 ✓ | `spellCastTime` 0.25 ✓ |
| Aphelios R | cast bar gone 0.500, damage 0.517 at ~100 range | 0.6 ✗ | `mCastTime` 0.5 ✓ |
| Ornn Q | cast bar gone 0.317, damage 0.367 (the fissure starts at the end of the bar) | 0.25 ✗ | `mCastTime` 0.3 ✓ |
| Maokai Q | inner area (knock-back) hit after 0.300, cast bar gone 0.383, outer ring 0.500 | 0.3 ✓ (inner hit) | `spellCastTime` 0.375 ✓ (lock) |
| Riven W | stun and damage in the first frame, cast bar gone 0.284 | 0.25 (lock) | `mCastTime` 0.2667 ✓ (lock) |
| Jarvan IV Q | hit after 0.400 (the last tick of the cast), cast bar gone 0.416 | 0.4 ✓ | `spellCastTime` 0.25 ✗ |
| Jinx E | thrown while running, chompers leave in the first frame, land 0.4 s later | none ✓ | InstantCast ✓ (`mCastTime` 0.25 is no delay) |
| Zhonya's, Exhaust, Heal | instant | | InstantCast ✓ (`castFrame` 25 / 10 is animation) |

**Simulation:** `cast_time` is a formula (so attack-speed scaling works) and locks the caster until the rules land. ✓ `cooldown_starts_on_cast` covers the exception list. ✓ `Stage.cast_time` for recasts, `cooldown_from` (first/each/last) for recast cooldowns. ✓ ⚠ A cooldown restart by an effect (Shyvana Q) has no action yet. ✓ Effects before the end of the cast time: a stage rule with `from_cast_start` counts its `delay` from the cast start; the lock, cooldown and cost still follow `cast_time`. ✓ The cast locks only its caster: the enemy acts meanwhile (one lane per champion, decisions "Timeline"). ✓ CC during a cast doesn't interrupt it (measured). ✓ Interrupts (see "Crowd control"): a CC landing during an attack's windup cancels it (no hit, no on-attack rules, the attack timer resets) and the combo's attack starts over after the CC, also as the last action; a buff's `uncancellable_windup` leaves only polymorph. `Stage.channel` (duration, `release`, `exceptions`) locks the caster after the cast time; a breaking CC landing during the channel cancels the cast's pending rules and runs `on_channel_interrupt`, a release runs the `on_channel_end` rules at once with `channeled` so far; a cooldown counted from the channel's end starts at the break, the cost was paid at its start. Airborne during a dash takes the `DashEnd` out of the queue. ⚠ Only a CC landing during the windup, channel or dash counts, not one still running from before (a stun from the cast time doesn't break the channel that follows; unmeasured). ⚠ The caster can't end a channel early (Katarina R by moving). ⚠ An ability's `Attack` action isn't cancelled. ⚠ Root/polymorph don't stop the listed dashes, root/ground don't break movement channels, and a stage can't both channel and dash (Fiddlesticks R).

## Unit kinds
Pages: Unit, Monster, Pets

- Structures (turret, inhibitor, nexus), champions, minions (lane minions: melee, caster, siege, super), monsters (neutral), wards, summons (pets and champion-made terrain), jungle plants.
- Monster sizes: small (Raptor, Murk Wolf, Mini Krug, Voidmite), medium (Krug), large (Ancient Krug, Blue Sentinel, Crimson Raptor, Greater Murk Wolf, Gromp, Red Brambleback, Rift Scuttler), epic (the drakes, Elder Dragon, Baron Nashor, Rift Herald, Voidgrubs; Atakhan per the Unit page). "Epic monsters are also considered to be Large."
- Clones (Shaco, LeBlanc, Yasuo/Ekko afterimages, Kayn's shadow) count as champions. Whether "against minions" effects hit pets the pages don't say *(unverified)*.

**Simulation:** every unit has a `UnitKind`; formulas and conditions read it as nested 0/1 flags (`is_monster` covers large and epic). ⚠ Only champions and pets exist; other targets are post-V1 (ROADMAP "Other targets").

## Target dummy (Practice Tool)
Page: Practice Tool (section "Dummy"; there is no page of its own)

- "It stands in as a champion for all intents and purposes." 1000 health, 0 armor, 0 magic resist, 0.66 attack speed, 175 attack range, 370 movement speed, gameplay radius 65. No level control (the wiki doesn't confirm level 1) *(unverified)*.
- Only an enemy dummy's maximum health and resistances can be changed: "Add 100 Max HP" grants 100 **bonus** health, "Add 10 Resistances" 10 **bonus** armor and magic resist at once. It can get items in the Practice Tool too (owner).
- It can't die (like Undying Rage): its health stays ≥ 1 and one hit deals at most its maximum health − 1. Urgot's R and Aspect of the Dragon are exceptions. After 3 s without damage its damage counter resets and its health is restored to full. It is immune to Grievous Wounds; Sundered Sky's Lightshield Strike doesn't work on it (bug).
- The page says it grows with bonus health (up to 130 radius at 10 000 health); the owner doesn't see it grow in game, so the simulation keeps 65.

**Simulation** (`simulation/target_dummy.py`): `Setup.dummy` instead of a champion: the numbers above at level 1, no regeneration, the bonuses as stats on its passive (so they count as bonus stats), items allowed, no actions (`ComboError`). Its health stops at 1 while every hit counts in full. ⚠ Not built: the 3 s reset (combos with long pauses differ in effects that read missing health) and the per-hit cap at max health − 1. To measure, give it enough health never to reach 1.

## Summoned units (pets)
Pages: Champion_summoned_units (wiki marks it outdated, last updated V14.22)

- Kinds: clones (Shaco, LeBlanc, Wukong, Neeko: inherit item stats and passives, their attacks are not ability damage), minions (Tibbers, Yorick ghouls, Zyra plants, Heimerdinger turrets, Malzahar voidlings, …; own stats, sometimes scaling with the owner), traps (Teemo, Caitlyn, Jhin, Nidalee, Shaco boxes; ability damage), structures/terrain (Anivia W, Azir sun disc), and "markers" (Zed shadows, Syndra spheres, Azir soldiers) that are not real units.
- Damage is credited to the owner. Tibbers' aura and Heimerdinger's turrets deal ability damage. Tibbers also triggers Scorchclaw's burn (measured 16.24). Control: commanded (Tibbers, Daisy, clones), autonomous (most minions), uncontrollable (Fiddlesticks effigy, Lissandra R clones).
- Some pet attacks apply life steal (Tibbers, Daisy, Voidlings — the wiki marks this unexpected).
- Most pets don't crit (Yorick's ghouls and Maiden deal the same damage at 0 % and 60 % crit chance, owner 2026-12-07); Aphelios' Sentry does (checked in game 2026-12-04). A pet's displayed attack speed isn't necessarily its real one (the Sentry's 0.64 vs. its measured shot gaps).

**Simulation:** autonomous minions ✓ (own actor `blue.<pet>`, attacks the owner's enemy until it expires, uses the owner's penetration — confirmed for Tibbers). ✓ A pet attack with `can_crit` crits with the owner's crit chance and damage; `first_attack_delay` delays its first attack. ✓ `windup_max` caps a pet's windup in seconds (Tibbers: 40 % of the attack time, at most 0.4 s, measured). ✓ `ResetAttack` in a pet's own buff starts its next attack at once if a timer runs (Tibbers' enrage on a stun, measured); a reset during its windup still lets the pending hit land (like the champions' gap "attack reset cancelling a windup"). ⚠ Pets can't be attacked or die yet; no commands (recast/move); no clones; pet life steal not modelled. Damage results carry the pet's id; crediting it to the owner is the frontend's job (team = first part of the id).

## Still to read
From the wiki's 133 "Gameplay elements" pages, these look relevant later:

- **Named item effect**: unique item passives don't stack (two of the same item, shared names). Needed before items.
- **Attack effects** (parent page) and **On-action effects/Abilities Grouped by Consistency With On-Cast Effects**: which on-cast effects fire at the start and which at the end of the cast time.
- **Untargetability**: what still lands (Invulnerability: read, see "Damage and mitigation").
- **Blink**, **Projectile**: action timing. (Dash: read; see the dash entry in docs/ability-system.md.)
- **Stack**, **Stacking**, **Aura**, **Tether**: buff shapes we may not cover yet.
- **Takedown**, **Kill**: execute and reset mechanics (2v2).
- **Ability resource**, **Energy**, **Manaless**: costs (mana is not simulated yet).
