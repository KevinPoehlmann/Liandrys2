# Measuring in the Practice Tool

For every question about timing or damage that the wiki and CommunityDragon leave open. Claude fills in the plan and the simulated values, the owner plays it and fills in the table.

## Rules

- **Record at 60 fps** (or a replay in slow motion) and step frame by frame. ±1 frame is about 0.017 s, finer than a server tick (0.033 s).
- **Ticks:** an effect lands on the first tick at or after its time, so 0.25 s shows as 0.264 s.
- **Start** is the first frame of the cast or attack animation. **Effect** is the first frame of the damage number, the debuff icon or the missile leaving the hand.
- **Note when the cast bar disappears** if there is one: that is the end of the lock (CommunityDragon's record), and the effect can come earlier.
- **Buff icons and the stats panel lag** by up to 0.264 s (the buff update). Prefer a damage number over an icon.
- **Keep travel time out:** target dummy close by, unless the flight is what is measured. Then note the distance ("max attack range" is easy to repeat).
- **To measure a lock, queue a spell:** a spell pressed during a cast starts 0–1 frame after its end. Attacks aren't queued, so a gap of 0.1–0.2 s before an attack is the click, not a lock.
- **Turn off ability indicators** when it matters how fast something is cast (recasts, Sylas' stolen ultimate).
- **Three runs**, more if they differ by over 0.05 s.
- **Control run:** the same clicks without the thing in question (without the item, the buff, the first cast). If it shows the same gap, the gap has another cause.

## Template

Copy it into the chat, one per question. Nothing stays "default": what doesn't matter gets "any".

```
Question:      what is unclear, and where it goes (field, rule or section)
If X / if Y:   which result means what, with the simulated value of each

Patch:
Champion:      name, level, ability ranks
Attack speed:  from the stats panel
Build:         items, runes (or none)
Target:        dummy or champion; health, armor, MR if damage is measured
Distance:      close / max attack range / units
Indicators:    on / off

Clicks:        1. ...
               2. ...  (when: "as soon as ...", "during the cast of ...")
Start frame:   what to look for
Effect frame:  what to look for
Control run:   the same clicks without ...

| Run     | Start (s) | Effect (s) | Difference | Simulated | Damage / notes |
|---------|-----------|------------|------------|-----------|----------------|
| 1       |           |            |            |           |                |
| 2       |           |            |            |           |                |
| 3       |           |            |            |           |                |
| Control |           |            |            |           |                |
```

## Where the result goes

- It holds beyond one object: [league-mechanics.md](league-mechanics.md), marked *measured* with the patch.
- It only confirms the data: not into `assumptions`, those hold only what we assumed or added.
- It differs from the data, tooltip or wiki: the object's `assumptions`.
- It changes how something is built: [decisions.md](decisions.md).
