<template>
  <div>
    <div class="toolbar">
      <div class="end">
        <template v-for="actor in actors" :key="actor">
          <!-- The compared side has a pill per variant; picking one shows its fight. -->
          <template v-if="actor === comparedSide">
            <button v-for="f in comparisons" :key="f.key" class="pill flex items-center gap-1"
                    :class="{ on: view.actor === actor && f.active }" @click="chooseFight(actor, f)">
              <img v-if="f.icon" :src="f.icon" class="icon tiny" alt="">{{ f.name }}
            </button>
          </template>
          <button v-else class="pill flex items-center gap-1"
                  :class="{ on: view.actor === actor, pet: actor !== teamOf(actor) }" @click="choose(actor)">
            <img v-if="actor === teamOf(actor) && champions[teamOf(actor)].icon" :src="champions[teamOf(actor)].icon!"
                 class="icon tiny" alt="">{{ actorName(actor, names) }}
          </button>
        </template>
      </div>
      <span class="seg">
        <button v-for="(label, mode) in MODES" :key="mode" :class="{ on: options.mode === mode }"
                @click="options.mode = mode">{{ label }}</button>
      </span>
      <div class="end">
        <label v-if="options.mode === 'taken'" class="note flex items-center gap-1">
          <input v-model="options.mitigated" type="checkbox"> Mitigated
        </label>
        <span class="seg ml-auto">
          <button v-for="(label, group) in groups" :key="group" :class="{ on: options.group === group }"
                  @click="options.group = group">{{ label }}</button>
        </span>
      </div>
    </div>

    <table v-if="response && rows.length" class="compare">
      <thead>
        <tr><th />
          <th v-for="(tile, i) in shownTiles" :key="i" class="note">{{ tile.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.key" :class="{ on: row.active }" :title="row.active ? undefined : 'Show this variant'"
            @click="emit('show', row.key)">
          <td>{{ row.name }}</td>
          <template v-if="row.tiles">
            <td v-for="(tile, i) in row.tiles" :key="i" class="v">{{ tile.value }}</td>
          </template>
          <td v-else :colspan="shownTiles.length" class="note">{{ row.note }}</td>
        </tr>
      </tbody>
    </table>
    <div v-else-if="response" class="tiles">
      <div v-for="(tile, i) in shownTiles" :key="i" class="tile">
        <div class="v">{{ tile.value }}</div>
        <div class="note">{{ tile.label }}</div>
      </div>
    </div>

    <!-- With the totals, the legend doubles as the chart's table. -->
    <div v-if="chart" class="legend">
      <span v-for="{ key, total, color } in legend" :key="key" class="entry"
            :class="{ clickable: slotOf(key), on: slotOf(key) && slotOf(key) === withoutSlot, unused: total === 0 }"
            :title="slotOf(key) ? itemTitle(key) : labels[key].title" @click="pickWithout(slotOf(key))">
        <span v-if="labels[key].icon" class="badge" :style="{ background: color }">
          <span class="letter">{{ labels[key].letter }}</span>
          <img :src="labels[key].icon!" :alt="labels[key].title">
        </span>
        <svg v-else width="20" height="20"><rect width="20" height="20" rx="4" :fill="color" /></svg>
        <template v-if="itemSplit">
          {{ labels[key].text }} <b>{{ round(itemSplit.rates[key]) }} {{ rateUnit }}</b>
          <span v-if="perGold(key, itemSplit.rates[key]) !== null" class="pergold">
            {{ signed(perGold(key, itemSplit.rates[key])!) }} / 1000 g</span>
        </template>
        <template v-else>{{ labels[key].text }} <b>{{ round(total) }}</b></template>
      </span>
      <span v-if="healthPaths">
        <svg width="14" height="10"><line x1="0" x2="14" y1="5" y2="5" class="healthline" /></svg>
        {{ actorName(victim!, names) }} health{{ healthPaths.shield ? ' + shield' : '' }}
      </span>
      <span v-for="line in comparePaths" :key="line.key">
        <svg width="18" height="10"><line x1="0" x2="18" y1="5" y2="5" class="compareline" :stroke-dasharray="line.dash" /></svg>
        {{ line.name }} <b>{{ round(line.total) }}</b>
      </span>
      <span v-if="withoutPath">
        <svg width="14" height="10"><line x1="0" x2="14" y1="5" y2="5" class="withoutline" /></svg>
        without {{ withoutName }} <b>{{ round(last(withoutLine!.totals)) }}</b>
      </span>
    </div>

    <div v-if="options.group === 'item' && response" class="items">
      <span v-if="contribution?.error" class="note">⚠ {{ contribution.error }}</span>
      <span v-else-if="!itemRows" class="note">computing the item values…</span>
      <span v-else-if="!itemRows.length" class="note">{{ names[side] }} has no items.</span>
      <template v-else-if="options.mode === 'taken'">
        <span class="note" title="Health and shields left at the fight's end, against the same fight without the item
(and its active). Items that strengthen each other count that in each, so the values don't add up.">
          Health left thanks to each item of {{ names[side] }}:</span>
        <button v-for="row in itemRows" :key="row.slot" class="itemchip" :class="{ on: row.slot === withoutSlot }"
                :disabled="row.value === null" :title="`${row.name}: ${row.error ?? 'click for the damage taken without it'}`"
                @click="pickWithout(row.slot)">
          <SourceLabel :icon="row.icon" :text="row.icon ? '' : row.name" :title="row.name" />
          <template v-if="row.value !== null">
            <b>{{ signed(row.value) }}</b>
            <span v-if="row.perThousandGold !== null" class="note">{{ signed(row.perThousandGold) }} / 1000 g</span>
          </template>
          <span v-else class="note">⚠ couldn't run</span>
        </button>
      </template>
      <template v-else>
        <span class="note" title="Per second of the combo (until its last action ends), so the time an item saves (attack
speed, haste, mana, tenacity) counts too. What all items add (the whole build against none) is split in proportion to
what each adds alone.">{{ rateUnit }} split by item · click an item for the total without it</span>
        <span v-if="!itemSplit" class="note">⚠ The fight without items couldn't run: {{ contribution?.response?.without_items?.error?.detail }}</span>
        <span v-for="row in itemRows.filter(r => r.error)" :key="row.slot" class="note" :title="row.error!">
          ⚠ {{ row.name }} couldn't run without it</span>
      </template>
    </div>

    <div class="plot" :class="{ stale }">
      <div class="labels">
        <div v-for="v in chart?.ticks ?? []" :key="v" class="ylabel" :style="{ top: `${y(v)}px` }">{{ round(v) }}</div>
      </div>
      <div ref="scroller" class="scroller" @scroll="onScroll" @wheel="onWheel" @mousemove="onHover" @mouseleave="onLeave">
        <div class="content" :style="{ width: `${scale.width}px`, height: `${HEIGHT}px` }">
          <svg :width="scale.width" :height="HEIGHT" class="block">
            <defs>
              <pattern id="mitigated" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="5" height="5" fill="var(--panel2)" />
                <line x1="0" y1="0" x2="0" y2="5" stroke="var(--muted)" stroke-width="2" />
              </pattern>
            </defs>
            <template v-if="chart">
              <line v-for="v in chart.ticks" :key="v" x1="0" :x2="scale.width" :y1="y(v)" :y2="y(v)" class="grid" />
              <path v-for="(d, k) in paths" :key="chart.stack.keys[k]" :d="d" :fill="chart.colors[chart.stack.keys[k]]"
                    class="area" />
              <path v-if="healthPaths?.shield" :d="healthPaths.shield" class="shieldband" />
              <path v-if="healthPaths" :d="healthPaths.line" class="healthline" />
              <path v-if="withoutPath" :d="withoutPath" class="withoutline" />
              <template v-for="line in comparePaths" :key="line.key">
                <path :d="line.d" class="compareline" :stroke-dasharray="line.dash" />
                <text :x="line.labelX" :y="line.labelY" class="comparelabel">{{ line.name }}</text>
              </template>
            </template>
            <template v-for="death in deaths" :key="death">
              <line :x1="x(death)" :x2="x(death)" :y1="TOP" :y2="HEIGHT" class="death" />
              <text :x="x(death) + 4" :y="TOP + 10" class="deathlabel">☠ {{ actorName(victim!, names) }} {{ toSeconds(death) }} s</text>
            </template>
          </svg>
          <p v-if="!chart" class="empty note" :style="{ width: `${scale.viewport}px`, left: `${axis.scrollLeft.value}px` }">
            {{ response ? 'Nothing to show for this combo.' : 'Add actions to the combo to see the damage.' }}
          </p>

          <div v-if="axis.hoverTick.value !== null" class="vline crosshair" :style="{ left: `${x(axis.hoverTick.value)}px` }" />
          <div v-if="axis.previewTick.value !== null" class="vline preview" :style="{ left: `${x(axis.previewTick.value)}px` }" />
          <div v-if="tooltip" class="tooltip" :style="{ left: `${tooltip.left}px` }">
            <b>{{ tooltip.seconds }} s</b> · total {{ round(tooltip.total) }}
            <div v-for="row in tooltip.rows" :key="row.key" class="flex items-center gap-1">
              <svg width="8" height="8"><rect width="8" height="8" rx="2" :fill="chart!.colors[row.key]" /></svg>
              <SourceLabel v-bind="labels[row.key]" /> {{ round(row.value) }}
            </div>
            <div v-if="tooltip.without !== null" class="vitals">without {{ withoutName }} {{ round(tooltip.without) }}</div>
            <div v-for="row in tooltip.compared" :key="row.name" class="vitals">{{ row.name }} {{ round(row.value) }}</div>
            <div v-for="row in tooltip.vitals" :key="row" class="vitals">{{ row }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, reactive, ref, watch } from 'vue'
import { type ActionType, type ContributionResponse, type Actor, type Origin, type Side, type SimulationResponse, SIDES, teamOf, toSeconds } from './api'
import { AXIS, useAxisScroller } from './axis'
import { type ItemEntry, type SourceInfo, imageUrl } from './catalog'
import { areaPaths, colorEntries, itemColors, kitColor, stepBand, stepLine, tiles, totalOnly, valueTicks } from './chart'
import { type ComparedFight, comparisonLines, comparisonRows } from './compare'
import { itemStack, itemValues, totalLine, valueAt } from './contribution'
import { type ChartOptions, type KeySource, KIT, actorName, chartActors, chartEntries, chartVictim, deathsOf, indexAt, keyRank, keySources, stack } from './series'
import { tickToX } from './scale'
import { otherSide } from './variant'
import { healthLine, snapshotAt } from './stats'
import SourceLabel from './SourceLabel.vue'

const props = defineProps<{
  response: SimulationResponse | null
  champions: Record<Side, { name: string; icon: string | null }>
  stale: boolean
  items: ItemEntry[]  // the patch's, for the names, icons and prices of the item values
  contribution: { response: ContributionResponse | null; error: string | null } | null  // null: not computed yet
  comparisons: ComparedFight[]  // every fight while a side compares its variants, else empty
  comparedSide: Side | null
  sourceInfo: (side: Side, origin: Origin) => SourceInfo | null
}>()

const emit = defineEmits<{ contribution: [side: Side | null]; show: [fightKey: string] }>()

const MODES = { dealt: 'Damage Dealt', taken: 'Damage Taken', healing: 'Healing & Shielding' } as const
const GROUPS = { ability: 'Abilities', type: 'Damage Type', item: 'Items' } as const
// Healing has no damage type.
const groups = computed(() =>
  options.value.mode === 'healing' ? { ability: GROUPS.ability, item: GROUPS.item } : GROUPS)
const TOP = 8
const PLOT = 190
const HEIGHT = TOP + PLOT + 4
const TOOLTIP_WIDTH = 170
// Like the mockup: the axis grows to show the health line only once the damage comes near it.
const HEALTH_RANGE = 1.4

type ActorSettings = Omit<ChartOptions, 'actor'>
const defaultSettings = (): ActorSettings => ({ mode: 'dealt', group: 'ability', mitigated: true })

// Each actor keeps its own mode and grouping, so switching to the other side and back finds the chart as it was.
const settings = reactive<Record<Actor, ActorSettings>>({ blue: defaultSettings(), red: defaultSettings() })
const chosen = ref<Actor>('blue')
const actors = computed<Actor[]>(() => (props.response ? chartActors(props.response) : SIDES))
// A pet that the changed combo no longer has falls back to its champion; the choice stays for when it's back.
const shownActor = computed(() => (actors.value.includes(chosen.value) ? chosen.value : teamOf(chosen.value)))
const options = computed(() => settings[shownActor.value])
const view = computed<ChartOptions>(() => ({ ...options.value, actor: shownActor.value }))

function choose(actor: Actor) {
  settings[actor] ??= defaultSettings()
  chosen.value = actor
}

function chooseFight(actor: Actor, fight: ComparedFight) {
  choose(actor)
  if (!fight.active) emit('show', fight.key)
}

const axis = inject(AXIS)!
const scale = axis.scale
const scroller = ref<HTMLElement | null>(null)
const { onWheel, onScroll, onHover, onLeave } = useAxisScroller(axis, scroller)

const x = (tick: number) => tickToX(scale.value, tick)
const last = (values: number[]) => values[values.length - 1]
const round = (value: number) => Math.round(value).toLocaleString('en-US')

const names = computed(() => ({ blue: props.champions.blue.name, red: props.champions.red.name }))
const shownTiles = computed(() => (props.response ? tiles(props.response, view.value, names.value) : []))
const rows = computed(() => comparisonRows(props.comparisons, view.value, names.value))
const lines = computed(() => (props.comparedSide ? comparisonLines(props.comparisons, view.value, props.comparedSide) : []))

// By item: the side of the chosen actor (a pet's are its champion's), asked only while it's shown.
const side = computed(() => teamOf(shownActor.value))
const itemsShown = computed(() => options.value.group === 'item')
watch([itemsShown, side], () => emit('contribution', itemsShown.value ? side.value : null), { immediate: true })

const itemsById = computed(() => new Map(props.items.map(item => [item._id, item])))
const itemName = (slot: ActionType, id: string) => itemsById.value.get(id)?.name ?? slot
const itemRows = computed(() => {
  const contribution = props.contribution?.response
  if (!props.response || !contribution) return null
  return itemValues(props.response, contribution, view.value, id => itemsById.value.get(id)?.gold ?? 0).map(value => {
    const item = itemsById.value.get(value.itemId)
    return { ...value, name: itemName(value.slot, value.itemId), icon: item ? imageUrl(item.image) : null }
  })
})
const itemSplit = computed(() => {
  const contribution = props.contribution?.response
  if (!itemsShown.value || options.value.mode === 'taken' || !props.response || !contribution) return null
  return itemStack(props.response, contribution, view.value, itemName)
})
const rateUnit = computed(() => (options.value.mode === 'dealt' ? 'DPS' : 'per s'))
const signed = (value: number) => (value > 0 ? '+' : '') + round(value)
const slotOf = (key: string) => itemSplit.value?.slots[key] ?? null

function perGold(key: string, value: number): number | null {
  const slot = slotOf(key)
  const gold = slot ? itemsById.value.get(itemRows.value?.find(row => row.slot === slot)?.itemId ?? '')?.gold ?? 0 : 0
  return gold > 0 ? (value / gold) * 1000 : null
}

function itemTitle(key: string): string {
  const alone = itemRows.value?.find(row => row.slot === slotOf(key))?.value
  return `${key}. Alone (the fight without it against the whole build): ${alone == null ? '—' : `${signed(alone)} ${rateUnit.value}`}. Click: the total without it`
}

// The chosen item's run as a dashed total line; it goes with the item values.
const withoutSlot = ref<ActionType | null>(null)
const pickWithout = (slot: ActionType | null) => { if (slot) withoutSlot.value = withoutSlot.value === slot ? null : slot }
const withoutRun = computed(() =>
  itemsShown.value ? props.contribution?.response?.items.find(run => run.slot === withoutSlot.value && !run.error) ?? null : null)
const withoutName = computed(() => itemRows.value?.find(row => row.slot === withoutSlot.value)?.name ?? '')
const withoutLine = computed(() => (withoutRun.value ? totalLine(withoutRun.value, view.value) : null))

// By item without a split (no items, still computing, or damage taken, whose item values are health) is one color.
function stackAndColors(response: SimulationResponse) {
  if (itemSplit.value) return { stacked: itemSplit.value.stack, colors: itemColors(itemSplit.value.slots) }
  const { group } = view.value
  const found = chartEntries(response, view.value)
  const { entries, colors } = group === 'item' ? totalOnly(found) : colorEntries(found, group)
  return entries.length ? { stacked: stack(entries, group === 'ability' ? key => keyRank(key, sources.value) : undefined), colors } : null
}

const chart = computed(() => {
  if (!props.response) return null
  const shown = stackAndColors(props.response)
  if (!shown) return null
  const { stacked, colors } = shown
  const top = Math.max(stacked.cumulative.reduce((sum, values) => sum + last(values), 0), ...(withoutLine.value?.totals ?? []),
    ...lines.value.map(l => last(l.line.totals)))
  const healthTop = health.value ? Math.max(...health.value.shield) : 0
  const ticks = valueTicks(healthTop <= top * HEALTH_RANGE ? Math.max(top, healthTop) : top)
  return { stack: stacked, colors, ticks, max: last(ticks) }
})

// An icon instead of a key's name where there is one; the name is its title. Damage taken comes from the other side,
// a heal or shield can come from either.
const sources = computed(() => (props.response ? keySources(props.response) : {}))
const dealer = computed(() => (options.value.mode === 'taken' ? otherSide(side.value) : side.value))
const LETTERS: Record<string, string> = { BA: 'A', passive: 'P', Q: 'Q', W: 'W', E: 'E', R: 'R' }

function kitSource(key: string): KeySource | null {
  if (!KIT.includes(key)) return null
  const kind = key === 'BA' ? 'attack' : key === 'passive' ? 'passive' : 'ability'
  return { side: dealer.value, origin: { kind, name: key, buff: null }, pet: null, shield: false }
}

// By ability the whole kit of the champion that deals the damage, so every ability keeps its place.
const legend = computed(() => {
  if (!chart.value) return []
  const { stack: s, colors } = chart.value
  const shown = s.keys.map((key, k) => ({ key, total: last(s.cumulative[k]), color: colors[key] }))
  const { group, mode } = options.value
  const dealerIsChampion = mode === 'taken' || shownActor.value === side.value
  if (group !== 'ability' || mode === 'healing' || !dealerIsChampion || !props.sourceInfo(dealer.value, kitSource('Q')!.origin)) return shown
  const kit = KIT.map(key => shown.find(entry => entry.key === key) ?? { key, total: 0, color: kitColor(key) })
  return [...kit, ...shown.filter(entry => !KIT.includes(entry.key))]
})

function labelOf(key: string) {
  const plain = { icon: null, text: key, title: key, letter: '' }
  if (itemSplit.value) {
    const icon = itemRows.value?.find(row => row.slot === slotOf(key))?.icon
    return icon ? { ...plain, icon, text: '' } : plain
  }
  if (options.value.group !== 'ability') return plain
  const source = sources.value[key]?.[dealer.value] ?? sources.value[key]?.[otherSide(dealer.value)] ?? kitSource(key)
  const info = source && props.sourceInfo(source.side, source.origin)
  if (!info) return plain
  const text = [source.pet, source.shield ? 'shield' : null].filter(Boolean).join(' ')
  return { icon: info.icon, text, letter: LETTERS[source.origin.name] ?? '', title: [source.pet, info.name, source.shield ? 'shield' : null].filter(Boolean).join(' ') }
}
const labels = computed(() => Object.fromEntries([...(chart.value?.stack.keys ?? []), ...legend.value.map(entry => entry.key)].map(key => [key, labelOf(key)])))

const y = (value: number) => TOP + PLOT * (1 - value / (chart.value?.max ?? 1))
const paths = computed(() => (chart.value ? areaPaths(chart.value.stack, scale.value.ticks, x, y) : []))
const victim = computed(() => chartVictim(view.value))
const deaths = computed(() => (props.response && victim.value ? deathsOf(props.response, victim.value) : []))
const health = computed(() => (props.response && victim.value ? healthLine(props.response, victim.value) : null))
const withoutPath = computed(() => {
  const line = withoutLine.value
  return line && chart.value ? stepLine(line.ticks, line.totals, scale.value.ticks, x, y) : null
})
// Named at the end of the line, where it stops rising.
const comparePaths = computed(() => {
  if (!chart.value) return []
  return lines.value.map(({ key, name, line, dash }) => ({
    key, name, dash, total: last(line.totals),
    d: stepLine(line.ticks, line.totals, scale.value.ticks, x, y),
    labelX: x(last(line.ticks)) + 4,
    labelY: y(last(line.totals)) - 4
  }))
})
const healthPaths = computed(() => {
  const line = health.value
  if (!line || !chart.value) return null
  const end = scale.value.ticks
  const shielded = line.shield.some((value, i) => value > line.health[i])
  return {
    line: stepLine(line.ticks, line.health, end, x, y),
    shield: shielded ? stepBand(line.ticks, line.health, line.shield, end, x, y) : null
  }
})

function vitals(response: SimulationResponse, tick: number): string[] {
  return SIDES.flatMap(side => {
    const s = snapshotAt(response, side, tick)
    if (!s) return []
    const shield = s.shield > 0 ? ` +${round(s.shield)} shield` : ''
    const pool = s.stats.resource === 'mana' || s.stats.resource === 'energy' ? ` · ${round(s.current_resource)} ${s.stats.resource}` : ''
    return [`${props.champions[side].name} ${round(s.current_hp)} HP${shield}${pool}`]
  })
}

const tooltip = computed(() => {
  const tick = axis.hoverTick.value
  if (tick === null || !chart.value) return null
  const { stack: s } = chart.value
  const index = indexAt(s, tick)
  const rows = s.keys.map((key, k) => ({ key, value: s.cumulative[k][index] })).reverse()
  const right = axis.scrollLeft.value + scale.value.viewport
  const left = x(tick) + 10 + TOOLTIP_WIDTH > right ? x(tick) - 10 - TOOLTIP_WIDTH : x(tick) + 10
  const line = withoutLine.value
  const without = line ? line.totals[line.ticks.filter(t => t <= tick).length - 1] : null
  const compared = lines.value.map(l => ({ name: l.name, value: valueAt(l.line, tick) }))
  return { left, rows, total: s.totals[index], seconds: toSeconds(Math.round(tick)), vitals: vitals(props.response!, tick), without, compared }
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.toolbar .pill, .toolbar .seg button { padding: 4px 12px; font-size: 13px; }
.toolbar .note { font-size: 13px; }
/* Equally wide ends center what's between them; an end with more in it than fits pushes it aside instead of overlapping. */
.end { flex: 1 1 0; min-width: max-content; display: flex; align-items: center; gap: 6px; }
@media (max-width: 700px) {
  .end { flex-basis: 100%; min-width: 0; flex-wrap: wrap; }
}
.icon.tiny { width: 16px; height: 16px; border-radius: 3px; }
.pill.pet { font-size: 12px; margin-left: -2px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 10px 0; }
.tile { background: var(--panel2); border-radius: 8px; padding: 8px 10px; }
.tile .v { font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; }
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; font-size: 13px; color: var(--muted); margin: 8px 0 6px var(--label); }
.legend span { display: inline-flex; align-items: center; gap: 5px; }
.legend .entry b { font-size: 15px; }
.legend .badge { height: 30px; gap: 0; padding: 1px; border-radius: 6px; }
.legend .badge img { width: 28px; height: 28px; border-radius: 5px; }
.legend .unused { opacity: .45; }
.legend .letter { width: 20px; justify-content: center; color: #111; font-size: 14px; font-weight: 700; }
.dark .legend .letter { color: #fff; }
.legend b { color: var(--text); font-weight: 600; font-variant-numeric: tabular-nums; }
.plot { display: flex; user-select: none; }
.plot.stale .content { opacity: .55; }
.labels { width: var(--label); flex: none; position: relative; }
.ylabel { position: absolute; right: 8px; transform: translateY(-50%); font-size: 10px; color: var(--muted); font-variant-numeric: tabular-nums; }
.scroller { flex: 1; min-width: 0; overflow-x: auto; overflow-y: hidden; scrollbar-width: none; }
.scroller::-webkit-scrollbar { display: none; }
.content { position: relative; }
.grid { stroke: var(--line); stroke-width: 1; }
/* The surface-colored outline leaves a gap between stacked areas, so neighbors stay apart without relying on hue. */
.area { stroke: var(--panel); stroke-width: 2; stroke-linejoin: round; }
.death { stroke: var(--red); stroke-width: 1.5; }
.healthline { fill: none; stroke: var(--red); stroke-width: 1.5; stroke-dasharray: 4 3; }
/* Shields are white on the game's health bar. */
.shieldband { fill: var(--text); opacity: .18; }
.vitals { margin-top: 3px; color: var(--muted); }
.items { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; font-size: 12px; margin: 0 0 8px var(--label); }
.itemchip { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line); }
.itemchip.on { border-color: var(--accent); }
.legend .clickable { cursor: pointer; border-radius: 4px; padding: 0 3px; }
.legend .clickable.on { outline: 1px solid var(--accent); }
.pergold { color: var(--muted); }
.itemchip:disabled { cursor: default; opacity: .7; }
.itemchip b { font-weight: 600; font-variant-numeric: tabular-nums; }
.withoutline { fill: none; stroke: var(--text); stroke-width: 1.5; stroke-dasharray: 6 4; }
.compareline { fill: none; stroke: var(--text); stroke-width: 2; }
.comparelabel { fill: var(--text); font-size: 11px; font-weight: 600; paint-order: stroke; stroke: var(--panel); stroke-width: 3px; }
.compare { width: 100%; margin: 10px 0; font-size: 12px; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.compare th { text-align: right; font-weight: 400; padding: 2px 8px; }
.compare td { padding: 4px 8px; border-top: 1px solid var(--line); }
.compare td.v { text-align: right; font-size: 15px; font-weight: 600; }
.compare tbody tr { cursor: pointer; }
.compare tbody tr.on { background: var(--panel2); cursor: default; }
.compare tbody tr.on td:first-child { font-weight: 700; }
.deathlabel { fill: var(--red); font-size: 11px; }
.empty { position: absolute; top: 80px; text-align: center; }
.vline { position: absolute; top: 0; bottom: 0; pointer-events: none; }
.crosshair { border-left: 1px solid var(--crosshair); }
.preview { border-left: 2px solid var(--accent); }
.tooltip { position: absolute; top: 4px; width: 170px; padding: 6px 8px; border-radius: 6px; font-size: 11px; pointer-events: none;
  background: var(--panel); border: 1px solid var(--line); box-shadow: 0 2px 8px rgba(0, 0, 0, .15); font-variant-numeric: tabular-nums; }
@media (max-width: 700px) {
  .tiles { grid-template-columns: repeat(2, 1fr); }
}
</style>
