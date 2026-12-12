<template>
  <!-- The legacy pickers translate between the state's stable keys and the patch's objects; the step "Setup panel" replaces them.
       The item shop sits below the row of items, summoner spells and runes, so it gets the whole width. -->
  <div class="setup" :class="side" :style="background">
    <div class="wide">
      <h4>{{ build.dummy ? 'Target dummy' : 'Champion and level' }}</h4>
      <div class="flex flex-wrap items-start gap-4">
        <button type="button" class="unit" :title="picking ? 'close the picker' : 'change'" @click="picking = !picking">
          <img v-if="unit" :src="unit.icon" class="portrait" alt="">
          <span v-else class="portrait" />
          <span>{{ unit?.name ?? 'Pick a champion' }} <span class="note">{{ picking ? '▴' : '▾' }}</span></span>
        </button>
        <div v-if="build.dummy" class="flex flex-col gap-2">
          <span class="stepper">Bonus health
            <button class="btn" :disabled="!build.dummy.bonusHealth" @click="stepDummy('bonusHealth', -HEALTH_STEP)">−</button>
            <input type="number" :value="build.dummy.bonusHealth" min="0" :step="HEALTH_STEP" class="w-20"
                   @change="setDummy('bonusHealth', $event)">
            <button class="btn" @click="stepDummy('bonusHealth', HEALTH_STEP)">+</button>
          </span>
          <span class="stepper">Bonus armor and magic resist
            <button class="btn" :disabled="!build.dummy.bonusResistances" @click="stepDummy('bonusResistances', -RESIST_STEP)">−</button>
            <input type="number" :value="build.dummy.bonusResistances" min="0" :step="RESIST_STEP" class="w-16"
                   @change="setDummy('bonusResistances', $event)">
            <button class="btn" @click="stepDummy('bonusResistances', RESIST_STEP)">+</button>
          </span>
          <span class="note">Like the Practice Tool: 1000 health, 0 armor and magic resist, level 1; it never acts and stops at 1 health.</span>
        </div>
        <div v-else-if="champion" class="flex flex-col gap-2">
          <span class="stepper">Level
            <button class="btn" :disabled="build.level <= 1" @click="setLevel(build.level - 1)">−</button>
            <b>{{ build.level }}</b>
            <button class="btn" :disabled="build.level >= 18" @click="setLevel(build.level + 1)">+</button>
          </span>
          <div class="ranks">
            <div v-for="slot in SLOTS" :key="slot" class="rank">
              <img :src="imageUrl(champion[slot].image)" class="icon" :alt="slot" :title="champion[slot].name">
              <button class="arrow" :disabled="!canStep(slot, 1)" @click="step(slot, 1)">▲</button>
              <button class="arrow" :disabled="!canStep(slot, -1)" @click="step(slot, -1)">▼</button>
              <span class="pips"><i v-for="n in champion[slot].maxrank" :key="n" :class="{ on: n <= build.abilityPoints[slot] }" /></span>
            </div>
          </div>
          <span class="note">{{ spentPoints }} / {{ build.level }} points</span>
        </div>
      </div>
      <ChampionPicker v-if="picking" class="mt-3" :champions="data.champions" :selected="build.championId" :dummy="!!build.dummy"
                      @pick="pickChampion" @dummy="pickDummy" />
    </div>
    <div ref="itemArea" class="items" @click="openShop(null)">
      <h4>Items</h4>
      <div class="slots">
        <button v-for="(item, slot) in items" :key="slot" type="button" class="slot" :class="{ on: itemSlot === slot }"
                :title="slotTitle(item)" @click.stop="openShop(slot)">
          <img v-if="item" :src="imageUrl(item.image)" alt="">
        </button>
      </div>
      <span class="gold"><img :src="goldIcon" alt="gold">{{ totalGold(build.items, data.items) }}</span>
    </div>
    <div v-if="!build.dummy">
      <h4>Summoner spells</h4>
      <SummonerspellSelector :spells="summonerspells" @update="setSummonerspells" />
    </div>
    <div v-if="!build.dummy">
      <h4>Runes</h4>
      <RuneSelector :runes="runes" @update="setRunes" />
    </div>
    <div v-if="itemSlot !== null" ref="shop" class="wide">
      <ItemPicker :items="data.items" :slot="itemSlot" :selected="build.items[itemSlot]"
                  @pick="pickItem" @clear="build.items[itemSlot!] = null" @close="itemSlot = null" />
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
import { computed, onBeforeUnmount, onMounted, provide, ref } from 'vue'
import goldIcon from '@/assets/gold.png'
import { type Slot, SLOTS, canChange, defaultPoints } from '@/utils/abilityPoints'
import type { ScenarioInput, Side } from './api'
import { type ChampionEntry, type ItemEntry, type PatchData, type SummonerEntry, imageUrl, unitOf } from './catalog'
import { nextEmptySlot, totalGold } from './items'
import { scenarioInputs, setValue, valueOf } from './inputs'
import { type LegacyRunes, fromLegacyRunes, toLegacyRunes } from './runes'
import type { Build, DummySettings } from './variant'
import ChampionPicker from './ChampionPicker.vue'
import InputField from './InputField.vue'
import ItemPicker from './ItemPicker.vue'
import RuneSelector from './legacy/RuneSelector.vue'
import SummonerspellSelector from './legacy/SummonerspellSelector.vue'

// `inputs`: the side's inputs from the last setup answer, null before the first one.
const props = defineProps<{ side: Side; build: Build; data: PatchData; patch: string; inputs: ScenarioInput[] | null }>()

const shownInputs = computed(() => scenarioInputs(props.inputs ?? []))

// What the legacy pickers inject.
provide('champions', computed(() => props.data.champions))
provide('runes', computed(() => props.data.runes))
provide('summonerspells', computed(() => props.data.summonerspells))
provide('patchContext', computed(() => ({ patch: props.patch })))

const champion = computed(() => props.data.champions.find(c => c.champion_id === props.build.championId) ?? null)
const unit = computed(() => unitOf(props.build, props.data))
const picking = ref(!unit.value)
// The side's tint over the champion's splash art, so it's clear whose setup is open; the text side stays plain.
const background = computed(() => unit.value?.splash
  ? { backgroundImage: `linear-gradient(90deg, var(--tint) 40%, color-mix(in srgb, var(--tint) 70%, transparent)), url(${unit.value.splash})` }
  : {})

function pickChampion(picked: ChampionEntry) {
  props.build.championId = picked.champion_id
  props.build.dummy = null
  props.build.abilityPoints = defaultPoints(picked, props.build.level)
  if (props.build.summonerspells.every(s => s === null)) props.build.summonerspells = ['SummonerFlash', 'SummonerDot']
  picking.value = false
}

function pickDummy() {
  props.build.dummy ??= { bonusHealth: 0, bonusResistances: 0 }
  props.build.championId = null
  picking.value = false
}

const HEALTH_STEP = 100
const RESIST_STEP = 10
const stepDummy = (stat: keyof DummySettings, by: number) => { props.build.dummy![stat] = Math.max(0, props.build.dummy![stat] + by) }
function setDummy(stat: keyof DummySettings, event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  props.build.dummy![stat] = Number.isFinite(value) ? Math.max(0, value) : 0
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
const itemSlot = ref<number | null>(null)
const itemArea = ref<HTMLElement | null>(null)
const shop = ref<HTMLElement | null>(null)

// A click on the items opens the shop: on that slot, or on the first empty one. While it's open, a click on an item
// removes it, and a click outside the items and the shop closes it.
function openShop(slot: number | null) {
  const open = itemSlot.value !== null
  if (slot === null) {
    if (!open) itemSlot.value = nextEmptySlot(props.build.items, props.build.items.length - 1) ?? 0
    return
  }
  if (open) props.build.items[slot] = null
  itemSlot.value = slot
}

const slotTitle = (item: ItemEntry | null) =>
  !item ? 'empty' : `${item.name} · ${item.gold} gold${itemSlot.value !== null ? ' · click to remove' : ''}`

function closeOnOutsideClick(event: PointerEvent) {
  const target = event.target as Node
  if (itemSlot.value === null || itemArea.value?.contains(target) || shop.value?.contains(target)) return
  itemSlot.value = null
}
onMounted(() => document.addEventListener('pointerdown', closeOnOutsideClick))
onBeforeUnmount(() => document.removeEventListener('pointerdown', closeOnOutsideClick))

// Filling a build goes on with the next empty slot; the shop closes once all are full.
function pickItem(item: ItemEntry) {
  props.build.items[itemSlot.value!] = item.item_id
  itemSlot.value = nextEmptySlot(props.build.items, itemSlot.value!)
}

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
.setup { --tint: color-mix(in srgb, var(--side) 6%, var(--panel)); background-color: var(--tint);
  background-size: cover; background-position: center 20%; }
.setup.blue { --side: var(--blue); }
.setup.red { --side: var(--red); }
.unit { display: flex; flex-direction: column; align-items: center; gap: 4px; font-weight: 700; font-size: 14px; }
.unit .portrait { width: 64px; height: 64px; border-radius: 10px; object-fit: cover; background: var(--panel2);
  border: 2px solid var(--side); }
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
.slots { display: grid; grid-template-columns: repeat(3, 44px); gap: 4px; margin-bottom: 4px; }
.slot { width: 44px; height: 44px; border-radius: 6px; border: 1px dashed var(--line); background: var(--panel2); overflow: hidden; }
.slot.on { border: 2px solid var(--accent); }
.slot img { width: 100%; height: 100%; object-fit: cover; }
.items { cursor: pointer; }
.gold { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; font-weight: 600; }
.gold img { width: 16px; height: 16px; }
</style>
