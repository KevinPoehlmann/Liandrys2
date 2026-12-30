<template>
  <div class="combo flex flex-col gap-3">
    <!-- The router renders this page only after the layout is mounted, so the header exists. `combo` brings the colors along. -->
    <Teleport to="#header-controls">
      <div class="combo flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <label class="flex items-center gap-2">Patch
          <select v-model="state.patch" :title="patchNote(state.patch)">
            <option v-for="p in patches" :key="p.patch" :value="p.patch">{{ p.label }}</option>
          </select>
        </label>
        <label class="flex items-center gap-2">
          <input v-model="state.allowDrafts" type="checkbox"> Use Unvalidated Drafts
        </label>
      </div>
    </Teleport>

    <section class="card flex flex-col gap-3">
      <div class="matchup">
        <template v-for="side in SIDES" :key="side">
          <div v-if="side === 'red'" class="between">
            <span class="vs">vs</span>
            <label class="distance" title="The distance between the two champions, in units">Distance
              <input v-model.number="state.distance" type="number" min="0" step="25">
            </label>
          </div>
          <!-- The variant being edited is the wide card, the other one is small. -->
          <div class="variants">
            <template v-for="(v, i) in state.variants[side]" :key="v.id">
              <MatchupCard v-if="v.id === activeVariant(state, side).id" :side="side" :build="v.build" :data="data"
                           :open="setupOpen === side" :label="compared === side ? labels[side][i] : undefined" class="grow"
                           @toggle="toggleSetup(side)" />
              <VariantCard v-else :side="side" :build="v.build" :data="data" :label="labels[side][i]"
                           @show="edit(side, v.id)" @remove="remove(side, v.id)" />
            </template>
            <button v-if="canDuplicate(state, side)" type="button" class="add"
                    title="Compare: a copy of this build and combo, then change what should differ" @click="duplicate(side)">+</button>
          </div>
        </template>
      </div>
      <label v-if="compared" class="flex items-center gap-2 text-sm" :class="compared === 'red' ? 'self-end' : 'self-start'">
        Patch of {{ shownName }}
        <select :value="fight.patch" :title="patchNote(fight.patch)" @change="setVariantPatch(state, activeVariant(state, compared), ($event.target as HTMLSelectElement).value)">
          <option v-for="p in patches" :key="p.patch" :value="p.patch">{{ p.label }}</option>
        </select>
      </label>
      <StatsRow v-if="result" :response="result.response" :tick="axis.hoverTick.value" :class="{ stale }" />
      <SetupArea v-if="setupOpen && data && fight.patch" :key="`${setupOpen}-${state.active[setupOpen]}`" :side="setupOpen"
                 :build="fight.builds[setupOpen]"
                 :data="data" :setup="isPicked(setupOpen) ? setupInfo?.[setupOpen] ?? null : null"
                 :tooltips="tooltips?.side === setupOpen ? tooltips.response : null" />
    </section>

    <section class="card">
      <ActionDetail :action="selectedAction" :block="selectedBlock" :gaps="selectedGaps"
                    :info="selectedAction && selected && data ? info(selected.side, selectedAction.slot) : null"
                    :champion="selected ? champions[selected.side].name : ''"
                    :other-events="selected ? events[otherSide(selected.side)] : []"
                    :error="failure && sameRef(failure.ref, selected) ? failure.shown.detail : null"
                    :inputs="selectedInputs" :crit-note="selectedCritNote" @param="(input, value) => setValue(selectedAction!.params, input, value)"
                    @delay="s => (selectedAction!.delay = s)" @crit="c => setCrit(fight.lanes, selectedAction!, c, chanceOf)"
                    @move="by => moveAction(selectedLane!, selectedAction!.id, by)" @remove="removeSelected" />
      <ActionPalette v-if="data" :champion="champions[active].name" :slots="paletteSlots(fight.builds[active], data)"
                     :count="fight.lanes[active].length" @add="add" @clear="clearLane" />
      <ComboTimeline :lanes="timelineLanes" :active="laneKey(active, activeVariant(state, active).id)" :selected="selected"
                     @select="selectInLanes" @activate="activateLane" @delay="(side, id, s) => (findInVariants(side, id)!.delay = s)" />

      <div v-if="failure" class="banner mt-2">
        <b>{{ failure.shown.title }}:</b> {{ failure.shown.detail }}
        <span v-if="failure.shown.hint" class="note"> {{ failure.shown.hint }}</span>
        <span v-if="failure.shown.errorId" class="note"> (error id {{ failure.shown.errorId }})</span>
      </div>
      <ul v-if="result?.response.warnings.length" class="warnings note">
        <li v-for="(w, i) in result.response.warnings" :key="i">⚠ {{ champions[teamOf(w.actor)].name }} · {{ w.origin.name }}: {{ w.message }}</li>
      </ul>
    </section>

    <section class="card">
      <ComboChart :response="result?.response ?? null" :champions="champions" :stale="stale" :items="data?.items ?? []"
                  :contribution="shownContribution" :comparisons="comparisons" :compared-side="compared" :source-info="sourceInfo"
                  @contribution="side => (contributionSide = side)" @show="showFight" />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, reactive, ref, shallowReactive, shallowRef, watch, watchEffect } from 'vue'
import { ApiError, type ShownError, describeError } from '@/utils/errors'
import { getJson, keepLatest, postJson } from '@/utils/fetch'
import { type ActionType, type ContributionResponse, type Origin, type SetupResponse, type Side, type SimulationResponse, type TooltipResponse, SIDES, teamOf } from './api'
import { AXIS, createAxis } from './axis'
import { type PatchData, loadPatch, originInfo, paletteSlots, slotInfo, unitOf } from './catalog'
import { HOTKEYS, isTyping } from './hotkeys'
import { castInputs, fitValues, scenarioInputs, setValue } from './inputs'
import { type LaneEvent, type LaneLayout, type TimelineLane, laneEvents, layoutLane } from './layout'
import { critForNewAttack, critNote, setCrit } from './crits'
import { snapshotAt } from './stats'
import type { ComparedFight } from './compare'
import {
  type Build, type ComboAction, type ComboRef, type Fight, activeFightKey, activeVariant, canDuplicate, comparedSide, duplicateVariant,
  fightKeyFor, fightsOf, moveAction, newAction, newState, otherSide, removeAction, removeVariant, setVariantPatch, toRequest, toSetupRequest,
  variantLabels
} from './variant'
import ActionDetail from './ActionDetail.vue'
import ActionPalette from './ActionPalette.vue'
import ComboChart from './ComboChart.vue'
import ComboTimeline from './ComboTimeline.vue'
import MatchupCard from './MatchupCard.vue'
import SetupArea from './SetupArea.vue'
import StatsRow from './StatsRow.vue'
import VariantCard from './VariantCard.vue'
import './combo.css'

type ActionRef = { side: Side; actionId: number } | null

// Each side holds variants; one side at a time compares its variants, each in a fight against the other side's.
const state = reactive(newState(null))
const fights = computed(() => fightsOf(state))
const fight = computed(() => fights.value.find(f => f.key === activeFightKey(state))!)
const compared = computed(() => comparedSide(state))

const patches = ref<{ patch: string; label: string; note?: string }[]>([])
const patchNote = (patch: string | null) => patches.value.find(p => p.patch === patch)?.note
const patchData = shallowReactive(new Map<string, PatchData>())
const data = shallowRef<PatchData | null>(null)  // the shown fight's; the last one stays until the next is loaded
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
    label: p.preview ? `${p.patch} PBE` : p.patch,
    note: p.preview ? 'PBE preview' : p.updated_at ? `With the hotfix of ${dateLabel(p.updated_at)}` : undefined
  }))
  state.patch ??= latest.patch
})

// Every fight's patch is loaded once; a fight is sent only with its own patch's data.
const loading = new Set<string>()
watch(() => [...new Set(fights.value.map(f => f.patch))], async used => {
  for (const patch of used) {
    if (!patch || patchData.has(patch) || loading.has(patch)) continue
    loading.add(patch)
    try {
      patchData.set(patch, await loadPatch(patch))
    } finally {
      loading.delete(patch)
    }
  }
}, { immediate: true })
const dataOf = (f: Fight) => (f.patch ? patchData.get(f.patch) ?? null : null)
watchEffect(() => {
  const loaded = dataOf(fight.value)
  if (loaded) data.value = loaded
})

const champions = computed(() => Object.fromEntries(SIDES.map(side => {
  const unit = unitOf(fight.value.builds[side], data.value)
  return [side, { name: unit?.name ?? (side === 'blue' ? 'Blue' : 'Red'), icon: unit?.icon ?? null }]
})) as Record<Side, { name: string; icon: string | null }>)

// The dummy never acts, and the simulation refuses its actions.
const canAct = (side: Side) => !!data.value?.champions.some(c => c.champion_id === fight.value.builds[side].championId)
for (const side of SIDES) {
  watch(() => !!fight.value.builds[side].dummy, isDummy => {
    if (!isDummy) return
    fight.value.lanes[side].splice(0)
    if (active.value === side) active.value = otherSide(side)
  })
}

const info = (side: Side, slot: ActionType) => slotInfo(slot, fight.value.builds[side], data.value!)

const setupOpen = ref<Side | null>(null)
const toggleSetup = (side: Side) => { setupOpen.value = setupOpen.value === side ? null : side }

// Variants
const nameOf = (build: Build) => unitOf(build, data.value)?.name ?? 'Unpicked'
const labels = computed(() => Object.fromEntries(SIDES.map(side => [side, variantLabels(state, side, nameOf)])) as Record<Side, string[]>)
const plainLabels = computed(() => Object.fromEntries(SIDES.map(side => [side, variantLabels(state, side, nameOf, false)])) as
  Record<Side, string[]>)
const shownName = computed(() => {
  const side = compared.value
  return side ? plainLabels.value[side][state.variants[side].indexOf(activeVariant(state, side))] : ''
})

function showVariant(side: Side, id: number) {
  if (state.active[side] === id) return
  state.active[side] = id
  if (selected.value?.side === side) selected.value = null
}

// Clicking the small card: it becomes the wide one, with its setup open.
function edit(side: Side, id: number) {
  showVariant(side, id)
  setupOpen.value = side
}

function duplicate(side: Side) {
  if (duplicateVariant(state, side) && selected.value?.side === side) selected.value = null
}

function remove(side: Side, id: number) {
  removeVariant(state, side, id)
  if (selected.value?.side === side) selected.value = null
}

// A click on a fight in the chart's comparison shows it.
function showFight(key: string) {
  const side = compared.value
  const index = fights.value.findIndex(f => f.key === key)
  if (side && index >= 0) showVariant(side, state.variants[side][index].id)
}

// Simulation: every change to a fight's request sends it again; per fight only the newest answer counts.
interface Result {
  response: SimulationResponse
  refs: ComboRef[]
  lanes: Record<Side, ComboAction[]>  // as sent: the layout reads the delays the response was computed with
  key: string
}
interface FightRun {
  result: Result | null
  failure: { shown: ShownError; ref: ActionRef } | null
}
const runs = shallowReactive(new Map<string, FightRun>())
const simulators = new Map<string, (request: object) => Promise<SimulationResponse | null>>()

const builtFights = computed(() => Object.fromEntries(fights.value.map(f => {
  const catalog = dataOf(f)
  return [f.key, catalog ? toRequest(f, catalog) : null]
})))
const requestKeys = computed(() => Object.fromEntries(Object.entries(builtFights.value).map(([key, sent]) =>
  [key, sent?.request.combo.length ? JSON.stringify(sent.request) : null])))

watch(requestKeys, (keys, old) => {
  for (const fightKey of [...runs.keys()]) {
    if (fightKey in keys) continue
    runs.delete(fightKey)
    simulators.delete(fightKey)
  }
  for (const [fightKey, key] of Object.entries(keys)) if (key !== old?.[fightKey]) simulateFight(fightKey, key)
}, { immediate: true })

async function simulateFight(fightKey: string, key: string | null) {
  const sent = builtFights.value[fightKey]
  const sentFight = fights.value.find(f => f.key === fightKey)
  if (!key || !sent || !sentFight) {
    runs.set(fightKey, { result: null, failure: null })
    return
  }
  const lanes = JSON.parse(JSON.stringify(sentFight.lanes)) as Record<Side, ComboAction[]>
  let simulate = simulators.get(fightKey)
  if (!simulate) {
    simulate = keepLatest((request: object) => postJson<SimulationResponse>('/simulation/v1', request, 'simulate the combo'))
    simulators.set(fightKey, simulate)
  }
  try {
    const response = await simulate(sent.request)
    if (response === null || simulators.get(fightKey) !== simulate) return
    runs.set(fightKey, { result: { response, refs: sent.refs, lanes, key }, failure: null })
  } catch (error) {
    if (simulators.get(fightKey) !== simulate) return
    const index = error instanceof ApiError ? error.actionIndex : null
    const failure = { shown: describeError(error, 'simulate the combo'), ref: index === null ? null : sent.refs[index] ?? null }
    runs.set(fightKey, { result: runs.get(fightKey)?.result ?? null, failure })
  }
}

const built = computed(() => builtFights.value[fight.value.key] ?? null)
const requestKey = computed(() => requestKeys.value[fight.value.key] ?? null)
const result = computed(() => runs.get(fight.value.key)?.result ?? null)
const failure = computed(() => runs.get(fight.value.key)?.failure ?? null)

// The chart's comparison: every fight while a side compares, named like its variant.
const comparisons = computed<ComparedFight[]>(() => {
  const side = compared.value
  if (!side) return []
  return fights.value.map((f, i) => {
    const run = runs.get(f.key)
    return {
      key: f.key,
      name: labels.value[side][i],
      icon: unitOf(f.builds[side], dataOf(f) ?? data.value)?.icon ?? null,
      active: f.key === fight.value.key,
      response: run?.failure ? null : run?.result?.response ?? null,
      error: run?.failure?.shown.detail ?? (dataOf(f) && !requestKeys.value[f.key] ? 'Nothing to simulate: pick both champions' : null)
    }
  })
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
// For an unpicked side the answer is about the stand-in dummy.
const isPicked = (side: Side) => !!unitOf(fight.value.builds[side], data.value)
const setupInfo = shallowRef<SetupResponse | null>(null)
const setupKey = computed(() => {
  const catalog = dataOf(fight.value)
  return catalog ? JSON.stringify(toSetupRequest(fight.value, catalog)) : null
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
const tooltipKey = computed(() => setupKey.value && setupOpen.value && fight.value.patch
  ? JSON.stringify({ ...JSON.parse(setupKey.value), actor: setupOpen.value, patch: fight.value.patch })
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
  for (const side of SIDES.filter(isPicked)) {
    const { inputs } = setup[side]
    const build = fight.value.builds[side]
    replaceIfChanged(build.scenario, fitValues(build.scenario, scenarioInputs(inputs)), v => { build.scenario = v })
    for (const action of fight.value.lanes[side]) {
      const fitted = fitValues(action.params, castInputs(inputs, action.slot)) as Record<string, number>
      replaceIfChanged(action.params, fitted, v => { action.params = v })
    }
  }
}

const stale = computed(() => !!result.value && (result.value.key !== requestKey.value || !!failure.value))

// What the timeline draws, per fight from its last answer.
const infoIn = (f: Fight, side: Side, slot: ActionType) => slotInfo(slot, f.builds[side], dataOf(f) ?? data.value!)

function viewOf(f: Fight) {
  const r = runs.get(f.key)?.result
  if (!r) return null
  const layouts = Object.fromEntries(SIDES.map(side => [side, layoutLane(r.response, r.refs, r.lanes[side], side)])) as Record<Side, LaneLayout>
  const events = Object.fromEntries(SIDES.map(side =>
    [side, laneEvents(layouts[side], r.response, side, slot => infoIn(f, side, slot).name)])) as Record<Side, LaneEvent[]>
  return { layouts, events }
}

const sourceInfo = (side: Side, origin: Origin) => {
  const patchData = dataOf(fight.value) ?? data.value
  return patchData ? originInfo(origin, fight.value.builds[side], patchData) : null
}

const views = computed(() => Object.fromEntries(fights.value.map(f => [f.key, viewOf(f)])))
const layouts = computed(() => views.value[fight.value.key]?.layouts ?? null)
const events = computed(() => views.value[fight.value.key]?.events ?? { blue: [], red: [] })

// A lane per variant; each is laid out from its own fight, the opponent's from the shown one.
const laneKey = (side: Side, variantId: number) => `${side}:${variantId}`

const timelineLanes = computed<TimelineLane[]>(() => SIDES.flatMap(side => state.variants[side].map((v, i) => {
  const key = fightKeyFor(state, side, v)
  const f = fights.value.find(f => f.key === key)!
  const view = views.value[key]
  const run = runs.get(key)
  return {
    key: laneKey(side, v.id),
    side,
    name: plainLabels.value[side][i],
    icon: unitOf(v.build, dataOf(f) ?? data.value)?.icon ?? null,
    actions: v.lane,
    layout: view?.layouts[side] ?? null,
    info: slot => infoIn(f, side, slot),
    snapTicks: (view?.events[otherSide(side)] ?? []).map(e => e.tick),
    failed: run?.failure?.ref?.side === side ? run.failure.ref.actionId : null,
    stale: !!run?.result && (run.result.key !== requestKeys.value[key] || !!run.failure)
  }
})))

// Acting in the other variant's lane shows that variant first, so the palette and the detail panel are about it.
const variantWith = (side: Side, actionId: number) => state.variants[side].find(v => v.lane.some(a => a.id === actionId))
const findInVariants = (side: Side, actionId: number) => variantWith(side, actionId)?.lane.find(a => a.id === actionId)

function activateLane(key: string) {
  const [side, id] = key.split(':') as [Side, string]
  showVariant(side, Number(id))
  active.value = side
}

function selectInLanes(side: Side, actionId: number) {
  const variant = variantWith(side, actionId)
  if (variant) showVariant(side, variant.id)
  select(side, actionId)
}

const endTick = computed(() => {
  if (!result.value || !layouts.value) return 90
  const ends = SIDES.flatMap(side => layouts.value![side].blocks.map(b => b.end))
  const comparedEnds = comparisons.value.map(c => c.response?.last_action_tick ?? 0)
  return Math.max(result.value.response.last_action_tick, ...ends, ...comparedEnds)
})

const axis = createAxis(endTick)
provide(AXIS, axis)

// Editing the combo
const find = (side: Side, id: number) => fight.value.lanes[side].find(a => a.id === id)
const sameRef = (a: ActionRef, b: ActionRef) => !!a && !!b && a.side === b.side && a.actionId === b.actionId
const selectedLane = computed(() => (selected.value ? fight.value.lanes[selected.value.side] : null))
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
  const attacks = fight.value.lanes[side].filter(a => a.slot === 'ba')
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
  if (slot === 'ba') action.crit = critForNewAttack(fight.value.lanes, active.value, chanceOf, critChanceAt(active.value, action.id))
  fight.value.lanes[active.value].push(action)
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
  fight.value.lanes[active.value].splice(0)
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
.between { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; }
.vs { color: var(--muted); font-weight: 700; }
.distance { display: flex; flex-direction: column; align-items: center; font-size: 11px; color: var(--muted); }
.distance input { width: 64px; font-size: 13px; text-align: center; color: var(--text); }
.variants { display: flex; gap: 6px; align-items: stretch; }
.add { flex: none; width: 32px; border-radius: 10px; border: 1px dashed var(--line); color: var(--muted); font-size: 18px; }
.add:hover { color: var(--text); border-color: var(--muted); }
.stale { opacity: .55; }
@media (max-width: 700px) { .matchup { grid-template-columns: 1fr; } }
.warnings { margin-top: 8px; display: flex; flex-direction: column; gap: 2px; }
</style>
