<template>
  <div class="detail">
    <p v-if="!action" class="note">
      Click a block for its details. Drag it to change its delay (snaps to events of the other lane).
      Click a lane's name to make it active. Keys: A Q W E R D F add, Delete removes, ← → select the neighbour.
    </p>
    <template v-else>
      <div class="head">
        <img v-if="icon" :src="icon" class="icon" alt="">
        <strong>{{ champion }} · {{ info!.name }}</strong>
        <span v-if="block && block.stage > 0" class="note">recast {{ block.stage + 1 }}</span>
        <span v-if="block?.interrupted" class="note">interrupted by CC, started over</span>
      </div>

      <div class="facts">
        <template v-if="block">
          <span>start <b>{{ seconds(block.start) }}</b></span>
          <span>cast time ends <b>{{ seconds(block.castEnd) }}</b></span>
          <span v-if="block.end > block.castEnd">ends <b>{{ seconds(block.end) }}</b></span>
          <span v-if="block.slot !== 'ba'">ready again <b>{{ block.cooldownReady === null ? 'never' : seconds(block.cooldownReady) }}</b></span>
          <span v-for="(gap, i) in waits" :key="i" class="warn">{{ WAIT_TEXT[gap.kind] }} {{ seconds(gap.to - gap.from) }}</span>
        </template>
        <span v-else class="warn">{{ error ?? 'not simulated yet' }}</span>
      </div>

      <div class="controls">
        <label class="field">Delay
          <input type="number" min="0" :step="TICK_SECONDS" :value="action.delay" @change="onDelay"> s
        </label>
        <span class="startat">
          <button class="btn" :disabled="!block || block.anchor === null" @click="listOpen = !listOpen">Start at an Event ▾</button>
          <div v-if="listOpen" class="list" @mouseleave="axis.previewTick.value = null">
            <div v-for="(event, i) in laterEvents" :key="i" class="opt" @mouseenter="axis.previewTick.value = event.tick"
                 @click="startAt(event.tick)">
              <span>{{ event.label }}</span><span class="note">{{ seconds(event.tick) }}</span>
            </div>
            <p v-if="!laterEvents.length" class="note">No later events on the other lane.</p>
          </div>
        </span>
        <span v-if="action.slot === 'ba'" class="field">Crit
          <span class="seg">
            <button v-for="[value, text, title] in CRIT" :key="text" :class="{ on: action.crit === value }" :title="title"
                    @click="emit('crit', value)">{{ text }}</button>
          </span>
          <span v-if="critText" class="note">{{ critText }}</span>
        </span>
        <InputField v-for="input in inputs" :key="input.name" :input="input" :value="valueOf(action.params, input)"
                    @set="value => emit('param', input, value as number)" />
        <span class="grow" />
        <button class="btn" title="earlier in the lane" @click="emit('move', -1)">←</button>
        <button class="btn" title="later in the lane" @click="emit('move', 1)">→</button>
        <button class="btn" @click="emit('remove')">Remove</button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, ref, watch } from 'vue'
import { type ScenarioInput, TICK_SECONDS, toSeconds } from './api'
import { AXIS } from './axis'
import { type SlotInfo, stageIcon } from './catalog'
import { type Block, type Gap, type GapKind, type LaneEvent, delayFor } from './layout'
import { valueOf } from './inputs'
import type { CritNote } from './crits'
import type { ComboAction } from './variant'
import InputField from './InputField.vue'

const props = defineProps<{
  action: ComboAction | null
  block: Block | null
  gaps: Gap[]
  info: SlotInfo | null
  champion: string
  otherEvents: LaneEvent[]
  error: string | null
  inputs: ScenarioInput[]  // the per-cast inputs of the action's slot
  critNote: CritNote | null
}>()

const emit = defineEmits<{
  delay: [seconds: number]
  crit: [value: boolean | null]
  param: [input: ScenarioInput, value: number]
  move: [by: -1 | 1]
  remove: []
}>()

const axis = inject(AXIS)!
const listOpen = ref(false)

// Expected or picked holds for every attack of the combo; picking one picks the others by their crit chance.
const CRIT: [boolean | null, string, string][] = [
  [null, 'Expected', 'Every attack of the combo deals its average: damage × (1 + crit chance × (crit damage − 1))'],
  [true, 'Crit', 'Pick every attack of the combo; the others crit by their crit chance (every 4th at 25 %)'],
  [false, 'No Crit', 'Pick every attack of the combo; the others crit by their crit chance (every 4th at 25 %)']
]
const WAIT_TEXT: Record<GapKind, string> = { delay: 'delay', cooldown: 'waits for its cooldown', cc: 'waits out CC', waiting: 'waits' }

const icon = computed(() => (props.info ? stageIcon(props.info, props.block?.stage ?? 0) : null))
const seconds = (ticks: number) => `${toSeconds(ticks)} s`
const critText = computed(() => {
  const note = props.critNote
  if (!note) return null
  if (note.kind === 'expected') return null  // explained by the button's title
  const percent = (note.probability * 100).toFixed(note.probability < 0.1 ? 1 : 0)
  return `${note.crits} of ${note.attacks} attacks crit: ${percent} % (pseudo-random, estimate)`
})
const waits = computed(() => props.gaps.filter(g => g.kind !== 'delay'))
// Only moments the action can still reach: its delay can't go below 0.
const laterEvents = computed(() => props.otherEvents.filter(e => props.block?.anchor != null && e.tick >= props.block.anchor))

function onDelay(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (Number.isFinite(value) && value >= 0) emit('delay', value)
}

function startAt(tick: number) {
  const delay = props.block ? delayFor(props.block, tick) : null
  if (delay !== null) emit('delay', delay)
  listOpen.value = false
  axis.previewTick.value = null
}

watch(() => props.action?.id, () => { listOpen.value = false })
onBeforeUnmount(() => { axis.previewTick.value = null })
</script>

<style scoped>
/* As high as with an action, so selecting one doesn't move the timeline below. */
.detail { margin-bottom: 10px; padding: 10px; border-radius: 8px; background: var(--panel2); min-height: 112px; }
.head { display: flex; align-items: center; gap: 8px; }
.facts { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: var(--muted); margin: 4px 0 8px; }
.facts b { color: var(--text); font-weight: 600; }
.controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.field { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.field input { width: 76px; }
.grow { flex: 1; }
.startat { position: relative; }
.list { position: absolute; z-index: 5; top: 100%; left: 0; margin-top: 4px; width: 280px; max-height: 240px; overflow-y: auto;
  background: var(--panel); border: 1px solid var(--line); border-radius: 6px; padding: 4px; }
.opt { padding: 4px 8px; border-radius: 4px; font-size: 12px; cursor: pointer; display: flex; justify-content: space-between; gap: 8px; }
.opt:hover { background: var(--panel2); color: var(--accent); }
</style>
