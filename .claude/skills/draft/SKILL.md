---
name: draft
description: Draft the hand-made rules (stages, rules, buffs, stats, inputs, pets) of one Liandrys2 champion, item, rune or summoner spell from its loaded data and save them unvalidated through the admin PUT, for a human to review in the editor. Use when the user runs /draft <type> <name>.
argument-hint: <champion|item|rune|summonerspell> <name>
---

# Draft an object for the editor

You turn one object's loaded data (named values, tooltip, wiki texts) into the ability format and save it as a **draft**. A human reviews it in the admin editor; only a human sets `validated`. One object per chat.

Arguments: `$ARGUMENTS` (type, then name as the lists show it, e.g. `item "Liandry's Torment"`).

## Ground rules

1. **Structure only, numbers come from the data.** Formulas reference the named values: bare inside their own container (`TotalDamage`), another slot's with its prefix (`q.TumbleCDReduction`, `passive.X`), an item's shared values bare in its active and passives. The loader keeps them current every patch; a number you type goes stale silently.
   - A number with no named value (a wiki-only value, a CDragon cast time) may be written as a literal, but **every literal gets an `assumptions` line with its source** (`"0.25 s lock: CDragon cast_time (spellCastTime)"`). `put` lists the literals it finds; 0, 1, 100 and 0.01 (unit factors) don't count.
   - Scalings stay stat variables (`0.6 * bonus_ad`), never precomputed numbers (Sylas/Viego remap them).
2. **Never set `validated`, never overwrite validated work.** `put` sets every touched container to unvalidated and refuses validated ones. Don't pass `--force` unless the user asks.
3. **Only hand-made fields.** The PUT ignores loader-owned fields anyway (`values`, `tooltip`, item `stats`, base stats). Change a scalar like `cost`, `cooldown` or `cast_time` only when the loader's default is wrong for this object, and say why.
4. **Mechanics from the live wiki texts** in the brief (the notes matter most), then the tooltip. General rules (mitigation, crits, shields, CC, DoTs, tags) are in `docs/league-mechanics.md`: read the section you need, not the whole file. Where the texts leave a mechanic open, take the simplest reading and write it into `assumptions`. Never invent game behaviour silently.
5. **Don't bend the format.** If part of an object needs something the format lacks (a missing trigger, a `Custom` function that doesn't exist, a setup hook, 2v2, takedowns, positions, monsters/minions/structures), leave that part out and write an `assumptions` line `"Not entered: <what> (needs <what>)"`. An ability that can't be entered at all keeps no `stages`, so the simulation says "not entered" honestly instead of computing something wrong. Clauses that only matter against monsters, minions or structures are skipped without a line.
6. **No code or doc changes in a draft session, except recording gaps in `ROADMAP.md`.** Format gaps go into the final report and may be written into the roadmap's open list of found gaps (today Phase 4 "Format gaps found so far"): one line per object, with the measurement if there is one, and a reference instead of a copy where the gap is already listed. Fixing them is a separate step.

## Workflow

All commands run from the repo root with the backend venv's Python (standard library only, talks to the admin API on :5001, which `docker compose up` provides):

```bash
PY=backend/.venv/Scripts/python; D=.claude/skills/draft/draft.py
$PY $D format champion             # every field, enum value and action of the type, from the editor schema
$PY $D brief champion Garen        # what to draft: per container the fields, named values, tooltip, wiki texts, CDragon facts
$PY $D brief champion Garen q      # one container only
$PY $D show champion Darius q      # stored hand-made JSON of a field: use validated objects as examples
$PY $D put champion Garen <file>   # merge the draft file in, PUT it, report errors, warnings and literals
```

1. **Read the format:** `docs/ability-system.md` (meaning of containers, rules, buffs, triggers, formulas; skip the "Runtime" section unless timing matters) and `format <type>` (exact names). The allowed formula syntax is in ability-system.md "Formulas" (no `**`; `by_rank`/`by_level`, `min`, `max`, `floor`, `a if c else b`).
2. **Read the object:** `brief <type> <name>`. For a big champion, one container at a time is fine.
3. **Look at one or two similar validated objects** with `show`, only for the pattern you need. Validated: champions Annie (pets, shields, counters), Darius (DoT, next-attack buff, resets), Nidalee (forms, extra abilities, `replaces`), Riven (recasts/stages, dashes), Vayne (every 3rd hit, attack reset, timed buffs), Veigar (stacks input, missiles), Vladimir (conversions, health costs, locks); items Sheen (Spellblade), Thornmail, Blade of The Ruined King, The Collector (execute), Hextech Gunblade (active); runes Conqueror, Electrocute; summoner spells Ignite, Cleanse. From the pilot (reviewed against measurements): Garen (spins), Ahri (missiles, Charm, recasts), Jinx (form toggle, `attack_missile`), Lux (shield at cast start, recast timing), Aphelios (`unranked` weapon extras, pets, marks), Sylas (dash, attack reset); items Liandry's Torment (burn), Lich Bane, Zhonya's Hourglass, Banshee's Veil; runes Press the Attack, Dark Harvest (health threshold, souls input), Arcane Comet; summoner spells Heal, Barrier.
4. **Write the draft file** in your scratchpad: a JSON object of top-level fields, e.g. `{"q": {"stages": [...], "buffs": [...], "assumptions": [...]}}`. A container (dict) is merged one level deep: give only the hand-made fields you set, the stored rest stays. A list (item `passives`, `extra_abilities`) is the new list; entries are matched to the stored ones by `key` or `name`, so their loader fields stay.
5. **`put` it and fix until it saves.** A 422 names the field (model error, `extra = forbid` catches typos) or the dry-run failure (every container runs in a mini simulation). Read every warning: fix it or explain it in the report. Saving container by container is fine and finds errors earlier; the dry run always runs all containers.
6. **Report to the user** (short, in their language):
   - per container: what was entered, in one line
   - every assumption, and what was left out and why
   - mechanics the user should check in game, each as a concrete practice-tool test: setup (level, items, target), what to do, which moments to note (e.g. the frame the cast starts and the frame the damage lands; the user reads frame times from 60 fps recordings) and what each result would mean. Explain champion-specific mechanics in a sentence, since the user may not play the champion. In the pilot nearly every review correction came from these tests, mostly timings
   - format gaps found, and whether they were written into ROADMAP.md
   - the editor link `put` printed

## Patterns

- **"Next attack" empowerment:** an `ApplyBuff` on cast; the buff has an `on_hit` rule with the bonus and a `RemoveBuff` of itself (Darius W, Sheen). An attack reset is `ResetAttack`. Bonus attack speed for the next attack (Lich Bane's `SheenASBuff`) only speeds up that attack's windup in game (measured), while a buff stat would shorten the whole attack timer: leave it out as a format gap.
- **DoT:** a buff with `interval` and an `on_interval` rule hitting `bearer`, put on the target (Darius' bleed, Ignite). In game, intervals round up to whole buff updates of 0.264 s (0.5 → 0.528, 1 → 1.056; measured Liandry's, Ignite): write the rounded literal with an `assumptions` line. **The first tick usually comes on application and none at the end** (`tick_on_apply: true`, `tick_on_end: false`; measured for Ignite, Liandry's burn and Garen E's spins, where the drafts had assumed the first tick one interval later). Darius' bleed is the exception (none on application, one at the end). If the texts don't say, take on-application and write the assumption. When the duration is a whole multiple of the interval, a regular tick lands on the end: skip it with the condition `elapsed < Duration` (Garen E). An ability's DoT damage keeps `Ability damage` next to `DOT damage`, since spell effects like Liandry's trigger on it (Cassiopeia Q, Rumble Q).
- **Counters** ("every 3rd hit", "after 4 casts"): a buff with `max_stacks` and an `on_stack` rule with a condition (Vayne W, Annie passive).
- **Recasts:** one `Stage` per cast with `recast_window` (Riven Q). `recast_delay` and `recast_window` count from the previous cast's **start**: add its cast time, and its travel time where the recast needs the missile landed (Lux E: `0.25 + distance / 1200 + 0.217`). A window the game counts from the first cast (Ahri R's 15 s) is a format gap. **Forms/replaced abilities:** extra abilities plus a buff's `replaces` (Nidalee).
- **Per-cast choices** the user makes (hit or miss, charge time): stage `outcomes` or an `Input` with `per_cast`; scenario facts (starting stacks, a wall): an `Input`.
- **Tooltip totals can include the attack itself:** an empowered attack's named "total" may add the attack's own AD (CDragon ratio 1.5 = attack + 50 %). The wiki's leveling line says what the bonus is; the bonus rule then reads e.g. `BaseDamage + (tADRatio - 1) * ad`.
- **Level curves continue past 18** at the same step: write `start + (end - start) * (level - 1) / 17`, never `min(level, 18)` (docs/league-mechanics.md "Levels 19 and 20"; measured on every checked case). A cap only where a measurement shows one. Validated Conqueror still has the cap, don't copy it.
- **Health thresholds** ("damaging a target below 50 % health"): the game checks the target's health before the hit, and the whole hit counts, all its damage parts together (checked: Dark Harvest, also with Lich Bane and Jax W). Write `target_current_hp + health_damage` like Dark Harvest and name the gap (`target_hp_before`, ROADMAP). Executes are the opposite: they check the health after the damage (The Collector).
- **When sources disagree,** enter the more likely one, name both in the `assumptions` line and put it on the check list. What the pilot's measurements showed: a named value the tooltip uses beats a wiki number (Heal's `DebuffDuration` 30 s; the wiki's 35 s was outdated); a named value neither tooltip nor wiki mention may be unused in game (Arcane Comet's refund values: no refund); a CDragon spell tag can beat a wiki note (Sylas W: `Trait_AttackReset`, the wiki says no reset, it resets); tooltips round ("over the first second" was 0.9 s, Jinx R). The brief's `cast_time` is the spell record's lock, the cast bar (decisions "CDragon timing fields", measured); "instant" means the slot spell locks nothing itself, and a lock the ability still has (Lux R 1.0, Jinx W 0.6) comes from a second spell only the wiki or a measurement knows. The loader's `cast_time` is that lock. The effect usually lands at its end; where a text or a smaller wiki number says it comes earlier (Riven W at once, Maokai Q at 0.3 of 0.375), set `cast_time` to the effect and add a `Lock` for the rest, and put the timing on the check list. Where the lock and the wiki's cast time disagree, check list too: the lock was right in 9 of 10 measurements, not for Jarvan IV Q (0.25, measured 0.4).
- **Percent values:** check the unit. A tooltip `@X*100@%` means X is a fraction; stat modifiers take fractions (`0.35`, not `35`).
- **Damage tags** (`dmg_type`) decide life steal, on-hit and what items react to: copy them from the closest validated example and docs/league-mechanics.md "Damage tags".
- **Buff names** are snake_case Python identifiers, unique in the document.
- **Missiles:** a rule whose effect flies sets `missile` to one of the brief's `missiles` (the champion's CDragon missile objects, kept current by the loader); its speed formulas stay `0`. The source order is: that list, then the wiki, and a measurement only on a conflict. Pick by name and range (`AhriQMissile`, not the main spell). Attacks that fly differently while a buff is active (Jinx' rockets, Aphelios' weapons) get the missile in the buff's `attack_missile`. Where none fits (a kind marked "not simulated", a missile that turns around or orbits, items and runes), use `speed`/`acceleration`/`min_speed`/`max_speed` or `delay` with an `assumptions` line, or leave the part out as a format gap.
- **Measured behaviour that differs from tooltip or wiki** (bugs too): enter what the game does, since users want in-game values, and mark it with an `assumptions` line `"Measured <patch> (differs from tooltip): <what>, <how measured>"`, so it is re-checked when the ability changes. If the format can't express it, it is a format gap like any other.
