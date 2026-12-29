# Ability system (Phase 2 design)

The reference for the Phase 2 rebuild. It records what we decided and why. Details that only show up while building are listed at the end as open points.

## Goals

- One vocabulary for everything a champion, item or rune can do, so the simulation, the editor and the Phase 4 data checks each know every action exactly once.
- Time lives in the simulation. Characters hold state and react to events.
- Weird mechanics go through a small escape hatch instead of growing the generic system forever.

## Data model

### Containers

Abilities and passives stay separate, because they carry different metadata. They share the same inner shape.

```python
Ability:
    name, cost, cooldown, cast_time, recharge   # as today
    cooldown_starts_after: str | None            # a buff name: the cooldown starts when that buff ends (Vayne Q, Darius W)
    cooldown_starts_on_cast: bool = False        # default: the cooldown starts after the cast time (Darius Q); True for Darius R
    cooldown_from: first | each | last = first   # which casts of a recast ability start it (Aatrox Q: each, Akali R: last)
    recast_window_from: previous | first = previous  # what the stages' `recast_window` counts from (Ahri R: first)
    counts_as_cast: bool = True                  # False: no on-cast effects (Nidalee's form swap); a stage can override it
    blocked_by_spell_shield: bool = False        # default for its rules; the loader reads the wiki's `spellshield` (only "True")
    stages: list[Stage]                          # the active part; 1 for almost everything, Riven Q has 3
    rules: list[Rule]                            # the passive part, e.g. Vayne W; inactive at rank 0
    stats: list[StatModifier]                    # the passive part, e.g. Darius E armor pen; inactive at rank 0
    buffs: list[Buff]

Stage:
    recast_window: str           # seconds from the previous cast's start (or the first's, see recast_window_from)
    recast_delay: str = "0"      # earliest seconds after the previous cast's start (Riven Q: 0.3125)
    cast_time: str | None = None  # None: the ability's; recasts often differ (Akali E 0.25 then 0.1, Annie R none)
    counts_as_cast: bool | None = None  # None: the ability's; Lux E's detonation doesn't proc Sheen
    usable_during_casts: bool = False   # may start during another ability's cast time or a windup (Lux E's detonation)
    conditions: list[Condition] = []    # the stage starts only while all hold; the combo waits (Gravitum Q: a slowed target)
    outcomes: list[str] = []  # how the cast can land, e.g. Darius Q ["blade", "handle", "miss"]; the first is the default
    dash: Dash | None = None  # distance, speed (formulas), exceptions (slots usable during the dash)
    channel: Channel | None = None  # duration (formula), release, exceptions; not together with a dash yet
    rules: list[Rule]         # trigger is implicitly "this stage is cast"; `on_dash_end` rules run on arrival,
                              # `on_channel_end` at the channel's end, `on_channel_interrupt` when a CC breaks it
    icon: str | None = None   # a key of Champion.icons (Sion's W recast: "sion_w2"); None shows the ability's image

Passive:
    name
    blocked_by_spell_shield: bool = False   # Arcane Comet yes, Liandry's no
    rules: list[Rule]
    stats: list[StatModifier]   # always active
    buffs: list[Buff]
```

Items and runes use the same `Ability` (actives) and `Passive`. Buff definitions live in the ability or passive that uses them.

### Rule

```python
Rule:
    trigger: Trigger | None     # None inside a Stage
    filter: TriggerFilter | None
    outcome: str | None         # inside a Stage: runs only for this outcome; None = always
    conditions: list[Condition]
    actions: list[Action]
    delay: str = "0"            # the rule's actions land together after delay + travel time
    from_cast_start: bool = False  # stage rules only: delay counts from the cast start, not its end (Lux W's shield)
    missile: str | None         # a key of Champion.missiles (AhriQMissile): the flight comes from CDragon, the formulas below are ignored
    speed: str = "0"            # missile (start) speed, 0 without acceleration = instant
    acceleration: str = "0"     # units/s², 0 = constant speed (Veigar R: 500 -> 4000), negative = slows down (Ahri Q)
    min_speed: str = "0"        # the floor of a decelerating missile
    max_speed: str = "0"        # 0 = no cap
    returning: ReturnFlight | None  # missile (the return), turn_at (formula, units from the caster's center): lands on the way back (Ahri Q)
    cast_cooldown: str | None   # per container, cast instance and target: "4" (Conqueror), "inf" = once (Electrocute)
    blocked_by_spell_shield: bool | None   # None = the container's flag; DoT ticks (on_interval) never; Zed R's mark pop: False
    cancelled_by_block: bool = False       # skipped entirely (the owner's part too) once a spell shield blocked this cast on the target
```

A stage condition is checked when the cast would start, from the cast's point of view (`self`, `target`; there is no `bearer` yet). It waits like a cooldown: the combo re-checks after every queued event, so a Gravitum Q pressed while the slowing attack is still in flight starts when it lands. It reads the state of the tick the stage would start (`remaining_<buff>`, regeneration), with the cast's per-cast inputs; a pet condition without a pet doesn't hold. A recast stage whose conditions fail lets the window close, then the key casts the first stage again (Lee Sin's Q2 without a mark). A condition that never holds is a combo error. The data checks' dry run casts the stage anyway (after evaluating the conditions), so its rules are checked against the dummy too.

A spell shield blocks every instance of a cast that lands within 0.1 s; later instances hit (`blocked_by_spell_shield` decides which rules it can block at all). A follow-up that only happens because the first part hit (Sylas E2's pull and knock-up) sets `cancelled_by_block`: it drops out once the cast was blocked on its target, also the owner's own actions (the pull's `Lock`). It has to come after the blocking rule in the same or a later tick.

A **lock that ends when something lands** needs no own field: a self buff with `blocks` (duration `inf`) applied at the cast, and a `RemoveBuff` in each outcome's missile rule (Sylas can't cast Q while E2's chains fly). The blocked slots wait for the `RemoveBuff`.

A buff created while an event is handled does not react to that same event. Otherwise Final Hour's stealth, which ends `on_cast`, would end on the very Q cast that created it.

`on_stack` is the exception: it belongs to the buff itself, so it also fires for the stacks that create the instance. A condition decides whether anything happens (Silver Bolts at 3 stacks).

Rules run in list order, one after the other. Buff changes (`ApplyBuff`, `RemoveBuff`) take effect immediately, so the next rule's conditions already see them. Damage, heals, shields and status go into the queue. The order is part of the meaning (see Annie and Darius below). Across containers the order is: champion passive, Q, W, E, R, items, runes, then active buffs.

The outcome is chosen per action in the combo (`Action.outcome`), not in the scenario, because two Qs in one combo can land differently. It is a rule field and not a condition, because conditions compare numbers; this way a typo is caught when the stage is loaded. A miss is just an outcome no damage rule listens to; the cooldown still runs.

`delay` and `speed` sit on the rule, not on each action: everything a missile carries (damage, stun, a stack) lands together. Components with different timings go into separate rules.

A champion's missiles come from CommunityDragon: the loader keeps every spell object with a missile in `Champion.missiles` (by script name, e.g. `AhriQMissile`; copies of the basic attack left out), and a rule names one in `missile`. A new speed then reaches the rule without hand work (decisions "Missiles"). The simulation flies `FixedSpeedMovement`, `AcceleratingMovement` (up to `max_speed` or down to `min_speed`) and `FixedTimeMovement` (Jinx E: 0.4 s at any distance); circling, parametric and spline kinds raise `NotSupportedError` and keep their raw numbers in `other`. The speed formulas stay for items, runes and measured cases. A buff's `attack_missile` names the missile ranged attacks fly while it is active, chosen when the attack launches (Jinx' Fishbones rockets `JinxQAttack` at 2000/s instead of the bullets' 2750/s, Aphelios' weapons); without one they fly at the champion's `missile_speed`. Like `range_type`, the newest active buff wins, and a melee override keeps attacks without flight.

Flights start at the center of the owner's champion (a pet flies from its owner: only the two champions have positions). The request's `distance` is edge to edge like attack range, so the centers are both `Champion.gameplay_radius` further apart, and a missile lands when its center touches the target's hitbox, whatever its width (measured): it flies `distance + caster radius` (`simulation.hit_distance`; the target's radius cancels out). A `returning` rule flies the outgoing `missile` to `turn_at`, then the return missile until its center touches the far side of the target's hitbox (`return_distance`). Formulas read `distance` as entered, `center_distance` (center to center: unit-targeted spells, auras, Javelin Toss' damage) and `flight_distance` (the caster's own missile path, `hit_distance`: Jinx R, Ashe R), so hitboxes never get folded into formulas (decisions "Distance and hitboxes").

```python
Trigger:
    on_cast          # any ability cast (Annie, Sheen)
    on_attack_start  # an attack starts its windup (Sylas' passive refresh)
    on_attack        # attack launched (end of the windup)
    on_hit           # basic damage lands (on-hit): an attack, or an ability's basic damage (Ezreal Q)
    on_damage_dealt  # any damage lands (Conqueror, Electrocute, Veigar, Black Cleaver)
    on_get_hit       # hit by a basic attack (Thornmail)
    on_damage_taken  # any damage taken, also if a shield absorbs all of it (Annie E)
    on_start         # once when the simulation starts (Annie's starting Pyromania stacks)
    on_interval      # periodically while a buff is active (DoTs, auras)
    on_stack         # this buff gained stacks, whatever applied them (Vayne W from attacks and E)
    on_spell_shield_block  # the bearer's spell shield blocked an ability; the attacker is `target` (Sivir E heals).
                           # A rule inside a spell shield buff reacts only to that shield's block (Banshee's Veil next to Sivir E)
    on_dash_end      # the owner arrives; in a stage only that stage's dash
    on_channel_end   # the owner's channel ends or is released; in a stage only that stage's channel
    on_channel_interrupt  # a CC broke the owner's channel; in a stage only that stage's channel

TriggerFilter:
    source: list[ActionType] | None    # e.g. ["q"]: Final Hour reacts only to Tumble casts
                                       # attack triggers: `ba` for basic attacks (also a pet's), the ability's slot for its
                                       # `Attack` action or basic damage (["ba"]: Infernum's bonus skips Duskwave's volley)
    # more keys when needed (e.g. damage sub type for Black Cleaver)

Target:
    self             # whoever owns the rule (for buff rules: the buff's source)
    target           # the counterpart of the event or the cast
    bearer           # whoever carries the buff (only inside buff rules)

Triggers without a counterpart (`on_stack`, `on_interval`) use the bearer as `target`. So `target_max_hp` in Vayne's Silver Bolts reads the max HP of the enemy carrying the stacks.

Condition:
    actor: self | target | bearer
    key: str            # formula, e.g. "missing_hp_percent", "stacks_hemorrhage"
    comparison: Comparison
    value: str
```

### Actions

| Action | Purpose |
|---|---|
| `Damage`, `Heal`, `Shield`, `Status` | today's components, plus `target`. `delay`/`speed` move to the rule, `duration`/`interval` become a buff. `Shield.stack` adds onto the target's active shield from the same slot and actor and gives it the new duration (Lux W's return), `Shield.max` caps the shield, a stacked one in total (Severum's overheal) |
| `ApplyBuff(buff, target, stacks, duration)` | give a buff or add stacks; 0 stacks only refreshes. `duration` replaces the buff's for this application (Sylas' passive refreshes to 1 s) |
| `RemoveBuff(buff, target, stacks)` | consume "next attack" buffs, reset stacks; with `stacks` only that many (Tibbers' enrage loses one per attack) |
| `ResetAttack` | Vayne Q, Riven Q, Darius W; in a pet's buff the pet attacks at once (Tibbers' enrage), unless its attack started on that tick |
| `Attack(target, amount, can_crit, on_hit_factor, attack_speed, on_attack)` | an attack the ability makes on its own (Urgot's Purge, see Open points); `on_attack: false` fires no on-attack effects, on-hit still applies (Aphelios R) |
| `ModifyCooldown(slot, amount \| reset \| at_most)` | Nidalee: Hunt resets R, Pounce drops to 1.5 s; no slot = the rule's own ability |
| `Summon(pet)` | creates a pet defined in the ability's `pets` (Annie R) |
| `Custom(function, args)` | escape hatch, see below |

`target` is an enum: `self`, `target`, `bearer` (buff rules), `pet` (the owner's active pet; the action is skipped while there is none), `owner` (inside pet rules), `enemy` (the enemy champion; for auras).

**Auras** are buffs on their source with an interval, whose rules hit `enemy` (Tibbers' Flame Aura, Sanguine Pool). Debuffs are buffs on the target itself (Darius' bleed, Ignite). The difference matters for untargetable targets.

In JSON every action has the same shape as today's polymorphic models, with all fields in `props`:

```json
{"type_": "ApplyBuff", "props": {"buff": "silver_bolts", "target": "target", "stacks": "1"}}
{"type_": "Damage", "props": {"target": "bearer", "amount": "...", "dmg_type": ["Proc damage"], "dmg_sub_type": "True", "vamp": 0.0}}
{"type_": "ResetAttack", "props": {}}
```

The full example is the Vayne fixture in `backend/src/tests/static/test_group/champions/vayne.json`.

### Buff

A buff is a named definition. At runtime a character carries **instances** of it.

```python
Buff:
    name: str                  # valid Python identifier, unique per champion/item/rune
    duration: str = "inf"      # "inf" = until removed (every duration: pets, shields, statuses, locks too)
    max_stacks: int = 1        # 0 = unlimited (Veigar's Phenomenal Evil)
    refresh: bool = True       # does a new stack reset the duration?
    stack_decay: str | None = None  # once the duration ends, only one stack falls off and the rest lasts this long per stack, rounded up to whole buff updates (Jinx' Rev'd up); the interval keeps ticking until the last stack falls
    interval: str = "0"        # for on_interval
    tick_on_apply: bool = False  # first interval tick right on application (Ignite)
    tick_on_end: bool = False    # extra tick when the buff ends off-rhythm (Darius bleed)
    windup_cancel: list[ActionType] = []  # slots that may start during the windup of an attack made with this buff; the hit still lands (Darius W -> Q)
    uncancellable_windup: bool = False  # CC can't cancel the windup of an attack made with this buff, only polymorph (Kalista)
    spell_shield: bool = False  # blocks the next hostile ability, then ends (Sivir E, Banshee's Veil)
    damage_block: str | None = None  # flat reduction per incoming cast instance, one stack each (Bone Plating)
    against_trigger: bool = False  # the damage block works only against the counterpart of the rule that applied it
    attack_damage: AttackDamage | None = None  # replaces the bearer's attack damage (Sylas' Petricite Burst)
    single_use: bool = False  # the abilities it `replaces` with are used once: it ends with their last stage or when their recast window closes, and the replaced keys restart their own cooldown then, also when it runs out (Hijack)
    stats: list[StatModifier]  # active on the bearer
    rules: list[Rule]          # active while the buff is

BuffInstance (runtime only):
    name, source, bearer, stacks, start, end
```

`AttackDamage(amount, dmg_type = [basic], dmg_sub_type = physic, can_crit = true, crit_damage = None)` is chosen when an attack starts, like `attack_missile` (the last active buff wins) and stays basic damage (the validator keeps `Basic damage` in `dmg_type`), so on-hit, life steal and blind work as for any attack. More tags add to it: Nidalee's Takedown is also ability damage. Its formulas read the buff's container (`PassiveDamage`, `rank`, `stacks`), while the hit keeps the `ba` slot (on-hit source, results "BA / <buff>"). `crit_damage` is the crit multiplier, `None` = the attacker's crit damage. Only basic attacks, not the `Attack` action.

Counters are buffs too: Annie's 4 casts, Vayne's 3rd hit and Conqueror's 12 stacks are all buffs with stacks. DoTs are buffs with `interval` and an `on_interval` rule.

```python
StatModifier:
    stat: Stat
    formula: str
    mode: flat | percent       # percent scales the stat's whole bonus, buffs and attack speed growth included; percents add up (Fishbones: -0.1)
    conversion: bool = False   # sees only stats without conversions (Vladimir)
```

Besides the normal stats there are per-slot stats such as `q cooldown reduction`. That way a buff can change another ability without touching it (Vayne R shortens Q's cooldown), and ultimate haste fits the same pattern.

## Runtime

### Who does what

- **Simulation:** owns time. It schedules events in the queue and dispatches them when their tick comes.
- **Character:** owns state (buff instances, stacks, HP). When told about an event, it answers with the actions of the rules that match. It never looks at the clock by itself.

### Buff instances in the queue

When `ApplyBuff` creates an instance, the simulation schedules its interval events and its end. On a refresh it moves `end` and schedules the missing interval events. The instance remembers its current `end`. An end event that belongs to an outdated `end` is ignored, so old queue entries never need to be searched and removed.

With `tick_on_end`, a buff with an interval also ticks at its end, even if the last regular tick was just before (Darius bleed). With `tick_on_apply`, the first tick comes right on application (Ignite: 5 ticks over 5 s, none at the end). A regular tick that lands exactly on the end always fires, `tick_on_end` only adds one where the rhythm misses the end: Electrocute and Dark Harvest use `interval` = `duration` as a one-off delayed effect, and Aphelios' Onslaught, Nidalee W and Vladimir W/E count their last shot or tick on it. Where the game has no tick there (Garen E: `tick_on_apply` with spins `Duration / n` apart), the rule skips it with the condition `elapsed < Duration`.

Implementation: only the next interval tick is in the queue (`BuffTick`). The instance remembers it (`next_interval`); after a refresh the next tick is computed again and an event that no longer matches is ignored. A buff ends only once nothing else is left on its end tick, so interval rules and rules triggered on that tick still see the stacks. An endless interval buff ticks until removed; the simulation's end cap stops it.

Inside any buff rule (`on_interval`, `on_stack` and triggered ones like `on_hit`), `stacks` are the stacks of that buff on its bearer, and `bearer` is the character carrying it.

Example, Darius' bleed:

1. Tick 40: Darius' basic attack lands. Damage is applied, then `on_hit` is sent to Darius.
2. His passive rule returns `ApplyBuff(hemorrhage, target)`.
3. The simulation creates the instance on Red (`stacks 1, start 40, end 190`) and schedules intervals at 78, 115, 153, 190 and the end at 190.
4. Tick 78: the interval rule returns `Damage`. Darius evaluates the formula, Red takes the damage.
5. Tick 100: the next hit adds a stack and refreshes `end` to 250. Interval events up to 250 are scheduled.
6. Tick 250: last tick and end. The instance is removed.

### Order inside one tick

1. **Evaluate** raw values (attacker). The attacker may read the target, read-only.
2. **Apply** damage, heals, shields and status (defender): resistances, shields, heal caps, tenacity.
3. **Fire triggers** (`on_hit`, `on_damage_dealt`, ...). Buffs applied here count from the **next** hit on.

So the hit that applies a Black Cleaver stack does not profit from it, as in League. Abilities that shred armor *before* their own damage use a small `delay` on the damage.

Mitigation order: flat reduction → percent reduction → percent penetration → flat penetration.

## Formulas

### Variables

The formula namespace is built by the simulation and is separate from the `Stat` enum. The enum stays as it is, because its values are keys in the stored item data.

| Group | Variables |
|---|---|
| own stats | `ad`, `base_ad`, `bonus_ad`, `ap`, `bonus_ap`, `armor`, `bonus_armor`, `mr`, `bonus_mr`, `max_hp`, `base_hp`, `bonus_hp`, `current_hp`, `hp_before_hit` (health at the start of the tick, before everything landing in it: Dark Harvest's threshold sees the whole hit, attack + on-hit or Spellblade), `missing_hp`, `missing_hp_percent`, `max_mana`, `base_mana`, `bonus_mana`, `attackspeed`, `base_attackspeed` (level 1, the growth counts as bonus), `bonus_attackspeed` (incl. growth per level), `item_growth_attackspeed` (only item stats and growth, no runes or buffs: Garen E's spins), `lethality`, `armor_pen_percent`, `magic_pen`, `magic_pen_percent`, `ability_haste`, `crit_chance`, `crit_damage` (2.0 = 200 %), `bonus_crit_damage`, `movespeed`, `ranged`, the unit kinds `is_champion` (0 for pets), `is_pet`, `is_minion`, `is_monster`, `is_large_monster`, `is_epic_monster`, `is_structure` (grows as needed) |
| target stats | the same names with a `target_` prefix, generated by a loop |
| context | `level`, `rank`, `rank_q` … `rank_r`, `stacks` (inside a buff: its own stacks), `stacks_<buff>`, `target_stacks_<buff>`, `elapsed_<buff>` (share of the buff's duration that has run out, 0–1), `remaining_<buff>` (seconds until it is gone, with `stack_decay` until its last stack falls: 0 inactive, `inf` endless), `cooldown`, `cooldown_multiplier`, `elapsed` (inside a buff: seconds on its clock, see below) |
| damage-triggered rules | `damage` (post-mitigation, including what a shield absorbed), `health_damage` (what reached health), `dealer_champion` (1 = a champion dealt it, 0 = a pet), `physical`/`magic`/`true` and `tag_<tag>` (0/1 per damage tag: `tag_basic`, `tag_proc`, `tag_pet`, `tag_ability`, `tag_on_hit`, ...), in `on_damage_dealt` and `on_damage_taken` |
| attack rules | `crit`: in an attack's hit and its `on_attack_start`/`on_attack`/`on_hit` rules 1 or 0 by the attack's crit choice, without a choice the crit chance (expected value, so use it linearly); 0 outside attacks. For damage that crits by its own factor (Garen Q's bonus `1 + crit * 0.29 / crit_damage`); a full crit stays `can_crit` |
| channel rules | `channeled`: the seconds the stage's channel lasted (its `duration`, or less after a break), in its `on_channel_end` and `on_channel_interrupt` rules |
| named values | Riot's names from the loader-owned `values` of the container (`BaseDamage`, `TotalDamage`), resolved at the container's rank; another slot's with a prefix (`q.TumbleCDReduction`, `passive.dAbilityStacks`) at that slot's rank. A named value is itself a formula and may use other names; cycles are an error. Our own variables come first |

**Scenario inputs** are things the simulation can't know and the user ticks or enters: `terrain` (1 = there is a wall behind the target, Vayne E), starting stacks (Veigar Q kills), the starting form (Nidalee's `start_form`). An input with `choices` (`["Human", "Cougar"]`) takes the index of one (0, 1, ...) and has no `min`/`max`; the UI shows the names. They are plain variables in the namespace, read before stats, buffs and named values, so the admin PUT rejects names that would hide one (`formula.is_reserved`: `level`, `ap`, `q`, `damage`, `floor`, `target_…`, `tag_…`, …). Tests set them directly; the user UI builds its controls from `POST /simulation/setup` (decisions "Scenario inputs in the UI").

**Unit kinds** (`UnitKind`, wiki: Unit) are 0/1 flags, since formulas have no strings. They nest like League's texts: an epic monster is also a large monster and a monster, so "against monsters" is one flag. Medium monsters (Krug) count as small, `is_monster - is_large_monster`. A formula reads the target's (`target_is_monster`), a condition takes `actor: target` and the key `is_monster`. "300% against monsters": `BaseDamage * (3 if target_is_monster else 1)`; "capped at 400 against monsters": `min(x, 400) if target_is_monster else x`; "doesn't affect structures": the condition `is_structure == 0` on the target. Until V1 every target is a champion, so these branches don't run (the data checks' dummy is a champion too).

Implemented in `simulation/formula.py`. `bonus_<stat>` is total minus base, so buffs count as bonus too. `stacks_<buff>` and `elapsed_<buff>` of an inactive buff are 0 (a buff without duration has `elapsed_` 0 too; the admin PUT's data checks warn about buff names nobody defines). `current_mana` waits until a champion needs it. `by_level` only takes levels 1–20 (the request is bounded the same way).

**Allowed syntax** (`compile_formula`, checked once per formula string before `eval`; empty builtins alone are no sandbox): numbers, names, `+ - * /`, comparisons (`==`/`!=` with the same float tolerance as a condition's `EQ`, `is_equal`), `a if condition else b`, tables indexed by a value (`[0.625, 0.739, 1.043][stacks_tibbers_enrage]`; a list is only allowed as such a table, and an index must be a whole number inside it, so rank 0 in `[...][rank - 1]` fails instead of reading the last entry), calls of `min`, `max`, `floor`, `by_rank`, `by_level`, and a `.` only after a slot prefix (`q.BaseDamage`). No `**` (`9 ** 9 ** 9` on integers runs practically forever), no strings, no names starting with `__`. Every error while evaluating is a `FormulaError` naming the formula, and a NaN result (`0 * inf`) is one too; `inf` is allowed.

All formulas are evaluated by the source (the champion that owns the rule or buff).

`rank` is the rank of the ability that defines the rule or buff, so Vayne's Silver Bolts use her W rank even when E applies the stack. `rank_q` … `rank_r` are the ability points in that slot. The two only differ for an `unranked` ability (Aphelios): it is always rank 1, while his points buy stats that the passive reads as `rank_q` (AD), `rank_w` (attack speed) and `rank_e` (lethality). A condition is evaluated from its actor's point of view: `stacks_silver_bolts` with `actor: bearer` reads the bearer's stacks. Python builtins like `min` and `max` are available (`eval` adds them).

`HpScaling` is removed. "8% of the target's max HP" is written as `0.08 * target_max_hp`. This also covers formulas where the percentage sits inside the formula (Veigar R, Riven R2), and base damage plus %HP in one component.

### Lookups

```python
by_rank(50, 80, 110)          # one value per rank; length must equal maxrank
by_level(10, 12, 14, ...)     # one value per level; exactly 20 values (top laners reach 20)
```

Each table lives inside its call, so a formula can mix several: `by_rank(50, 80, 110) + by_rank(1.0, 1.1, 1.2) * ad`. The scraper always writes this form and expands breakpoint tables ("at level 1/6/11/16") to 20 values. Linear step formulas are no longer written.

## Escape hatch

```python
@custom_action("zed_death_mark")
def zed_death_mark(ctx: ActionContext, percent: str) -> list[Action]:
    stored = ctx.target.buff("death_mark").data["damage"]
    return [Damage(amount=f"{stored} * ({percent})", target=Target.TARGET)]
```

- The function gets a read-only context and **returns normal actions**. It changes nothing directly, so the simulation stays in charge of time and order.
- A decorator registers it by name. `/enum` serves the names, and the editor shows a dropdown plus fields for `args`.
- Logic lives in code, numbers stay data in `args`.
- Phase 4 check: the name exists and `args` match the signature. Every custom function gets its own test.
- **Rule:** use `Custom` only when a single champion needs a new concept. When a second one needs it, it becomes a real building block. The test group must work without `Custom`.

`Custom` only returns actions, so it can't change what a champion *has*. For that there is a second hatch, a **setup hook** (`simulation/setup_hooks.py`): `ChampionAbility.setup` names one (`SetupHook` enum, so the editor shows a dropdown), it is registered with `@setup_hook(...)` and runs once when the Character is built. It gets the champion and its opponent and returns a changed copy, so it never touches the simulation's state.

Built: `sylas_hijack` on Sylas' R. It copies the opponent's R into the extra ability `hijacked_ultimate` (`rank_from: R`, cost and cooldown 0), with the opponent's missiles and pet records. Actions on the opponent's other buffs are dropped (Riot drops them too: Noxian Guillotine without Hemorrhage). If the copy has no AP ratio, its AD ratios read AP (`FormulaContext.ad_to_ap`: `ad` and `base_ad` = 0.6 AP, `bonus_ad` = 0.4 AP; in a pet's formulas only `owner_ad`). Hijack's buff puts the copy on R with `replaces` and `single_use` (see Buff). The copy's own `stats` and `rules` (Annie's magic penetration) count only while that buff is up, one of the copy's buffs runs on Sylas or its pet lives. Shape-shifting ults (their buffs `replace`) and Sylas' own R raise `NotSupportedError`; without an opponent (data checks) the copy is empty.

Two data rules so stolen or possessed abilities (Sylas, Viego) keep working:
- Scalings always stay stat variables in the formula (`0.6 * bonus_ad`), never precomputed numbers, so a conversion can remap them.
- References across containers (`q.X`, `rank_q`, `stacks_` of a buff from another slot) only where really needed: they resolve against the character that casts, not the champion the ability belongs to. Riot itself drops most of them when Sylas steals an ult (Brand R without Blaze, Lux R without Illumination).

## Examples

**Sheen**
```yaml
buffs:
  - name: spellblade, duration: "10"
    rules:
      - trigger: on_hit
        actions: [Damage(amount: "base_ad", target: target), RemoveBuff(spellblade, self),
                  ApplyBuff(spellblade_cooldown, self)]
  - name: spellblade_cooldown, duration: "1.5"
rules:
  - trigger: on_cast, filter: [q, w, e, r], condition: stacks_spellblade_cooldown == 0
    actions: [ApplyBuff(spellblade, self)]
```
The cooldown is a buff because it starts with the empowered hit, not with the rule that grants the buff; an unused buff runs out without a cooldown (owner).

**Annie passive** (the stun belongs to the first ability that *lands*, so it sits in the landing rules of Q/W/R)
```yaml
inputs: [pyromania_start, default 4, 0–4]
buffs:
  - name: pyromania, max_stacks: 4
    rules:
      - trigger: on_stack
        conditions: [bearer stacks_pyromania == 4]
        actions: [ApplyBuff(pyromania_energized, self), RemoveBuff(pyromania, self)]
  - name: pyromania_energized
rules:
  - trigger: on_start
    conditions: [self pyromania_start > 0]
    actions: [ApplyBuff(pyromania, self, "pyromania_start")]
# in each stage of Q/W/R (E only the first rule), in this order:
  - conditions: [self stacks_pyromania_energized == 0]
    actions: [ApplyBuff(pyromania, self)]
  - conditions: [self stacks_pyromania_energized == 1]
    actions: [Status(Stun, target), RemoveBuff(pyromania_energized, self)]
  - actions: [Damage(...)]
```
The ability that brings the 4th stack doesn't stun: `pyromania_energized` comes from the `on_stack` rule, which runs after the stun check in the same tick.

**Darius passive**
```yaml
buffs:
  - name: hemorrhage, duration: "5", max_stacks: 5, interval: "1.25"
    rules:
      - trigger: on_interval
        actions: [Damage(amount: "... * stacks", target: bearer)]
  - name: noxian_might, duration: "5"
    stats: [ad: flat "..."]
rules:
  - trigger: on_hit
    actions: [ApplyBuff(hemorrhage, target, stacks: "5 if stacks_noxian_might else 1")]
  - trigger: on_hit
    conditions: [target stacks_hemorrhage == 5]
    actions: [ApplyBuff(noxian_might, self)]
```

**Black Cleaver**
```yaml
buffs:
  - name: carve, duration: "6", max_stacks: 6
    stats: [armor: percent "-0.05 * stacks"]
rules:
  - trigger: on_damage_dealt (physical)
    actions: [ApplyBuff(carve, target, 1)]
```

**Vladimir passive**
```yaml
stats:
  - ap: flat "0.03333 * bonus_hp", conversion: true
  - hp: flat "1.6 * ap", conversion: true
```

## Test group

Fixtures in `tests/static`, not the DB or the editor. One test per combo with the expected damage. A building block is done when its member works.

| Who | Covers |
|---|---|
| Veigar | stacks as input (Q kills) vs. stacks from hits (passive), damage by missing HP (R), delayed damage (W) |
| Annie (+Tibbers) | counter ("after 4 casts"), shield on self, `on_get_hit`; Tibbers as a design check for pets |
| Darius | stacking DoT with max and duration, buff granted at max stacks, next attack buff, cooldown reset |
| Vayne | every 3rd hit, attack reset, timed buff (R) |
| Riven | recasts (stages), charges consumed by the next attack, transformation (R) |
| Vladimir | stat conversion without an endless loop, self-heal |
| Items/runes | Sheen, Thornmail, Blade of the Ruined King (current-health on-hit, life steal, melee/ranged), The Collector (threshold execute, crits), Hextech Gunblade (item active, omnivamp), Conqueror, Electrocute |

Later, by entering champions with new mechanics (e.g. Gnar, Nidalee), we see whether the system is extensible.

## Open points

- **Trigger list (from docs/league-mechanics.md, Triggers):** build when the test group needs them:
  - `on_damage_dealt` is built (The Collector): it fires for every damage above 0 from the side of the one who dealt it, with `damage`/`health_damage`; a pet's damage fires only the pet's rules. `on_get_hit` is built (Thornmail): it fires with every `on_hit`, so also for fully shielded attacks and for pets' attacks.
  - Missing categories: on-spell (ability lands; Luden's), on-cc (Aftershock), on-crit, on-death/takedown (2v2), on-heal/shield (Aery).
  - The trigger filter needs damage tags and damage types besides slots: spell effects react to ability damage (including Darius W and Vayne Q attacks), Black Cleaver to physical damage.
  - `on_cast` fires at the start of the cast time (Sheen's wiki notes; owner agreed it fits everywhere). `on_attack` still fires at the end of the windup.
- **Pets (built):** a pet is its own actor, not a buff of its owner.
  - **Actor ids:** `Actor` is a validated string: the team first, then the path to the unit (`blue`, `red`, `blue.tibbers`, `blue.ghoul#2`). Later `blue.top` and `blue.top.tibbers` fit the same pattern. The owner is stored on the pet, not read from the id.
  - **Definition:** an ability lists `pets` (name, duration, stat formulas, attack, passive). Stat formulas use the rank of the summoning ability and read the owner with `owner_` (`owner_ap`). The pet's passive is the normal `Passive` model; the owner also knows the pet's buffs, so Annie's stun can enrage Tibbers. A pet's buff always runs as the pet (its stats, `owner_`, its rules), whoever applies it; without a pet out it isn't applied. The pet has no abilities: `rank_q` … `rank_r`, `cooldown` and `cooldown_multiplier` are its owner's, and the inputs of its passive belong to the owner's scenario (the combo sets them for the owner, `for_each` reads them there). A pet needs an `attackspeed` stat above 0 (DataError otherwise). Everything scales live unless the pet snapshots: `snapshot` lists stats evaluated once at the summon (ghouls' max health), `snapshot_owner` fixes the owner's stats and level for all its formulas (Tibbers; see decisions "Pet snapshots").
  - **Base stats from CommunityDragon:** a pet names its own CDragon character (`Pet.character`, e.g. `annietibbers`), and the loader stores that character's record in the loader-owned `Champion.pet_records` (health, AD, armor, MR with their growth, movement speed, range, attack speed, windup, missile speed). A stat without a formula comes from the record, its growth linear in the owner's level; `PetAttack.windup`/`missile_speed` override the record's when entered. The record is often a placeholder where the summoning ability calculates the real value (Tibbers' health, see decisions "Pet stats from CDragon").
  - **Behaviour:** `PetCharacter` (simulation/pet.py) reuses `Character` and replaces only stats, attack speed (no ratio: bonus attack speed scales the base), windup, the attack rule and penetration (the owner's, confirmed for Tibbers). On summon its `on_start` rules fire and it attacks the owner's enemy on its own until it expires. On expiry its buffs end, including debuffs it put on others.
  - **Expiry:** rules of an expired pet don't run anymore, so an attack still in flight misses (the owner's decision; not checked in game).
  - **Tibbers:** stats from the wiki's templates (health per level from level 6, armor/MR `5 * level`, the rest by R rank). Enrage is a buff with 5 stacks, one removed per attack; the attack speed formula indexes a list with the remaining stacks (1.736 → 0.739, then 0.625). The aura is a buff on Tibbers hitting `enemy` (ticks every 0.25 s, 180 ticks); 1v1 assumes the enemy stays within 350 units. Windup 40 % from CommunityDragon's own Tibbers character (`annietibbers`: 30 % shifted by +0.1; the wiki has none, 20 % was assumed before); the test group still enters it by hand. Left out: the enrage movement speed, Ghosted, Recovery, Revenge.
  - **Enrage duration:** the wiki's 3 s is rounded; in ticks the enrage lasts until the 5th attack starts (92 ticks = 3.036 s), and an attack starting on a buff's end tick still gets the buff (the owner's observation in game). It stays time-based, so a stun on Tibbers would let it run out earlier.
  - **Not yet:** the enemy attacking or killing the pet, recast/moving (Annie R stage 2), Tibbers' revenge on Annie's death (`on_death`), clones that copy the owner.
- **End of the simulation (built):** the backend simulates until the last effect, at most 60 s after the start of the last action (`MAX_SECONDS_AFTER_LAST_ACTION`; no endless effect is known yet). The response carries `last_action_tick` and `deaths` (actor → tick at which its health first reached 0); the simulation goes on after a death so the overkill stays visible. The frontend shows 10 s after the last action, with "+10 s" and "All" buttons, and marks deaths with a dashed line. Pet results count for their team (first part of the actor id).
- **`bearer`:** introduced for Vayne W, confirmed with Darius (`on_interval` uses the bearer as `target`). Triggered buff rules now also get the bearer.
- **Percent penetration from several sources:** armor and magic pen percent stack multiplicatively, see `MULTIPLICATIVE_STATS`. Percent stats are stored as fractions (0.3, not 30); the loader already divides by 100.
- **`Displace(distance)`:** Vayne E pushes the target 475 units back, which changes the travel time of later projectiles. Build it once the distance comes from the request (Phase 5); today it is always 0.
- **Vayne simplifications:** the wall's distance is the input `wall_distance` (the stun comes `wall_distance / 2000` after the hit); the Q dash can be shortened by terrain (minimum unknown, we use the full dash).
- **Scraper or manual entry?** The old data had 75/127/179/231/283 for Vayne's wall damage (really 75/127.5/180/232.5/285) and Vayne R's bonus AD as true damage. Check when we get to the scraper (Phase 3).
- **Night Hunter** (Vayne passive, bonus movement speed while facing an enemy): a passive stat behind the yes/no input `night_hunter` (default yes), since the simulation doesn't know where she faces. It matters: the Q dash time uses `movespeed`, and items may scale with movement speed. Final Hour's 90 replaces the 30 via `stacks_final_hour`.
- **Not modelled for Vayne:** Silver Bolts resetting on a new target (irrelevant in 1v1).
- **Damage tags:** decided to follow the engine tags from the wiki's Damage page (BasicAttack, ActiveSpell, AOE, Periodic, Proc, Pet, Item, OnHit, …) when the first item/rune reacts to tags; see docs/league-mechanics.md. Until then: `dmg_type` is a list of the wiki's damage tags (Aatrox Q is ability *and* area damage), defaulting to `["Ability damage"]`. The wiki's "Spell damage" is the old name for "Ability damage". The wiki's per-damage properties (`ApplyLifesteal`, `ApplyOmnivamp`, `TriggerOnHitEvents`) are not stored; the simulation derives them from the tags. Rare exceptions (Aatrox passive: proc damage with lifesteal) get handled when a test needs them.
- **Extra tags on attacks:** Vayne's Q-empowered attack is tagged basic *and* ability damage. For now the bonus damage of Tumble and Crippling Strike carries both tags, so life steal heals from it (owner tested Vayne Q in game); the attack's own damage stays basic. Planned solution for the whole attack: a buff field `attack_dmg_type: list[DamageType] = []`. When an attack is created, it adds the tags of the attacker's own active buffs (only buffs that set the field; target buffs never count). Build it when an item/rune reacts to the difference (e.g. Liandry's); nothing in the test group does. Darius W is the same case (the whole attack is also ability damage); that a spell shield blocks all of it is a Darius-specific rule, deferred too.
- **Trigger filters:** only `source` so far. Add keys when a test group member needs them (Black Cleaver: physical damage only).
- **Inputs (decided):** containers (passive, ability, later items and runes) declare `inputs` (name, default, min, max, description, choices; `min` and `max` are formulas in the container's context, so Jinx E's step-in time reads `GrenadeArmTime`). The request's scenario overrides the defaults; unknown names or values out of range are errors. Formulas read inputs by name (`terrain` on Vayne E, `pyromania_start` on Annie's passive). The UI can build its fields from the declarations later.
- **Conversions (built):** a modifier with `conversion: true` is evaluated while all conversion modifiers are switched off, so Vladimir's two bonuses don't feed each other. Percent modifiers (`mode: percent`, Rabadon) still raise NotImplementedError. Health from a conversion raises only the maximum, not current health (Crimson Pact, wiki; `Character.follow_max_hp`).
- **`cooldown` (built):** formula variable with the cooldown of the formula's slot in seconds, after haste and per-slot reduction. Vladimir's Crimson Rush stack comes with a rule `delay: cooldown` after each Transfusion. `cooldown_multiplier` is the factor alone (Riot's `CooldownMultiplier`, e.g. Miss Fortune's Love Tap refund); a `cooldown` formula never uses it, since the Character applies it on top.
- **Damage amplification (built):** stat `damage taken percent` on the target, applied after resistances; several sources multiply. True damage is not amplified (wiki, Hemoplague).
- **Damage dealt (built):** two stats on the dealer, all sources add up (wiki, since V26.09), the factor never goes below 0. `damage dealt percent` changes physical and magic damage (Exhaust `-0.35`, Liandry's Suffering), `all damage dealt percent` true damage too (Press the Attack). Summoner spell damage ignores both (Ignite, Smite). Taken when the damage lands, like penetration. A pet has its own stats, so the owner's modifiers don't reach it.
- **Damage block (built):** `Buff.damage_block` is a flat reduction after resistances and percent modifiers, before shields, never below 0 (Bone Plating). Each incoming cast instance is reduced once and uses up one stack; the buff ends with its last one. With `against_trigger` it works only against the counterpart of the event that applied it (the champion whose damage triggered Bone Plating; a pet is another actor), or anyone if the buff applied itself; without it, against everyone. Bone Plating's trigger: `on_damage_taken` with `dealer_champion == 1` and `health_damage > 0` (shielded damage doesn't trigger it). DoT ticks carry their applying cast, so only the first tick is reduced *(unverified)*.
- **`Invulnerable` (built):** a status; every damage to the bearer is dropped before anything else, DoTs already on it and executes too, so there is no result, no vamp and no on-damage trigger. On-hit and `on_get_hit` still run, since they belong to the attack (Thornmail reflects off Kayle R). `Stasis` counts as invulnerable and untargetable (wiki), so Zhonya's needs neither status on top.
- **Costs (built):** `cost` + `cost_resource` (none / health / mana / energy) are checked when the cast starts and paid when it ends (an interrupted cast costs nothing; the payment is a `PayCost` rule put in front of the stage's rules). The action `PayCost(resource, amount)` also pays during an effect (Tides of Blood's charge). Results have the type `Cost` and a `resource`. Without enough resource the action waits for regeneration; a cost that can never be paid (more than the maximum, no regeneration, wrong resource) is an error. A health cost can't kill (Dr. Mundo). Open idea for the frontend round: report in the response which action waited and how long, since silent waiting changes the combo.
- **`Lock(duration, exceptions)` (built):** the owner can't attack or cast, except the listed slots (Sanguine Pool: summoners and items; the Tides of Blood charge also allows W). Reuses the windup lock.
- **`Untargetable` (built):** a status; only debuffs already on the target keep ticking (the rule comes from a buff whose bearer is the target). Everything else from the enemy misses: attacks, abilities, delayed bursts and auras.
- **`slowed_while` (built):** while one of the listed buffs is on the bearer, the buff's time runs at `rate`; the end is recomputed (rounded up to whole ticks) whenever such a buff starts or ends. Crimson Rush drains at 25 % in Sanguine Pool and while charging Tides of Blood; stasis comes with Zhonya's.
- **Channels (built):** a stage's `channel` starts when the cast time ends and locks the caster for its `duration` except its `exceptions`; the stage's plain rules land at its start, `on_channel_end` rules at its end (the simulation queues a `ChannelEnd` like a `DashEnd`). A CC that breaks it (league-mechanics "Crowd control") cancels the cast's pending rules and runs the `on_channel_interrupt` rules; with `release` the `on_channel_end` rules land at once instead. Both read `channeled`. A cooldown that counts from the channel's end (not `cooldown_starts_on_cast`) starts at the break, and the next action's `delay` counts from the channel's end or break; for a slot in `exceptions` it counts from the channel's start (E, W with a delay of 0.5: the pool 0.5 s into the charge), also after a break. Tides of Blood is a channel of the charge time (an ability input) with `release`: its bolts read `min(channeled, 1)`, its interrupt rules end the health cost. Q and R ending the charge early (the caster's own action) are not modelled: the next action in the combo starts at the release. The bolts fly at 4000, so a Hemoplague cast at the release lands first and amplifies them.
- **Default distance (decided):** 100 units edge to edge, close enough for melee attacks; projectiles still have travel time. Hitboxes: decisions "Distance and hitboxes".
- **Summoner spells (built):** `Character(..., summonerspells=[...])` puts them in the slots S1/S2 like abilities at rank 1; summoner haste instead of ability haste; silence doesn't block them. Not passed in from the route yet (Phase 2 list). Ignite: a debuff on the target (5 ticks 1 s apart, the first right away) plus the status `Grievous Wounds` for 5 s, so Cleanse can later remove the damage while the healing reduction stays (wiki). Cleanse (built): buffs have `tags` (Ignite's debuff is a `summoner_debuff`); the action `Cleanse(target, statuses, buff_tags)` removes the listed status types and tagged buffs, the lists live in the data so QSS or Mikael's can differ; abilities with `usable_during_cc` ignore stuns, silences and airborne, only suppression and stasis block them. Grievous Wounds isn't in Cleanse's list (wiki); adding it would be one list entry.
- **Origin of results (built):** every result has `origin` (kind / name / buff): champion parts by slot (`ability / Q`, `passive / passive / hemorrhage`, `attack / BA`), summoner spells, items and runes by name (`summoner / Ignite / ignite`), `regen / health`. Pets belong to the ability that summoned them (`ability / R / tibbers_aura`); the result's `actor` tells the pet apart. `Character.origin(slot, buff)` builds it, so nothing new travels through the rules. `source` stays until the frontend uses `origin`. The basic attack slot is `ba` in the request too (renamed from `aa` in the cleanup block).
- **Resources and regeneration (decided, after Vladimir, before Ignite):** HP, mana and energy regenerate over time; Ignite's Grievous Wounds also cuts regeneration.
- **`elapsed`:** seconds on the buff's own clock since its last (re)application, the same clock as `elapsed_<buff>`: a refresh restarts it, a slowed buff (`slowed_while`) counts slower, an endless buff counts real seconds. Available in buff stat formulas and buff rules (Annie's decaying Molten Shield speed). The interval rhythm keeps counting from the first application (`BuffInstance.start`; `applied` is the last one). The simulation tells each character the current tick (`current_tick`); the character still never schedules anything itself.
- **Shield and buff:** Molten Shield's reflect buff lasts as long as the shield (3 s) but doesn't end when the shield breaks. Fine in 1v1 (the first hit always meets the shield); with several enemies the buff should end with the shield.
- **Recasts (built):** the next cast of a slot uses the next stage while it is inside that stage's `recast_window` and not before its `recast_delay` (both in seconds after the previous cast's start, so they include its cast time); a pending recast ignores the cooldown. After the last stage, or when the window runs out, the ability starts over. A stage with `usable_during_casts` ignores the cast times of other abilities and attack windups (not its own cast time, and not dashes, channels or `Lock`s); its action's `delay` then counts from that cast's or attack's start, and the action after it still waits for the end. The attack goes on. With `recast_window_from: first` every window counts from the first cast instead (Ahri R's 15 s for both recasts); `recast_delay` still counts from the previous one. Only the first stage starts the cooldown (Riven Q: 13 s from the first cast, `cooldown_starts_on_cast`; Riven R: after the buff, `cooldown_starts_after`). Wind Slash doesn't end Blade of the Exile (owner). A stage can have its own `cast_time` (`None` = the ability's). `cooldown_from` says which casts start the cooldown: `first` (default), `each` (every cast restarts it: Aatrox Q, Udyr) or `last` (the last recast, or the end of the pending window: Akali R, Yone E; while a recast is pending the cooldown is set to the window's end plus the cooldown, which is exact if the window runs out).
- **Snapshot stats (built):** `StatModifier.snapshot` on a buff is evaluated once when the buff is applied or refreshed, without the buff's own snapshot values (Riven R: `0.2 * ad` fixed at the cast). When the buff loses stacks (`stack_decay`, `RemoveBuff`), the snapshot scales by the stacks left.
- **Assumptions (built):** abilities and passives have `assumptions: list[str]` for what we assumed where data is missing, meant to be shown to the user. Every literal number in a hand-made formula needs one with its source (wiki, tooltip text, measurement). A measurement or note that only confirms what the data already gives gets no line (owner). Design decisions that hold for everything stay in docs/league-mechanics.md.
- **Veigar (built):** Phenomenal Evil is an unlimited, never-ending buff (`ap = stacks`); the `veigar_stacks` input sets the start stacks through an `on_start` rule. Every ability hit gives a stack through an explicit `ApplyBuff` in the ability's rule (Event Horizon too, without damage); a separate "ability hits" trigger waits for Luden's. Dark Matter's cooldown drops 10 % per 50 stacks in steps (`floor`, owner-confirmed). Missiles can accelerate (`acceleration`, `max_speed` on the rule; `travel_time` in simulation.py). Event Horizon has the outcomes `hit` (stuns as soon as the cage stands) and `miss`. Takedown and Q kill stacks wait for 2v2. Rule delays after a cast time round twice (Dark Matter lands at tick 38 instead of 37), accepted.
- **Items (built with Sheen):** items take the slots I1–I6 in list order, like summoner spells S1/S2. Their passives are collected like abilities (rules, buffs, stats, inputs) with rank 0, and results get the origin `item / <item name> / <buff>`. A `unique` passive is a shared named effect: several items with a passive of the same name give it once (two Spellblade items). Item groups from `limitations` ("Limited to 1 Spellblade item") belong to item picking (ROADMAP Phase 5). `Passive.static_cooldown` is gone; the scraped value stays in `raw_stats`, real cooldowns are rules or buffs.
- **Thornmail (built):** Thorns reflects with `on_get_hit` (damage tag `Reactive damage`, no missile); Grievous Wounds only on champions via the formula variable `is_champion` (0 for pets), Tibbers takes the damage (owner). The owner's penetration counts for the reflect like for any of their damage (Annie's R pen).
- **Blade of the Ruined King (built, replaces Kraken Slayer):** on-hit rules (`on_hit`, `on_get_hit`) run in the same step as the attack, so their formulas see the target before the attack's damage (Mist's Edge reads current health; owner-confirmed); with a delay or speed they are queued as before. Formula variable `ranged` (champions by `range_type`, pets by missile speed) for melee/ranged values, written as `0.06 if ranged else 0.09`. Life steal (`life steal percent`) heals from damage tagged `Basic damage` or the new `On-hit damage` (Mist's Edge, Spellblade), after all damage of the tick, so Thornmail's Grievous Wounds already reduce the first attack; heals have the origin `vamp / life steal`. Clawing Shadows: a new stack refreshes the 6 s, no stacks during the 15 s cooldown, checked on the hit (owner).
- **Crits and The Collector (built):** `Action.crit` (None = expected value `1 + chance × (2 − 1)`, True/False picks it per attack; the UI threshold and the probability of k crits are Phase 5). A damage crits only with `can_crit`: the attack itself and Crippling Strike's bonus yes, Tumble's bonus no (owner; Volibear Q can't either), on-hit damage never. The attack's choice travels with its on-hit rules (`RuleEvent.crit`). Crit damage is a constant 200 % until an item changes it (Infinity Edge). Death is an `on_damage_dealt` rule with `health_damage > 0` (owner: only damage to health executes, not damage to a shield) and the new `Execute` action, which takes the remaining health past shields. Every damage of the owner counts, the bleed too (owner).
- **Item actives (built with Hextech Gunblade):** an item's `active` runs like an ability in the item's slot (I1–I6 by item order, rank 1, like summoner spells); a slot without an active is an error. Results name the active: `item / Hextech Gunblade / Lightning Bolt` (a rule without trigger and outside a buff comes from the cast). The cooldown ignores ability haste; only item haste would shorten it, and nothing gives that today. Actives wait for cast times and locks like abilities (wiki: no item actives during a cast time; see ROADMAP Phase 3 for animations). Omnivamp heals from all damage of the owner except summoner spells (Ignite, Smite), with the origin `vamp / omnivamp`, next to life steal on attacks.
- **Black Cleaver** moved out of the test group (owner): armor reduction and a damage-type trigger filter only add to the format, so they can wait for data entry.
- **Runes (step 1 built):** `Character(..., runes=[...])`; each rune (stat shards too) gets a slot `rune1`–`rune9` (not an action, it only names the container), its passive is collected like an item passive, results get `rune / <name> / <buff>`. `Champion.adaptive_type` (physical/magic) breaks adaptive force ties; see docs/league-mechanics.md. Conqueror step 1: on-hit stacks (melee 2, ranged 1), adaptive force per stack.
- **Cast instances (built with Conqueror):** every action (attack, cast, item active, summoner spell) and every pet attack is a new cast instance (`RuleEvent.cast`). Everything that follows from it shares it: on-hit and on-cast rules, the rules a cast queues, buffs it applies and their interval ticks (a refresh by a new cast takes the new one), on-stack rules, a summoned pet's start rules (Tibbers' aura belongs to R), damage results and the rules they trigger (The Collector's execute). `Rule.cast_cooldown` gates a rule per (owner, rule, cast instance, target).
- **Damage tags in rules (decided instead of filter lists):** damage-triggered rules see `tag_<tag>` variables, so "neither basic nor non-pet proc damage" is the condition `tag_basic == 0` and `tag_proc * (1 - tag_pet) == 0`. A pet's damage always carries `Pet damage` and fires `on_damage_dealt` for its owner too (owner: Tibbers' aura and attacks trigger The Collector). Tibbers' attacks are basic damage (fixture fixed).
- **Conqueror (built):** (its `cast_cooldown` is 0 while Garen's `judgment` runs: every spin stacks, measured 16.24, though the spins are one cast for Electrocute) stacks and the heal are `on_damage_dealt` rules; the heal rule comes first, so the hit that brings the 12th stack doesn't heal yet (owner). Edge case: an on-hit part of that same hit (a second damage result) already heals. Only gaining stacks refreshes them, a cast's later ticks and hits don't (measured 16.24, Malzahar E, Ahri Q). Proc damage gives none, but Ignite's cast gives 2 stacks (measured 16.24): an `on_debuff_dealt` rule with `filter: {source: [s1, s2]}` and `status_grievous_wounds`.
- **Electrocute (built):** new trigger `on_debuff_dealt` (a status or a DoT, i.e. a buff with an interval, applied to an enemy) with the variables `cc`, `dot` and `status_<type>`. The `cast_cooldown` gate is per container (owner, slot, cast instance, target), so Electrocute's damage and debuff rules give one stack per cast together. New comparisons `Greater or equal` / `Less or equal` pick the damage type (physical only if the AD part is bigger; a tie is magic, wiki). The delayed strike is a buff with one interval tick at its end, because a rule's conditions are checked when it runs, not when it is queued. Tibbers' attacks stack it (pet damage).
- **Urgot W (built):** on-hit comes from the damage tag (owner's idea): basic damage from a rule that isn't itself an on-hit rule applies on-hit (attacks, pets' attacks on their own rules, Purge's shots, later Ezreal Q). New action `Attack(target, amount, can_crit, on_hit_factor, attack_speed)`: an attack an ability makes on its own, with its own cast instance, on-attack and on-hit effects (`on_hit_factor` scales their damage, Purge 0.5; not damage with `ignores_on_hit_factor`, like his passive's shotgun). Like a basic attack it starts at once, launches after the champion's windup share of `1 / attack_speed` (on-attack fires then) and flies with the attack missile; a shot in flight still hits after Purge is turned off (owner: shots are modified basic attacks). It doesn't touch the attack timer. `Buff.blocks` lists slots that wait while the buff is active (no manual attacks during Purge). The rank 5 toggle is a recast stage with `recast_window` `inf`; a buff with an interval but no duration ticks until removed; `cooldown_starts_after` with such a buff waits until it is removed. `Action.delay` (seconds after the previous action) lets a combo wait, e.g. Purge for three shots. Urgot's passive assumes one leg faces the target, with a cooldown buff (possible later: an input for how many legs do).
- **Forms (built with Nidalee):** `Champion.extra_abilities` holds more abilities (`ExtraAbility`: `key`, `rank_from`, `spell`), placed in the internal slots `x1`–`x9`, so cooldowns, ranks, formulas and origins work per ability (each form has its own cooldowns). `spell` names the form's own CDragon spell (`Takedown`), whose values the loader keeps current like a slot's: they are bare in the extra's formulas (`cooldownTime`), while numbers that live in the ranking slot's spell stay references (`r.TakedownBaseDamage`). `Buff.replaces` (slot -> key) points a key press to an extra ability while the bearer's own buff is active; the request keeps sending Q/W/E/R, the simulation resolves the slot before waiting, and again whenever a swap lands during the wait (a delayed `ToggleBuff`: Aphelios' Phase lands after 0.25 s, and a Q pressed meanwhile takes the new weapon instead of waiting for the old one's cooldown). `Buff.range_type` overrides melee/ranged (the cougar's attacks have no missile, `ranged` is 0). New action `ToggleBuff`. `Ability.counts_as_cast = False` skips on-cast effects (the form swap doesn't grant Spellblade); `Stage.counts_as_cast` overrides it for one cast (Lux E's detonation). The form swap doesn't reset the attack timer (owner); both forms have the same attack speed, the same windup is assumed. Hwei's subcasts fit the same pattern (a short buff that replaces Q/W/E). An extra ability's origin is named by the key it sits on, with its key as the third part: `ability / Q / takedown`, `ability / E / swipe` (owner).
- **Nidalee's Hunt (built):** Javelin Toss and Bushwhack (outcome `hit`, step-in time per cast, from 1.5 s when it is armed) mark the target with `hunted`, `hunted_takedown` and `hunted_pounce`, so the first Takedown (+30 %) and the first Pounce (cooldown at most 3/2.5/2/1.5 s) each use the Hunt once; in human form a Hunt resets Aspect of the Cougar. New formula variable `distance` (the simulation's distance); Javelin Toss grows linearly over the 775 units beyond 525, center to center (`center_distance`; measured, the wiki says no steps), at most 225 %. Pounce leaps 750 instead of 375 at a Hunted target (the dash formulas see the target). Pounce at a Hunted target extends Hunted by 1.5 s up to 4 s (wiki). Not modelled: Prowl.
- **Per-cast and list inputs (built):** `Input.per_cast` inputs are chosen per cast in `Action.params` (Tides of Blood's charge, Bushwhack's step-in time); the scenario value stays the default for every cast. The cast's rules and the buffs it applies (duration, interval, interval rules) see them. `Input.many` inputs are lists; `Rule.for_each` runs a rule once per value with the variable `each` (Nidalee's traps placed before the fight, later Teemo's shrooms).
- **Last DoT tick:** today it deals the full tick damage. Check whether that matches League.
- **Deferred until a champion needs it:** `on_expire` (Zed R, Sion W), `on_takedown` plus extending a buff's duration (Vayne R +4 s, resets like Darius R; only matters with more than one enemy, so together with 2v2), a free `data` field on buff instances (Zed), more champions than blue/red (2v2).
- **Stat enum cleanup:** pseudo stats like `target's armor` or `units` only serve the scraper. Clean them up when the scraper is changed.
- **Attack timing:** the windup locks the attacker; after it, abilities may start at once (the rest of the animation is skipped), while the next attack waits for the full attack time. A CC landing during the windup cancels the attack (no hit, no on-attack rules, the attack timer resets), and the combo's attack starts over after the CC, without its `delay` (league-mechanics "Crowd control": which CC, uncancellable windups). Cancelling it by the player's own command isn't modelled; `windup_cancel` lets slots start during the windup while the hit still lands.
- **Dashes (built):** a stage's `dash` starts when the cast time ends and lasts `distance / speed` (formulas with the target, Vayne Q: 300 at `500 + movespeed`, Pounce reads `target_stacks_hunted_pounce`). Meanwhile the owner is locked except the dash's `exceptions` (Vayne R during Tumble; Riven, Nidalee and Urgot can cast during theirs too). Stage rules with trigger `on_dash_end` run on arrival (Pounce's damage, Tumble's empowered attack), the others at the dash's start (Riven E's shield). The simulation queues a `DashEnd` event like `BuffEnd`, and `on_dash_end` also fires for buffs and passives of the owner. Root and Ground make a dash stage wait (wiki, Dash: "Dash abilities cannot be cast while under the effect of ground or root"); a dash already under way goes on. Airborne landing during the dash stops it: the `DashEnd` leaves the queue, so the arrival rules never run (Poppy W, knockdowns and the listed root-stopped dashes not yet). Distance changes (the dash moves the owner) wait for real distances in Phase 5.
