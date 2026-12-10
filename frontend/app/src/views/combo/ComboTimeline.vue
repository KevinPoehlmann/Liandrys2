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
        <button @click="axis.fit()">fit</button>
        <button @click="axis.zoomAt(1.5, axis.viewport.value / 2)">+</button>
      </span>
    </div>

    <div class="tl" :class="{ stale }">
      <div class="labels">
        <div class="ruler-gap" />
        <div v-for="side in SIDES" :key="side" class="lanelabel" :class="[side, { active: active === side }]"
             :style="{ height: `${heights[side]}px` }" @click="emit('activate', side)">
          <img v-if="champions[side].icon" :src="champions[side].icon!" class="icon" alt="">
          <span class="nm">{{ champions[side].name }}</span>
        </div>
      </div>

      <div ref="scroller" class="scroller" @scroll="onScroll" @wheel="onWheel"
           @mousemove="onHover" @mouseleave="axis.hoverTick.value = null">
        <div class="content" :style="{ width: `${scale.width}px` }">
          <div class="ruler">
            <div v-for="t in rulerTicks" :key="t" class="tick" :style="{ left: `${t * scale.pps}px` }">{{ t }}s</div>
          </div>

          <div v-for="side in SIDES" :key="side" class="lanetrack" :style="{ height: `${heights[side]}px` }"
               @click.self="emit('activate', side)">
            <template v-if="layers.cc">
              <div v-for="(status, i) in lane(side).statuses" :key="`s${i}`" class="cc" :class="{ soft: !isControl(status.type_) }"
                   :style="span(status.start, status.end)"><span>{{ status.type_ }}</span></div>
            </template>

            <div v-for="(gap, i) in lane(side).gaps" :key="`g${i}`" class="gap" :class="gap.kind" :style="span(gap.from, gap.to)"
                 @click="gap.actionId !== null && emit('select', side, gap.actionId)">
              <span v-if="x(gap.to - gap.from) > 34">{{ gapLabel(gap.kind, gap.to - gap.from) }}</span>
            </div>

            <div v-for="placed in placedBlocks[side]" :key="placed.block.cast" class="block" :class="[side, {
                   sel: isSelected(side, placed.block.actionId), err: isFailed(side, placed.block.actionId),
                   cut: placed.block.interrupted, draggable: placed.block.anchor !== null }]"
                 :style="{ left: `${placed.left}px`, width: `${placed.width}px` }"
                 :title="blockTitle(side, placed.block)"
                 @pointerdown="startDrag($event, side, placed.block)" @dragstart.prevent>
              <div v-if="placed.block.castEnd < placed.block.end" class="after"
                   :style="{ left: `${x(placed.block.castEnd - placed.block.start)}px` }" />
              <img v-if="info(side, placed.block.slot).icon" :src="info(side, placed.block.slot).icon!" class="icon small" alt=""
                   draggable="false">
              <span v-if="placed.width > 70" class="name">{{ info(side, placed.block.slot).name }}</span>
            </div>

            <button v-for="(action, i) in unplaced[side]" :key="`u${action.id}`" class="unplaced"
                    :class="{ sel: isSelected(side, action.id), err: isFailed(side, action.id) }"
                    :style="{ left: `${unplacedLeft(side) + i * 34}px` }" :title="`${info(side, action.slot).name}: not simulated`"
                    @click="emit('select', side, action.id)">
              <img v-if="info(side, action.slot).icon" :src="info(side, action.slot).icon!" class="icon small" alt="">
              <span v-else>{{ action.slot.toUpperCase() }}</span>
            </button>

            <template v-if="layers.hits">
              <div v-for="tick in lane(side).hits" :key="`h${tick}`" class="hit" :style="{ left: `${x(tick)}px` }" />
            </template>

            <template v-if="layers.cooldowns">
              <div v-for="({ bar, row }, i) in cooldownRows[side]" :key="`c${i}`" class="sub cdbar"
                   :style="{ ...span(bar.start, bar.end), top: `${LANE + row * ROW}px` }"
                   :title="`${bar.label} ready again at ${seconds(bar.end)}`">{{ bar.label }}</div>
            </template>

            <template v-if="layers.buffs">
              <div v-for="({ bar, row }, i) in buffRows[side]" :key="`b${i}`" class="sub buff"
                   :class="{ debuff: bar.source !== side }"
                   :style="{ ...span(bar.start, bar.end), top: `${buffTop(side) + row * ROW}px` }"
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
import { computed, inject, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { type ActionType, type BuffInterval, type Side, SIDES, toSeconds } from './api'
import { AXIS } from './axis'
import type { SlotInfo } from './catalog'
import { type Block, type GapKind, type LaneEvent, type LaneLayout, delayFor, isControl, packRows } from './layout'
import { gridStep, snapTick, tickToX, xToTick } from './scale'
import type { ComboAction } from './variant'

type ActionRef = { side: Side; actionId: number } | null

const props = defineProps<{
  layouts: Record<Side, LaneLayout> | null
  lanes: Record<Side, ComboAction[]>
  champions: Record<Side, { name: string; icon: string | null }>
  info: (side: Side, slot: ActionType) => SlotInfo
  events: Record<Side, LaneEvent[]>
  active: Side
  selected: ActionRef
  failed: ActionRef
  stale: boolean  // the layout is from an older combo (the newest one failed or is still running)
}>()

const emit = defineEmits<{
  select: [side: Side, actionId: number]
  activate: [side: Side]
  delay: [side: Side, actionId: number, seconds: number]
}>()

const LAYER_NAMES = { cc: 'CC', cooldowns: 'Cooldowns', buffs: 'Buffs', hits: 'Hits' }
const LANE = 58  // the blocks' row; the layers' rows go below it
const ROW = 11
const MIN_BLOCK = 30

const axis = inject(AXIS)!
const scale = axis.scale
const layers = reactive({ cc: true, cooldowns: false, buffs: false, hits: false })
const snap = ref(true)
const scroller = ref<HTMLElement | null>(null)

const EMPTY: LaneLayout = { blocks: [], gaps: [], statuses: [], buffs: [], hits: [] }
const lane = (side: Side) => props.layouts?.[side] ?? EMPTY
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

// Instant actions get a minimum width and are nudged right, so they never cover each other.
const placedBlocks = computed(() => Object.fromEntries(SIDES.map(side => {
  let lastRight = -Infinity
  const placed = lane(side).blocks.map(block => {
    const dragged = drag.value?.side === side && drag.value.block.cast === block.cast
    const start = dragged ? drag.value!.tick : block.start
    const left = Math.max(x(start), lastRight + 1)
    const width = Math.max(MIN_BLOCK, x(block.end - block.start))
    lastRight = left + width
    return { block, left, width }
  })
  return [side, placed]
})) as Record<Side, { block: Block; left: number; width: number }[]>)

// Actions the last response has no block for: added since, or after the one that failed.
const unplaced = computed(() => Object.fromEntries(SIDES.map(side => {
  const placedIds = new Set(lane(side).blocks.map(b => b.actionId))
  return [side, props.lanes[side].filter(a => !placedIds.has(a.id))]
})) as Record<Side, ComboAction[]>)

function unplacedLeft(side: Side) {
  const placed = placedBlocks.value[side]
  const last = placed[placed.length - 1]
  return last ? last.left + last.width + 8 : 4
}

const cooldownRows = computed(() => Object.fromEntries(SIDES.map(side => {
  const bars = lane(side).blocks
    .filter(b => b.slot !== 'ba' && (b.cooldownReady === null || b.cooldownReady > b.start))
    .map(b => ({ start: b.start, end: b.cooldownReady, label: props.info(side, b.slot).name }))
  return [side, packRows(bars)]
})) as Record<Side, { bar: { start: number; end: number | null; label: string }; row: number }[]>)

const buffRows = computed(() => Object.fromEntries(SIDES.map(side => [side, packRows(lane(side).buffs)])) as
  Record<Side, { bar: BuffInterval; row: number }[]>)

const rowCount = (rows: { row: number }[]) => (rows.length ? Math.max(...rows.map(r => r.row)) + 1 : 0)
const buffTop = (side: Side) => LANE + (layers.cooldowns ? rowCount(cooldownRows.value[side]) * ROW : 0)
const heights = computed(() => Object.fromEntries(SIDES.map(side => [side,
  buffTop(side) + (layers.buffs ? rowCount(buffRows.value[side]) * ROW : 0) + 4])) as Record<Side, number>)

const isSelected = (side: Side, id: number | null) => props.selected?.side === side && props.selected.actionId === id
const isFailed = (side: Side, id: number | null) => props.failed?.side === side && props.failed.actionId === id

const GAP_LABELS: Record<GapKind, string> = { delay: '+', cooldown: 'cooldown ', cc: 'CC ', waiting: 'waits ' }
const gapLabel = (kind: GapKind, ticks: number) => `${GAP_LABELS[kind]}${toSeconds(ticks)}s`

function blockTitle(side: Side, block: Block) {
  const name = props.info(side, block.slot).name
  const cut = block.interrupted ? ' (interrupted)' : ''
  const drag = block.anchor === null ? '' : '\nDrag to change its delay.'
  return `${name}${cut}: ${seconds(block.start)} → ${seconds(block.end)}${drag}`
}

// Dragging a block sets its delay; a click without moving selects it.
const drag = ref<{ side: Side; block: Block; startX: number; tick: number; moved: boolean } | null>(null)
const dragDelay = computed(() => (drag.value ? delayFor(drag.value.block, drag.value.tick) : null))

function startDrag(event: PointerEvent, side: Side, block: Block) {
  if (event.button !== 0) return
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
  drag.value = { side, block, startX: event.clientX, tick: block.start, moved: false }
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
  const other = props.events[d.side === 'blue' ? 'red' : 'blue'].map(e => e.tick)
  d.tick = Math.max(d.block.anchor, snap.value ? snapTick(scale.value, wanted, other) : Math.round(wanted))
}

function endDrag() {
  stopListening()
  const d = drag.value
  drag.value = null
  if (!d || d.block.actionId === null) return
  if (!d.moved) return emit('select', d.side, d.block.actionId)
  const delay = delayFor(d.block, d.tick)
  if (delay !== null) emit('delay', d.side, d.block.actionId, delay)
}

// The wheel zooms around the cursor; a sideways swipe (trackpad, shift + wheel) still scrolls.
function onWheel(event: WheelEvent) {
  if (Math.abs(event.deltaX) >= Math.abs(event.deltaY) || event.shiftKey) return
  event.preventDefault()
  const rect = scroller.value!.getBoundingClientRect()
  axis.zoomAt(Math.exp(-event.deltaY * 0.0015), event.clientX - rect.left)
}

function onScroll() {
  if (scroller.value) axis.scrollLeft.value = scroller.value.scrollLeft
}

function onHover(event: MouseEvent) {
  const rect = scroller.value!.getBoundingClientRect()
  axis.hoverTick.value = xToTick(scale.value, event.clientX - rect.left + axis.scrollLeft.value)
}

// The axis owns the scroll position, so the chart below can follow it.
watch([axis.scrollLeft, () => scale.value.width], async () => {
  await nextTick()
  if (scroller.value && Math.abs(scroller.value.scrollLeft - axis.scrollLeft.value) > 0.5) {
    scroller.value.scrollLeft = axis.scrollLeft.value
  }
})

const resize = new ResizeObserver(entries => { axis.viewport.value = entries[0].contentRect.width })
onMounted(() => resize.observe(scroller.value!))
onBeforeUnmount(() => {
  resize.disconnect()
  stopListening()
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.grow { flex: 1; }
.tl { display: flex; position: relative; user-select: none; }
.tl.stale .content { opacity: .55; }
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
.block { position: absolute; top: 9px; height: 40px; border-radius: 7px; display: flex; align-items: center; gap: 5px; padding: 0 5px;
  font-size: 12px; font-weight: 600; color: #fff; overflow: hidden; white-space: nowrap; border: 1px solid rgba(255, 255, 255, .18);
  touch-action: none; }
.block.draggable { cursor: grab; }
.block.blue { background: var(--blue-block); }
.block.red { background: var(--red-block); }
.block .after { position: absolute; top: 0; bottom: 0; right: 0; pointer-events: none;
  background: repeating-linear-gradient(90deg, rgba(255, 255, 255, .16) 0 2px, transparent 2px 6px); }
.block.cut { border-style: dashed; opacity: .75; }
.block.sel, .unplaced.sel { outline: 2px solid var(--accent); outline-offset: 1px; }
.block.err, .unplaced.err { outline: 2px solid var(--red); outline-offset: 1px; }
.icon.small { width: 26px; height: 26px; }
.name { overflow: hidden; text-overflow: ellipsis; }
.unplaced { position: absolute; top: 13px; width: 32px; height: 32px; border-radius: 6px; border: 1px dashed var(--muted);
  display: flex; align-items: center; justify-content: center; font-size: 11px; opacity: .8; background: var(--panel2); }
.gap { position: absolute; top: 28px; height: 2px; cursor: pointer; }
.gap.delay { border-top: 2px dashed var(--muted); }
.gap.cooldown { border-top: 2px dotted var(--accent); }
.gap.cc { border-top: 2px dotted var(--red); }
.gap.waiting { border-top: 2px dotted var(--muted); }
.gap span { position: absolute; top: -16px; left: 50%; transform: translateX(-50%); font-size: 10px; color: var(--muted); white-space: nowrap; }
.cc { position: absolute; top: 3px; height: 52px; border-radius: 4px; pointer-events: none;
  background: repeating-linear-gradient(135deg, rgba(var(--cc), .25) 0 4px, transparent 4px 8px); border: 1px solid rgba(var(--cc), .6); }
.cc.soft { background: repeating-linear-gradient(135deg, rgba(var(--soft), .2) 0 4px, transparent 4px 8px); border-color: rgba(var(--soft), .6); }
.cc span { position: absolute; bottom: -1px; right: 3px; font-size: 9px; color: rgb(var(--cc)); }
.cc.soft span { color: rgb(var(--soft)); }
.hit { position: absolute; top: 51px; width: 6px; height: 6px; transform: translateX(-3px) rotate(45deg); background: var(--text); opacity: .7; }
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
  .combo { --label: 48px; }
  .nm { display: none; }
}
</style>
