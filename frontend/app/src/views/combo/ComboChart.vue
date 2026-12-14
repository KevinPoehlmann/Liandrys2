<template>
  <div>
    <div class="toolbar">
      <button v-for="actor in actors" :key="actor" class="pill flex items-center gap-1"
              :class="{ on: view.actor === actor, pet: actor !== teamOf(actor) }" @click="choose(actor)">
        <img v-if="actor === teamOf(actor) && champions[teamOf(actor)].icon" :src="champions[teamOf(actor)].icon!"
             class="icon tiny" alt="">{{ actorName(actor, names) }}
      </button>
      <span class="seg">
        <button v-for="(label, mode) in MODES" :key="mode" :class="{ on: options.mode === mode }"
                @click="options.mode = mode">{{ label }}</button>
      </span>
      <span v-if="options.mode !== 'healing'" class="seg">
        <button v-for="(label, group) in GROUPS" :key="group" :class="{ on: options.group === group }"
                @click="options.group = group">{{ label }}</button>
      </span>
      <label v-if="options.mode === 'taken'" class="note flex items-center gap-1">
        <input v-model="options.mitigated" type="checkbox"> mitigated
      </label>
    </div>

    <div v-if="response" class="tiles">
      <div v-for="(tile, i) in shownTiles" :key="i" class="tile">
        <div class="v">{{ tile.value }}</div>
        <div class="note">{{ tile.label }}</div>
      </div>
    </div>

    <!-- With the totals, the legend doubles as the chart's table. -->
    <div v-if="chart" class="legend">
      <span v-for="(key, k) in chart.stack.keys" :key="key">
        <svg width="10" height="10"><rect width="10" height="10" rx="2" :fill="chart.colors[key]" /></svg>
        {{ key }} <b>{{ round(last(chart.stack.cumulative[k])) }}</b>
      </span>
      <span v-if="healthPaths">
        <svg width="14" height="10"><line x1="0" x2="14" y1="5" y2="5" class="healthline" /></svg>
        {{ actorName(victim!, names) }} health{{ healthPaths.shield ? ' + shield' : '' }}
      </span>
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
              {{ row.key }} {{ round(row.value) }}
            </div>
            <div v-for="row in tooltip.vitals" :key="row" class="vitals">{{ row }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, reactive, ref } from 'vue'
import { type Actor, type Side, type SimulationResponse, SIDES, teamOf, toSeconds } from './api'
import { AXIS, useAxisScroller } from './axis'
import { areaPaths, colorEntries, stepBand, stepLine, tiles, valueTicks } from './chart'
import { type ChartOptions, actorName, chartActors, chartEntries, chartVictim, deathsOf, indexAt, stack } from './series'
import { tickToX } from './scale'
import { healthLine, snapshotAt } from './stats'

const props = defineProps<{
  response: SimulationResponse | null
  champions: Record<Side, { name: string; icon: string | null }>
  stale: boolean
}>()

const MODES = { dealt: 'damage dealt', taken: 'damage taken', healing: 'healing & shielding' } as const
const GROUPS = { ability: 'by ability', type: 'by damage type' } as const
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

const axis = inject(AXIS)!
const scale = axis.scale
const scroller = ref<HTMLElement | null>(null)
const { onWheel, onScroll, onHover, onLeave } = useAxisScroller(axis, scroller)

const x = (tick: number) => tickToX(scale.value, tick)
const last = (values: number[]) => values[values.length - 1]
const round = (value: number) => Math.round(value).toLocaleString('en-US')

const names = computed(() => ({ blue: props.champions.blue.name, red: props.champions.red.name }))
const shownTiles = computed(() => (props.response ? tiles(props.response, view.value, names.value) : []))

const chart = computed(() => {
  if (!props.response) return null
  const { entries, colors } = colorEntries(chartEntries(props.response, view.value), view.value.group)
  if (!entries.length) return null
  const stacked = stack(entries)
  const top = stacked.cumulative.reduce((sum, values) => sum + last(values), 0)
  const healthTop = health.value ? Math.max(...health.value.shield) : 0
  const ticks = valueTicks(healthTop <= top * HEALTH_RANGE ? Math.max(top, healthTop) : top)
  return { stack: stacked, colors, ticks, max: last(ticks) }
})

const y = (value: number) => TOP + PLOT * (1 - value / (chart.value?.max ?? 1))
const paths = computed(() => (chart.value ? areaPaths(chart.value.stack, scale.value.ticks, x, y) : []))
const victim = computed(() => chartVictim(view.value))
const deaths = computed(() => (props.response && victim.value ? deathsOf(props.response, victim.value) : []))
const health = computed(() => (props.response && victim.value ? healthLine(props.response, victim.value) : null))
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
  return { left, rows, total: s.totals[index], seconds: toSeconds(Math.round(tick)), vitals: vitals(props.response!, tick) }
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.icon.tiny { width: 16px; height: 16px; border-radius: 3px; }
.pill.pet { font-size: 12px; margin-left: -2px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 10px 0; }
.tile { background: var(--panel2); border-radius: 8px; padding: 8px 10px; }
.tile .v { font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--muted); margin: 8px 0 6px var(--label); }
.legend span { display: inline-flex; align-items: center; gap: 5px; }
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
