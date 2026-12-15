<template>
  <div class="combo flex flex-col gap-3">
    <section class="card flex flex-wrap items-center gap-4 text-sm">
      <label class="flex items-center gap-2">Patch
        <select v-model="variant.patch">
          <option v-for="p in patches" :key="p.patch" :value="p.patch">{{ p.label }}</option>
        </select>
      </label>
      <label class="flex items-center gap-2">Distance
        <input v-model.number="variant.distance" type="number" min="0" step="25" class="w-20">
      </label>
      <label class="flex items-center gap-2">
        <input v-model="variant.allowDrafts" type="checkbox"> Use unvalidated drafts
      </label>
    </section>

    <section class="card flex flex-col gap-3">
      <div class="matchup">
        <MatchupCard side="blue" :build="variant.builds.blue" :data="data" :open="setupOpen === 'blue'" @toggle="toggleSetup('blue')" />
        <div class="vs">vs</div>
        <MatchupCard side="red" :build="variant.builds.red" :data="data" :open="setupOpen === 'red'" @toggle="toggleSetup('red')" />
      </div>
      <StatsRow v-if="result" :response="result.response" :tick="axis.hoverTick.value" :class="{ stale }" />
      <SetupArea v-if="setupOpen && data && variant.patch" :key="setupOpen" :side="setupOpen" :build="variant.builds[setupOpen]"
                 :data="data" :setup="setupInfo?.[setupOpen] ?? null"
                 :tooltips="tooltips?.side === setupOpen ? tooltips.response : null" />
    </section>

    <section class="card">
      <ComboTimeline :layouts="layouts" :lanes="variant.lanes" :champions="champions" :info="info" :events="events"
                     :active="active" :selected="selected" :failed="failure?.ref ?? null" :stale="stale"
                     @select="(side, id) => select(side, id)" @activate="side => (active = side)"
                     @delay="(side, id, s) => (find(side, id)!.delay = s)" />
      <ActionPalette v-if="data" :champion="champions[active].name" :slots="paletteSlots(variant.builds[active], data)"
                     :count="variant.lanes[active].length" @add="add" @clear="clearLane" />

      <div v-if="failure" class="banner mt-2">
        <b>{{ failure.shown.title }}:</b> {{ failure.shown.detail }}
        <span v-if="failure.shown.hint" class="note"> {{ failure.shown.hint }}</span>
        <span v-if="failure.shown.errorId" class="note"> (error id {{ failure.shown.errorId }})</span>
      </div>
      <ul v-if="result?.response.warnings.length" class="warnings note">
        <li v-for="(w, i) in result.response.warnings" :key="i">⚠ {{ champions[teamOf(w.actor)].name }} · {{ w.origin.name }}: {{ w.message }}</li>
      </ul>

      <ActionDetail :action="selectedAction" :block="selectedBlock" :gaps="selectedGaps"
                    :info="selectedAction && selected && data ? info(selected.side, selectedAction.slot) : null"
                    :champion="selected ? champions[selected.side].name : ''"
                    :other-events="selected ? events[otherSide(selected.side)] : []"
                    :error="failure && sameRef(failure.ref, selected) ? failure.shown.detail : null"
                    :inputs="selectedInputs" :crit-note="selectedCritNote" @param="(input, value) => setValue(selectedAction!.params, input, value)"
                    @delay="s => (selectedAction!.delay = s)" @crit="c => setCrit(variant.lanes, selectedAction!, c, chanceOf)"
                    @move="by => moveAction(selectedLane!, selectedAction!.id, by)" @remove="removeSelected" />
    </section>

    <section class="card">
      <ComboChart :response="result?.response ?? null" :champions="champions" :stale="stale" :items="data?.items ?? []"
                  :contribution="shownContribution" @contribution="side => (contributionSide = side)" />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError, type ShownError, describeError } from '@/utils/errors'
import { getJson, keepLatest, postJson } from '@/utils/fetch'
import { type ActionType, type ContributionResponse, type SetupResponse, type Side, type SimulationResponse, type TooltipResponse, SIDES, teamOf } from './api'
import { AXIS, createAxis } from './axis'
import { type PatchData, loadPatch, paletteSlots, slotInfo, unitOf } from './catalog'
import { HOTKEYS, isTyping } from './hotkeys'
import { castInputs, fitValues, scenarioInputs, setValue } from './inputs'
import { type LaneLayout, laneEvents, layoutLane } from './layout'
import { critForNewAttack, critNote, setCrit } from './crits'
import { snapshotAt } from './stats'
import { type ComboAction, type ComboRef, moveAction, newAction, newVariant, otherSide, removeAction, toRequest } from './variant'
import ActionDetail from './ActionDetail.vue'
import ActionPalette from './ActionPalette.vue'
import ComboChart from './ComboChart.vue'
import ComboTimeline from './ComboTimeline.vue'
import MatchupCard from './MatchupCard.vue'
import SetupArea from './SetupArea.vue'
import StatsRow from './StatsRow.vue'
import './combo.css'

type ActionRef = { side: Side; actionId: number } | null

// A list from the start, so comparing builds, combos or patches later adds UI, not a new state shape.
const variants = reactive([newVariant('Combo 1', null)])
const variant = computed(() => variants[0])

const patches = ref<{ patch: string; label: string }[]>([])
const data = shallowRef<PatchData | null>(null)
const active = ref<Side>('blue')
const selected = ref<ActionRef>(null)

const dateLabel = (timestamp: string) => new Date(timestamp).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

onMounted(async () => {
  const [latest, all] = await Promise.all([
    getJson<{ patch: string }>('/patch/', 'load the latest patch'),
    getJson<{ patch: string; preview?: boolean; updated_at?: string }[]>('/patch/all', 'load the patch list')
  ])
  patches.value = all.map(p => ({
    patch: p.patch,
    label: p.preview ? `${p.patch} (PBE preview)` : p.updated_at ? `${p.patch} (hotfix ${dateLabel(p.updated_at)})` : p.patch
  }))
  variant.value.patch ??= latest.patch
})

const loadLatestPatch = keepLatest(loadPatch)
watch(() => variant.value.patch, async patch => {
  if (!patch) return
  const loaded = await loadLatestPatch(patch)
  if (loaded) data.value = loaded
})

const champions = computed(() => Object.fromEntries(SIDES.map(side => {
  const unit = unitOf(variant.value.builds[side], data.value)
  return [side, { name: unit?.name ?? side, icon: unit?.icon ?? null }]
})) as Record<Side, { name: string; icon: string | null }>)

// The dummy never acts, and the simulation refuses its actions.
const canAct = (side: Side) => !!data.value?.champions.some(c => c.champion_id === variant.value.builds[side].championId)
for (const side of SIDES) {
  watch(() => !!variant.value.builds[side].dummy, isDummy => {
    if (!isDummy) return
    variant.value.lanes[side].splice(0)
    if (active.value === side) active.value = otherSide(side)
  })
}

const info = (side: Side, slot: ActionType) => slotInfo(slot, variant.value.builds[side], data.value!)

const setupOpen = ref<Side | null>(null)
const toggleSetup = (side: Side) => { setupOpen.value = setupOpen.value === side ? null : side }

// Simulation: every change to the request sends it again; only the newest answer is shown.
interface Result {
  response: SimulationResponse
  refs: ComboRef[]
  lanes: Record<Side, ComboAction[]>  // as sent: the layout reads the delays the response was computed with
  key: string
}
const result = shallowRef<Result | null>(null)
const failure = shallowRef<{ shown: ShownError; ref: ActionRef } | null>(null)

const built = computed(() => (data.value ? toRequest(variant.value, data.value) : null))
const requestKey = computed(() => (built.value?.request.combo.length ? JSON.stringify(built.value.request) : null))
const simulate = keepLatest((request: object) => postJson<SimulationResponse>('/simulation/v1', request, 'simulate the combo'))

watch(requestKey, async key => {
  const sent = built.value
  if (!key || !sent) {
    result.value = null
    failure.value = null
    return
  }
  const lanes = JSON.parse(JSON.stringify(variant.value.lanes)) as Record<Side, ComboAction[]>
  try {
    const response = await simulate(sent.request)
    if (response === null) return
    result.value = { response, refs: sent.refs, lanes, key }
    failure.value = null
  } catch (error) {
    const index = error instanceof ApiError ? error.actionIndex : null
    failure.value = { shown: describeError(error, 'simulate the combo'), ref: index === null ? null : sent.refs[index] ?? null }
  }
})

// The item values: the combo once per item of one side, asked only while the chart shows them.
const contributionSide = ref<Side | null>(null)
const contributionKey = computed(() =>
  requestKey.value && contributionSide.value ? JSON.stringify({ ...JSON.parse(requestKey.value), side: contributionSide.value }) : null)
const contribution = shallowRef<{ key: string; response: ContributionResponse | null; error: string | null } | null>(null)
const fetchContribution = keepLatest((body: string) =>
  postJson<ContributionResponse>('/simulation/contribution', JSON.parse(body), 'compute the item values'))

watch(contributionKey, async key => {
  if (!key) return
  try {
    const response = await fetchContribution(key)
    if (response !== null) contribution.value = { key, response, error: null }
  } catch (error) {
    contribution.value = { key, response: null, error: describeError(error, 'compute the item values').detail }
  }
})

// Only next to the combo it was computed for; until both answers are in, the chart shows it as computing.
const shownContribution = computed(() =>
  contribution.value && contribution.value.key === contributionKey.value && result.value?.key === requestKey.value
    ? contribution.value
    : null)

// The setup answer: which inputs the builds declare and their bounds. Asked again when a build changes, and the
// values in the state are fitted to it, since the simulation refuses values the build no longer allows.
const setupInfo = shallowRef<SetupResponse | null>(null)
const setupKey = computed(() => {
  const request = built.value?.request
  return request ? JSON.stringify({ blue: request.blue, red: request.red, allow_drafts: request.allow_drafts }) : null
})
const fetchSetup = keepLatest((body: string) => postJson<SetupResponse>('/simulation/setup', JSON.parse(body), 'load the setup'))

watch(setupKey, async key => {
  if (!key) {
    setupInfo.value = null
    return
  }
  try {
    const response = await fetchSetup(key)
    if (response === null) return
    setupInfo.value = response
    fitInputs(response)
  } catch {
    setupInfo.value = null  // the simulation fails with the same cause and shows it
  }
})

// The open side's tooltips with its build's numbers, asked again when a build changes (the opponent is the target).
const tooltips = shallowRef<{ side: Side; response: TooltipResponse } | null>(null)
const tooltipKey = computed(() => setupKey.value && setupOpen.value && variant.value.patch
  ? JSON.stringify({ ...JSON.parse(setupKey.value), actor: setupOpen.value, patch: variant.value.patch })
  : null)
const fetchTooltips = keepLatest((body: string) => postJson<TooltipResponse>('/simulation/tooltips', JSON.parse(body), 'load the tooltips'))

watch(tooltipKey, async key => {
  if (!key) return
  try {
    const response = await fetchTooltips(key)
    if (response !== null) tooltips.value = { side: JSON.parse(key).actor, response }
  } catch {
    tooltips.value = null  // like the setup answer: the simulation shows the cause
  }
})

function replaceIfChanged<T>(current: T, fitted: T, assign: (value: T) => void) {
  if (JSON.stringify(current) !== JSON.stringify(fitted)) assign(fitted)
}

function fitInputs(setup: SetupResponse) {
  for (const side of SIDES) {
    const { inputs } = setup[side]
    const build = variant.value.builds[side]
    replaceIfChanged(build.scenario, fitValues(build.scenario, scenarioInputs(inputs)), v => { build.scenario = v })
    for (const action of variant.value.lanes[side]) {
      const fitted = fitValues(action.params, castInputs(inputs, action.slot)) as Record<string, number>
      replaceIfChanged(action.params, fitted, v => { action.params = v })
    }
  }
}

const stale = computed(() => !!result.value && (result.value.key !== requestKey.value || !!failure.value))

const layouts = computed(() => {
  const r = result.value
  if (!r) return null
  return Object.fromEntries(SIDES.map(side => [side, layoutLane(r.response, r.refs, r.lanes[side], side)])) as Record<Side, LaneLayout>
})

const events = computed(() => Object.fromEntries(SIDES.map(side => [side,
  result.value && layouts.value ? laneEvents(layouts.value[side], result.value.response, side, slot => info(side, slot).name) : []])) as
  Record<Side, ReturnType<typeof laneEvents>>)

const endTick = computed(() => {
  if (!result.value || !layouts.value) return 90
  const ends = SIDES.flatMap(side => layouts.value![side].blocks.map(b => b.end))
  return Math.max(result.value.response.last_action_tick, ...ends)
})

const axis = createAxis(endTick)
provide(AXIS, axis)

// Editing the combo
const find = (side: Side, id: number) => variant.value.lanes[side].find(a => a.id === id)
const sameRef = (a: ActionRef, b: ActionRef) => !!a && !!b && a.side === b.side && a.actionId === b.actionId
const selectedLane = computed(() => (selected.value ? variant.value.lanes[selected.value.side] : null))
const selectedAction = computed(() => (selected.value ? find(selected.value.side, selected.value.actionId) ?? null : null))
const selectedBlock = computed(() =>
  layouts.value && selected.value
    ? layouts.value[selected.value.side].blocks.find(b => b.actionId === selected.value!.actionId) ?? null
    : null)
const selectedGaps = computed(() =>
  layouts.value && selected.value
    ? layouts.value[selected.value.side].gaps.filter(g => g.actionId === selected.value!.actionId)
    : [])

const selectedInputs = computed(() =>
  setupInfo.value && selected.value && selectedAction.value
    ? castInputs(setupInfo.value[selected.value.side].inputs, selectedAction.value.slot)
    : [])

// The lane's attacks against one target share the pseudo-random streak; each uses its crit chance at its start.
const selectedCritNote = computed(() => {
  if (!selected.value || selectedAction.value?.slot !== 'ba') return null
  const side = selected.value.side
  const attacks = variant.value.lanes[side].filter(a => a.slot === 'ba')
  return critNote(attacks.map(a => a.crit), attacks.map(a => critChanceAt(side, a.id)))
})

// A new attack, not simulated yet, gets the chance at the lane's end.
function critChanceAt(side: Side, actionId: number): number {
  const blocks = layouts.value?.[side].blocks ?? []
  const runs = blocks.filter(b => b.actionId === actionId)
  const tick = runs.length ? runs[runs.length - 1].start : blocks.length ? blocks[blocks.length - 1].end : null
  const snapshot = tick !== null && result.value ? snapshotAt(result.value.response, side, tick) : null
  return snapshot?.stats.crit_chance ?? setupInfo.value?.[side].stats.crit_chance ?? 0
}

const chanceOf = (side: Side, attack: ComboAction) => critChanceAt(side, attack.id)

function select(side: Side, actionId: number) {
  selected.value = { side, actionId }
  active.value = side
}

function add(slot: ActionType) {
  if (!data.value || !canAct(active.value) || info(active.value, slot).rank === 0) return
  const action = newAction(slot)
  if (slot === 'ba') action.crit = critForNewAttack(variant.value.lanes, active.value, chanceOf, critChanceAt(active.value, action.id))
  variant.value.lanes[active.value].push(action)
  select(active.value, action.id)
}

function removeSelected() {
  if (!selected.value || !selectedLane.value) return
  const lane = selectedLane.value
  const index = lane.findIndex(a => a.id === selected.value!.actionId)
  removeAction(lane, selected.value.actionId)
  const neighbour = lane[Math.min(index, lane.length - 1)]
  selected.value = neighbour ? { side: selected.value.side, actionId: neighbour.id } : null
}

function clearLane() {
  variant.value.lanes[active.value].splice(0)
  if (selected.value?.side === active.value) selected.value = null
}

function selectNeighbour(by: -1 | 1) {
  if (!selected.value || !selectedLane.value) return
  const lane = selectedLane.value
  const next = lane[lane.findIndex(a => a.id === selected.value!.actionId) + by]
  if (next) selected.value = { side: selected.value.side, actionId: next.id }
}

function onKey(event: KeyboardEvent) {
  if (isTyping(event) || event.ctrlKey || event.metaKey || event.altKey) return
  const key = event.key.toLowerCase()
  if (HOTKEYS[key]) add(HOTKEYS[key])
  else if (key === 'tab') active.value = otherSide(active.value)
  else if (key === 'delete' || key === 'backspace') removeSelected()
  else if (key === 'arrowleft') selectNeighbour(-1)
  else if (key === 'arrowright') selectNeighbour(1)
  else return
  event.preventDefault()
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<style scoped>
.matchup { display: grid; grid-template-columns: 1fr auto 1fr; gap: 10px; align-items: stretch; }
.vs { align-self: center; color: var(--muted); font-weight: 700; }
.stale { opacity: .55; }
@media (max-width: 700px) { .matchup { grid-template-columns: 1fr; } }
.warnings { margin-top: 8px; display: flex; flex-direction: column; gap: 2px; }
</style>
