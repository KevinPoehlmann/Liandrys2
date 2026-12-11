<template>
  <!-- The legacy pickers translate between the state's stable keys and the patch's objects; the step "Setup panel" replaces them. -->
  <div class="setup" :class="side">
    <div>
      <h4>Champion and level</h4>
      <div class="flex items-start gap-4">
        <ChampionSelector :champion="champion" :team="side" @select="pickChampion" />
        <div class="flex flex-col gap-2">
          <span class="stepper">Level
            <button class="btn" :disabled="build.level <= 1" @click="setLevel(build.level - 1)">−</button>
            <b>{{ build.level }}</b>
            <button class="btn" :disabled="build.level >= 18" @click="setLevel(build.level + 1)">+</button>
          </span>
          <div v-if="champion" class="ranks">
            <div v-for="slot in SLOTS" :key="slot" class="rank">
              <img :src="imageUrl(champion[slot].image)" class="icon" :alt="slot" :title="champion[slot].name">
              <button class="arrow" :disabled="!canStep(slot, 1)" @click="step(slot, 1)">▲</button>
              <button class="arrow" :disabled="!canStep(slot, -1)" @click="step(slot, -1)">▼</button>
              <span class="pips"><i v-for="n in champion[slot].maxrank" :key="n" :class="{ on: n <= build.abilityPoints[slot] }" /></span>
            </div>
          </div>
          <span v-if="champion" class="note">{{ spentPoints }} / {{ build.level }} points</span>
        </div>
      </div>
    </div>
    <div>
      <h4>Items</h4>
      <ItemSelector :items="items" @update="setItems" />
    </div>
    <div>
      <h4>Summoner spells</h4>
      <SummonerspellSelector :spells="summonerspells" @update="setSummonerspells" />
    </div>
    <div>
      <h4>Runes</h4>
      <RuneSelector :runes="runes" @update="setRunes" />
    </div>
    <div class="wide">
      <h4>Scenario inputs</h4>
      <div v-if="shownInputs.length" class="inputs">
        <InputField v-for="input in shownInputs" :key="input.name" :input="input" :value="valueOf(build.scenario, input)" show-origin
                    @set="value => setValue(build.scenario, input, value)" />
      </div>
      <span v-else class="note">{{ inputs ? 'Nothing in this build asks for a scenario input.' : 'Loading…' }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, provide } from 'vue'
import { type Slot, SLOTS, canChange, defaultPoints } from '@/utils/abilityPoints'
import type { ScenarioInput, Side } from './api'
import { type ChampionEntry, type ItemEntry, type PatchData, type SummonerEntry, imageUrl } from './catalog'
import { scenarioInputs, setValue, valueOf } from './inputs'
import { type LegacyRunes, fromLegacyRunes, toLegacyRunes } from './runes'
import type { Build } from './variant'
import InputField from './InputField.vue'
import ChampionSelector from './legacy/ChampionSelector.vue'
import ItemSelector from './legacy/ItemSelector.vue'
import RuneSelector from './legacy/RuneSelector.vue'
import SummonerspellSelector from './legacy/SummonerspellSelector.vue'

// `inputs`: the side's inputs from the last setup answer, null before the first one.
const props = defineProps<{ side: Side; build: Build; data: PatchData; patch: string; inputs: ScenarioInput[] | null }>()

const shownInputs = computed(() => scenarioInputs(props.inputs ?? []))

// What the legacy pickers inject.
provide('champions', computed(() => props.data.champions))
provide('items', computed(() => props.data.items))
provide('runes', computed(() => props.data.runes))
provide('summonerspells', computed(() => props.data.summonerspells))
provide('patchContext', computed(() => ({ patch: props.patch })))

const champion = computed(() => props.data.champions.find(c => c.champion_id === props.build.championId) ?? null)

function pickChampion(picked: ChampionEntry | null) {
  if (!picked) return  // closing the picker
  props.build.championId = picked.champion_id
  props.build.abilityPoints = defaultPoints(picked, props.build.level)
  if (props.build.summonerspells.every(s => s === null)) props.build.summonerspells = ['SummonerFlash', 'SummonerDot']
}

// A level change starts from the usual skill order again; ▲▼ adjust it.
function setLevel(level: number) {
  props.build.level = Math.min(18, Math.max(1, level))
  if (champion.value) props.build.abilityPoints = defaultPoints(champion.value, props.build.level)
}

const spentPoints = computed(() => SLOTS.reduce((sum, slot) => sum + props.build.abilityPoints[slot], 0))
const canStep = (slot: Slot, by: 1 | -1) => !!champion.value && canChange(champion.value, props.build.abilityPoints, slot, by, props.build.level)
function step(slot: Slot, by: 1 | -1) {
  if (canStep(slot, by)) props.build.abilityPoints[slot] += by
}

const items = computed(() => props.build.items.map(id => props.data.items.find(i => i.item_id === id) ?? null))
const setItems = (picked: (ItemEntry | null)[]) => { props.build.items = picked.map(item => item?.item_id ?? null) }

const summonerspells = computed(() => props.build.summonerspells.map(key => props.data.summonerspells.find(s => s.key === key) ?? null))
const setSummonerspells = (picked: (SummonerEntry | null)[]) => { props.build.summonerspells = picked.map(spell => spell?.key ?? null) }

const runes = computed(() => toLegacyRunes(props.build.runes, props.build.runeTrees, props.data.runes))
function setRunes(legacy: LegacyRunes) {
  const { refs, trees } = fromLegacyRunes(legacy)
  props.build.runes = refs
  props.build.runeTrees = trees
}
</script>

<style scoped>
.setup { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px; padding: 12px;
  border-radius: 10px; border: 2px solid var(--accent); }
.setup.blue { background: color-mix(in srgb, var(--blue) 6%, var(--panel)); }
.setup.red { background: color-mix(in srgb, var(--red) 6%, var(--panel)); }
.wide { grid-column: 1 / -1; }
.inputs { display: flex; flex-direction: column; gap: 6px; }
h4 { margin: 0 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.stepper { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; }
.ranks { display: flex; gap: 10px; }
.rank { display: grid; grid-template-columns: auto auto; gap: 2px 4px; align-items: center; justify-items: center; }
.rank .icon { grid-row: span 2; }
.rank .pips { grid-column: span 2; }
.arrow { font-size: 9px; line-height: 1; color: var(--muted); }
.arrow:disabled { opacity: .25; }
</style>
