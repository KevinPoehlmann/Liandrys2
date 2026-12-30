<template>
  <div class="timeline">
    <div class="toolbar">
      <span class="note">show:</span>
      <button v-for="(label, key) in LAYER_NAMES" :key="key" class="pill" :class="{ on: layers[key] }"
              @click="layers[key] = !layers[key]">{{ label }}</button>
      <button class="pill" :class="{ on: snap }" title="dragged blocks snap to events of the other lane" @click="snap = !snap">Snap</button>
      <span class="grow" />
      <span class="note">mouse wheel zooms</span>
      <span class="seg">
        <button @click="axis.zoomAt(1 / 1.5, axis.viewport.value / 2)">−</button>
        <button @click="axis.fit()">Fit</button>
        <button @click="axis.zoomAt(1.5, axis.viewport.value / 2)">+</button>
      </span>
    </div>

    <div class="tl">
      <div class="labels">
        <div class="ruler-gap" />
        <div v-for="l in lanes" :key="l.key" class="lanelabel" :class="[l.side, { active: active === l.key }]"
             :style="{ height: `${heights[l.key]}px` }" @click="emit('activate', l.key)">
          <img v-if="l.icon" :src="l.icon" class="icon" alt="">
          <span class="nm">{{ l.name }}</span>
        </div>
      </div>

      <div ref="scroller" class="scroller" @scroll="onScroll" @wheel="onWheel"
           @mousemove="onHover" @mouseleave="onLeave">
        <div class="content" :style="{ width: `${scale.width}px` }">
          <div class="ruler">
            <div v-for="t in rulerTicks" :key="t" class="tick" :style="{ left: `${t * scale.pps}px` }">{{ t }}s</div>
          </div>

          <div v-for="l in lanes" :key="l.key" class="lanetrack" :class="{ stale: l.stale }" :style="{ height: `${heights[l.key]}px` }"
               @click.self="emit('activate', l.key)">
            <template v-if="layers.cc">
              <div v-for="(status, i) in layoutOf(l).statuses" :key="`s${i}`" class="cc" :class="{ soft: !isControl(status.type_) }"
                   :style="{ ...span(status.start, status.end), height: `${blocksHeight(l.key) - 6}px` }"><span>{{ status.type_ }}</span></div>
            </template>

            <div v-for="(gap, i) in layoutOf(l).gaps" :key="`g${i}`" class="gap" :class="gap.kind"
                 :style="{ ...span(gap.from, gap.to), top: `${28 + gap.row * BLOCK_ROW}px` }"
                 @click="gap.actionId !== null && emit('select', l.side, gap.actionId)">
              <span v-if="x(gap.to - gap.from) > 34">{{ gapLabel(gap.kind, gap.to - gap.from) }}</span>
            </div>

            <div v-for="placed in placedBlocks[l.key]" :key="placed.block.cast" class="block" :class="[l.side, {
                   sel: isSelected(l.side, placed.block.actionId), err: l.failed !== null && l.failed === placed.block.actionId,
                   cut: placed.block.interrupted, narrow: placed.width < 40, draggable: placed.block.anchor !== null }]"
                 :style="{ left: `${placed.left}px`, width: `${placed.width}px`, top: `${9 + placed.block.row * BLOCK_ROW}px` }"
                 :title="blockTitle(l, placed.block)"
                 @pointerdown="startDrag($event, l, placed.block)" @dragstart.prevent>
              <div v-if="placed.block.castEnd < placed.block.end" class="after"
                   :style="{ left: `${x(placed.block.castEnd - placed.block.start)}px` }" />
              <span class="face">
                <img v-if="iconOf(l, placed.block)" :src="iconOf(l, placed.block)!" class="icon small" alt="" draggable="false">
                <span v-if="placed.block.stage > 0" class="stage">{{ placed.block.stage + 1 }}</span>
              </span>
              <span v-if="placed.width > 70" class="name">{{ l.info(placed.block.slot).name }}</span>
            </div>

            <button v-for="(action, i) in unplaced[l.key]" :key="`u${action.id}`" class="unplaced"
                    :class="{ sel: isSelected(l.side, action.id), err: l.failed === action.id }"
                    :style="{ left: `${unplacedLeft(l.key) + i * 34}px` }" :title="`${l.info(action.slot).name}: not simulated`"
                    @click="emit('select', l.side, action.id)">
              <img v-if="l.info(action.slot).icon" :src="l.info(action.slot).icon!" class="icon small" alt="">
              <span v-else>{{ action.slot.toUpperCase() }}</span>
            </button>

            <template v-if="layers.hits">
              <div v-for="tick in layoutOf(l).hits" :key="`h${tick}`" class="hit"
                   :style="{ left: `${x(tick)}px`, top: `${blocksHeight(l.key) - 7}px` }" />
            </template>

            <template v-if="layers.cooldowns">
              <div v-for="({ bar, row }, i) in cooldownRows[l.key]" :key="`c${i}`" class="sub cdbar"
                   :style="{ ...span(bar.start, bar.end), top: `${blocksHeight(l.key) + row * ROW}px` }"
                   :title="`${bar.label} ready again at ${seconds(bar.end)}`">{{ bar.label }}</div>
            </template>

            <template v-if="layers.buffs">
              <div v-for="({ bar, row }, i) in buffRows[l.key]" :key="`b${i}`" class="sub buff"
                   :class="{ debuff: bar.source !== l.side }"
                   :style="{ ...span(bar.start, bar.end), top: `${buffTop(l.key) + row * ROW}px` }"
                   :title="`${bar.name} (${bar.origin.name})`">{{ bar.name }}</div>
            </template>
          </div>

          <div v-if="drag?.moved" class="vline snapline" :style="{ left: `${x(drag.tick)}px` }"
               :data-t="`+${seconds(dragDelay ?? 0)}`" />
          <div v-if="axis.hoverTick.value !== null && !drag" class="vline crosshair" :style="{ left: `${x(axis.hoverTick.value)}px` }" />
          <div v-if="axis.previewTick.value !== null" class="vline preview" :style="{ left: `${x(axis.previewTick.value)}px` }"
               :data-t="seconds(axis.previewTick.value)" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, reactive, ref } from 'vue'
import { type BuffInterval, type Side, toSeconds } from './api'
import { AXIS, useAxisScroller } from './axis'
import { type Block, type GapKind, type LaneLayout, type TimelineLane, delayFor, isControl, packRows } from './layout'
import { gridStep, snapTick, tickToX, xToTick } from './scale'
import { stageIcon } from './catalog'
import type { ComboAction } from './variant'

type ActionRef = { side: Side; actionId: number } | null

const props = defineProps<{
  lanes: TimelineLane[]
  active: string  // the lane's key
  selected: ActionRef  // action ids are unique across lanes
}>()

const emit = defineEmits<{
  select: [side: Side, actionId: number]
  activate: [laneKey: string]
  delay: [side: Side, actionId: number, seconds: number]
}>()

const LAYER_NAMES = { cc: 'CC', cooldowns: 'Cooldowns', buffs: 'Buffs / Debuffs', hits: 'Hits' }
const LANE = 58  // a lane with one row of blocks; the layers' rows go below the blocks
const BLOCK_ROW = 44  // what each further row of blocks adds
const ROW = 11
const MIN_BLOCK = 30

const axis = inject(AXIS)!
const scale = axis.scale
const layers = reactive({ cc: true, cooldowns: false, buffs: false, hits: false })
const snap = ref(true)
const scroller = ref<HTMLElement | null>(null)
const { onWheel, onScroll, onHover, onLeave } = useAxisScroller(axis, scroller)

const EMPTY: LaneLayout = { blocks: [], gaps: [], statuses: [], buffs: [], hits: [] }
const layoutOf = (l: TimelineLane) => l.layout ?? EMPTY
const byLane = <T>(value: (l: TimelineLane) => T) => Object.fromEntries(props.lanes.map(l => [l.key, value(l)])) as Record<string, T>
const x = (ticks: number) => tickToX(scale.value, ticks)
const seconds = (ticks: number | null) => (ticks === null ? 'never' : `${toSeconds(ticks)} s`)
const span = (from: number, to: number | null) => {
  const end = to ?? scale.value.ticks
  return { left: `${x(from)}px`, width: `${Math.max(1, x(end - from))}px` }
}

const rulerTicks = computed(() => {
  const step = gridStep(scale.value)
  const seconds = scale.value.width / scale.value.pps
  return Array.from({ length: Math.floor(seconds / step) + 1 }, (_, i) => Number((i * step).toFixed(2)))
})

// Instant actions get a minimum width and are nudged right, so blocks of a row never cover each other.
// No block starts left of the one before it, or an action during a nudged cast would seem to start before that cast.
const placedBlocks = computed(() => byLane(l => {
  const rowRights: number[] = []
  let lastLeft = 0
  return layoutOf(l).blocks.map(block => {
    const dragged = drag.value?.lane.key === l.key && drag.value.block.cast === block.cast
    const start = dragged ? drag.value!.tick : block.start
    const left = Math.max(x(start), (rowRights[block.row] ?? -Infinity) + 1, dragged ? 0 : lastLeft)
    const width = Math.max(MIN_BLOCK, x(block.end - block.start))
    rowRights[block.row] = left + width
    lastLeft = left
    return { block, left, width }
  })
}))

// Actions the last response has no block for: added since, or after the one that failed.
const unplaced = computed(() => byLane<ComboAction[]>(l => {
  const placedIds = new Set(layoutOf(l).blocks.map(b => b.actionId))
  return l.actions.filter(a => !placedIds.has(a.id))
}))

function unplacedLeft(key: string) {
  const rights = placedBlocks.value[key].map(p => p.left + p.width)
  return rights.length ? Math.max(...rights) + 8 : 4
}

const cooldownRows = computed(() => byLane(l => packRows(layoutOf(l).blocks
  .filter(b => b.slot !== 'ba' && (b.cooldownReady === null || b.cooldownReady > b.start))
  .map(b => ({ start: b.start, end: b.cooldownReady, label: l.info(b.slot).name })))))

const buffRows = computed(() => byLane<{ bar: BuffInterval; row: number }[]>(l => packRows(layoutOf(l).buffs)))

const rowCount = (rows: { row: number }[]) => (rows.length ? Math.max(...rows.map(r => r.row)) + 1 : 0)
const blockRows = computed(() => byLane(l => Math.max(1, ...layoutOf(l).blocks.map(b => b.row + 1))))
const blocksHeight = (key: string) => LANE + (blockRows.value[key] - 1) * BLOCK_ROW
const buffTop = (key: string) => blocksHeight(key) + (layers.cooldowns ? rowCount(cooldownRows.value[key]) * ROW : 0)
const heights = computed(() => byLane(l => buffTop(l.key) + (layers.buffs ? rowCount(buffRows.value[l.key]) * ROW : 0) + 4))

const isSelected = (side: Side, id: number | null) => props.selected?.side === side && props.selected.actionId === id

const GAP_LABELS: Record<GapKind, string> = { delay: '+', cooldown: 'cooldown ', cc: 'CC ', waiting: 'waits ' }
const gapLabel = (kind: GapKind, ticks: number) => `${GAP_LABELS[kind]}${toSeconds(ticks)}s`

const iconOf = (l: TimelineLane, block: Block) => stageIcon(l.info(block.slot), block.stage)

function blockTitle(l: TimelineLane, block: Block) {
  const name = l.info(block.slot).name
  const recast = block.stage > 0 ? ` (recast ${block.stage + 1})` : ''
  const cut = block.interrupted ? ' (interrupted)' : ''
  const drag = block.anchor === null ? '' : '\nDrag to change its delay.'
  return `${name}${recast}${cut}: ${seconds(block.start)} → ${seconds(block.end)}${drag}`
}

// Dragging a block sets its delay; a click without moving selects it.
const drag = ref<{ lane: TimelineLane; block: Block; startX: number; tick: number; moved: boolean } | null>(null)
const dragDelay = computed(() => (drag.value ? delayFor(drag.value.block, drag.value.tick) : null))

function startDrag(event: PointerEvent, lane: TimelineLane, block: Block) {
  if (event.button !== 0) return
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
  drag.value = { lane, block, startX: event.clientX, tick: block.start, moved: false }
  window.addEventListener('pointermove', moveDrag)
  window.addEventListener('pointerup', endDrag)
  window.addEventListener('pointercancel', cancelDrag)
}

function stopListening() {
  window.removeEventListener('pointermove', moveDrag)
  window.removeEventListener('pointerup', endDrag)
  window.removeEventListener('pointercancel', cancelDrag)
}

// The browser took the pointer over (touch scrolling, a native drag): drop the drag without changing anything.
function cancelDrag() {
  stopListening()
  drag.value = null
}

function moveDrag(event: PointerEvent) {
  const d = drag.value
  if (!d) return
  const dx = event.clientX - d.startX
  if (Math.abs(dx) > 3) d.moved = true
  if (!d.moved || d.block.anchor === null) return
  const wanted = d.block.start + xToTick(scale.value, dx)
  d.tick = Math.max(d.block.anchor, snap.value ? snapTick(scale.value, wanted, d.lane.snapTicks) : Math.round(wanted))
}

function endDrag() {
  stopListening()
  const d = drag.value
  drag.value = null
  if (!d || d.block.actionId === null) return
  if (!d.moved) return emit('select', d.lane.side, d.block.actionId)
  const delay = delayFor(d.block, d.tick)
  if (delay !== null) emit('delay', d.lane.side, d.block.actionId, delay)
}

onBeforeUnmount(stopListening)
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.grow { flex: 1; }
.tl { display: flex; position: relative; user-select: none; }
.lanetrack.stale { opacity: .55; }
.labels { width: var(--label); flex: none; padding-right: 8px; }
.ruler-gap { height: 22px; border-bottom: 1px solid var(--line); }
.lanelabel { display: flex; align-items: center; gap: 8px; cursor: pointer; font-weight: 600; font-size: 13px;
  border-bottom: 1px solid var(--line); }
.lanelabel.active::before { content: ""; width: 3px; align-self: stretch; margin: 6px 0; border-radius: 2px; background: var(--accent); }
.scroller { flex: 1; min-width: 0; overflow-x: auto; overflow-y: hidden; }
.content { position: relative; }
.ruler { position: relative; height: 22px; border-bottom: 1px solid var(--line); }
.tick { position: absolute; top: 0; height: 100%; border-left: 1px solid var(--line); font-size: 10px; color: var(--muted);
  padding-left: 3px; white-space: nowrap; }
.lanetrack { position: relative; border-bottom: 1px solid var(--line); }
.block { position: absolute; height: 40px; border-radius: 7px; display: flex; align-items: center; gap: 5px; padding: 0 5px;
  font-size: 12px; font-weight: 600; color: #fff; overflow: hidden; white-space: nowrap; border: 1px solid rgba(255, 255, 255, .18);
  touch-action: none; }
.block.narrow { padding: 0 1px; }
.block.draggable { cursor: grab; }
.block.blue { background: var(--blue-block); }
.block.red { background: var(--red-block); }
.block .after { position: absolute; top: 0; bottom: 0; right: 0; pointer-events: none;
  background: repeating-linear-gradient(90deg, rgba(255, 255, 255, .16) 0 2px, transparent 2px 6px); }
.block.cut { border-style: dashed; opacity: .75; }
.block.sel, .unplaced.sel { outline: 2px solid var(--accent); outline-offset: 1px; }
.block.err, .unplaced.err { outline: 2px solid var(--red); outline-offset: 1px; }
.icon.small { width: 26px; height: 26px; }
.face { position: relative; display: flex; flex: none; }
.stage { position: absolute; right: 0; bottom: -3px; min-width: 13px; height: 13px; border-radius: 4px; background: var(--accent);
  color: #111; font-size: 10px; line-height: 13px; text-align: center; }
.name { overflow: hidden; text-overflow: ellipsis; }
.unplaced { position: absolute; top: 13px; width: 32px; height: 32px; border-radius: 6px; border: 1px dashed var(--muted);
  display: flex; align-items: center; justify-content: center; font-size: 11px; opacity: .8; background: var(--panel2); }
.gap { position: absolute; height: 2px; cursor: pointer; }
.gap.delay { border-top: 2px dashed var(--muted); }
.gap.cooldown { border-top: 2px dotted var(--accent); }
.gap.cc { border-top: 2px dotted var(--red); }
.gap.waiting { border-top: 2px dotted var(--muted); }
.gap span { position: absolute; top: -16px; left: 50%; transform: translateX(-50%); font-size: 10px; color: var(--muted); white-space: nowrap; }
.cc { position: absolute; top: 3px; border-radius: 4px; pointer-events: none;
  background: repeating-linear-gradient(135deg, rgba(var(--cc), .25) 0 4px, transparent 4px 8px); border: 1px solid rgba(var(--cc), .6); }
.cc.soft { background: repeating-linear-gradient(135deg, rgba(var(--soft), .2) 0 4px, transparent 4px 8px); border-color: rgba(var(--soft), .6); }
.cc span { position: absolute; bottom: -1px; right: 3px; font-size: 9px; color: rgb(var(--cc)); }
.cc.soft span { color: rgb(var(--soft)); }
.hit { position: absolute; width: 6px; height: 6px; transform: translateX(-3px) rotate(45deg); background: var(--text); opacity: .7; }
.sub { position: absolute; height: 9px; border-radius: 3px; font-size: 9px; line-height: 9px; padding-left: 3px; overflow: hidden;
  white-space: nowrap; color: #111; }
.sub.cdbar { background: rgba(148, 163, 184, .45); color: var(--text); }
.sub.buff { background: rgba(250, 204, 21, .6); }
.sub.debuff { background: rgba(248, 113, 113, .6); }
.vline { position: absolute; top: 0; bottom: 0; pointer-events: none; }
.crosshair { border-left: 1px solid var(--crosshair); }
.preview, .snapline { border-left: 2px solid var(--accent); }
.preview::after, .snapline::after { content: attr(data-t); position: absolute; top: 2px; left: 4px; font-size: 10px; color: var(--accent);
  white-space: nowrap; }
@media (max-width: 700px) {
  .nm { display: none; }
}
</style>
