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

What needs a format change or a simulation fix goes into the ROADMAP, not into a workaround in the data. Once everything here is ticked: tick the ROADMAP item, move the findings to docs/decisions.md and delete this file.

## 1. Warm-up

- [ ] **Veigar** (script all `ok`)
  - [ ] W: delay `1.221 - 0.25` is fitted; measure cast to impact
  - [ ] R: the source of `1.5` in the missing-health scaling

## 2. Test group champions

Phase 2 fixtures: written before missiles, CDragon cast times and hitboxes, without `assumptions`.

- [ ] **Riven**
  - [ ] W (unvalidated): the rebuild to `cast_time` 0.25 + `from_cast_start` (decisions "Effects before the end of the cast time"); stun `0.75`
  - [ ] Q: still the old 0.25 s cast time; measured Q1/Q2 hit in the first frame and Q3 on landing 0.4 s later (decisions "Dashes"); recast window `4`, recast delay `0.3125`, Q3 knock-up `0.5`
  - [ ] E: shield duration `1.5`; passive: buff duration `6`
  - [ ] R: delay `0.25`, recast window `15`, recast delay `0.5`, Wind Slash speed `1600` (missile?), the `8 / 3` in its scaling; `CHECK` 212.7 vs 200 (probably her own +AD, not in the tooltip)
- [ ] **Darius**
  - [ ] Q: entered as a 0.75 s cast time, the wiki says a delay he can move in (decisions "Loader defaults for cost and cast time"); heal `0.15 * missing_hp`
  - [ ] Passive: bleed interval `1.25` (measured 1.2517 on average, decisions "Buffs, stats and formulas"), duration `5`, `/ 4`, 5 stacks with Noxian Might
  - [ ] W: buff `4` s; E: CC `0.5` and delay `0.5`
- [ ] **Vayne**
  - [ ] E: speed `2200` instead of the missile, knock-back `KnockbackDistance / 2000`, wall stun `1.5`
  - [ ] Q: buff `3` s; W: buff `3.5` s, the 3rd hit
- [ ] **Annie**
  - [ ] Q: speed `1400` instead of the missile
  - [ ] Passive: stun after `5` stacks (input max `4`)
  - [ ] Tibbers: armor/MR `5 * level`, the attack speed list, movement `350 + …`, enrage `3.036` s, aura every `0.25` s (`CHECK` per second, harmless)
- [ ] **Nidalee**
  - [ ] Q: speed `1300` instead of the missile; distance scaling `0.45` per `155` units, max `5`
  - [ ] Hunt `4` s (passive, W), E `7` s, W input min `1.5`, Takedown `10` s and its `0.3`
- [ ] **Urgot**
  - [ ] W: recast window and delay `0.5`, `on_hit_factor 0.5`, `attack_speed 3`
  - [ ] Passive (unvalidated, not entered): enter it, or leave it out of the set (then remove it here, in the ROADMAP and in the script's `REFERENCE_SET`)
- [ ] **Vladimir** (29 unsourced, likely a rework or a re-draft)
  - [ ] E: still the old lock form in the real DB (the fixture has the channel with `release`, decisions "CC during casts"); speed `4000`, the `2 %` max health at `12 %`, input max `1.5`
  - [ ] W: `2` s, slow `0.4`, ticks every `0.5` s with `/ 4`
  - [ ] Q: heal `30 + 10 * (level - 1)`, movement speed decay over `0.5` s
  - [ ] R: delays `4` / `4.4`, amplification `0.1`

## 3. Test group items, runes and summoner spells

- [ ] **Sheen**: Spellblade buff `10` s
- [ ] **Thornmail**
- [ ] **Blade of the Ruined King**: 3rd hit (`3`)
- [ ] **The Collector**
- [ ] **Hextech Gunblade**
- [ ] **Conqueror**: stacks `1 if ranged else 2` and `2`; the draft skill says Conqueror still has a level cap, but the stored formula has none: fix the skill's line
- [ ] **Electrocute**: 3 hits, the `0.25` s buff
- [ ] **Ignite**: also re-drafted (ticks without the measured literals, decisions "Buffs, stats and formulas")
- [ ] **Cleanse**

## 4. Pilot re-drafts (changed after their first review)

- [ ] **Press the Attack**: simulated 160 at level 18, the tooltip shows `?`: check against the wiki; the amplification starts after the proc
- [ ] **Exhaust**: damage reduction as a `summoner_debuff` buff (Cleanse removes it)
- [ ] **Bone Plating**: `damage_block`, cooldown counts from the end of the window
- [ ] **Liandry's Torment**: Suffering's combat buff; burn ticks without literals (6 ticks)
- [ ] **Zhonya's Hourglass**: `Stasis` alone
- [ ] **Banshee's Veil**: recharge only on champion damage
- [ ] **Dark Harvest**: `target_hp_before_hit`
- [ ] **Lich Bane**: `SheenASBuff` shortens the windup
- [ ] **Aphelios**: Infernum's `[ba, r]` filter, Gravitum Q's stage condition, W's 0.25 s swap, the Sentry (`first_attack_delay 0.37`, `can_crit`), Severum's stacking shield, R's `on_attack: false`; unsourced `0.7` in x2 and x4
- [ ] **Sylas**: passive refresh (`on_attack_start`, `remaining_`), Petricite Burst's `attack_damage` and crit formula, E's chains and cancellable pull, R (Hijack)
- [ ] **Lux**: E's recast (`counts_as_cast: false`, stage condition), W's stacking return shield and `from_cast_start`
- [ ] **Ahri**: Q's returning missile (`turn_at 900`), R's `recast_window_from: first`
- [ ] **Jinx**: Q (Fishbones' percent modifier, Rev'd up's `stack_decay`), E's input bounds

## 5. Pilot, unchanged since its review

Lower risk, but validated without a full read is possible.

- [ ] **Arcane Comet**
- [ ] **Heal**
- [ ] **Barrier**

## 6. Unvalidated, newest

- [ ] **Garen** (whole champion): Q's partial crit `×1.146 / ×1.126` (decisions "Crits")
- [ ] **Smite**: not entered (base Smite can't hit champions): confirm and write the reason into `assumptions`
- [ ] **Unleashed Smite**
- [ ] **Primal Smite** (Scorchclaw, 1101): burn 4 × 32.4
- [ ] **Primal Smite** (Gustwalker, 1102)
- [ ] **Primal Smite** (Mosstomper, 1103): shield 360
