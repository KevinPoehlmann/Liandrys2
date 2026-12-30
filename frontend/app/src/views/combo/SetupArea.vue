<template>
  <!-- The stats sit right of the build; the champion, item, summoner spell and rune pickers open below the row of
       what they fill, so they get the whole width; one at a time. -->
  <div class="setup" :class="side" :style="background">
    <div class="build">
      <div class="wide champion" :class="{ open: picking }">
        <h4>{{ build.dummy ? 'Target dummy' : 'Champion and level' }}</h4>
        <div class="flex flex-wrap items-start gap-4">
          <button ref="unitArea" type="button" class="unit" :title="picking ? 'close the picker' : 'change'" @click="toggleChampions">
            <img v-if="unit" :src="unit.icon" class="portrait" alt="">
            <span v-else class="portrait" />
            <span>{{ unit?.name ?? 'Pick a Champion' }} <span class="note">{{ picking ? '▴' : '▾' }}</span></span>
          </button>
          <div v-if="build.dummy" class="flex flex-col gap-2">
            <span class="stepper">Bonus Health
              <button class="btn" :disabled="!build.dummy.bonusHealth" @click="stepDummy('bonusHealth', -HEALTH_STEP)">−</button>
              <input type="number" :value="build.dummy.bonusHealth" min="0" :step="HEALTH_STEP" class="w-20"
                     @change="setDummy('bonusHealth', $event)">
              <button class="btn" @click="stepDummy('bonusHealth', HEALTH_STEP)">+</button>
            </span>
            <span class="stepper">Bonus Armor and Magic Resist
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
              <button class="btn" :disabled="build.level >= levelCap(roleQuest)" @click="setLevel(build.level + 1)">+</button>
            </span>
            <span class="stepper">Role Quest
              <span class="flex gap-0.5">
                <button v-for="role in POSITIONS" :key="role" type="button" class="role" :class="{ on: build.role === role }"
                        :title="roleTitle(role)" @click="pickRole(role)">
                  <img :src="POSITION_ICONS[role]" :alt="POSITION_LABELS[role]">
                </button>
              </span>
            </span>
            <div class="ranks" @mouseleave="hoveredAbility = null">
              <img v-if="champion.passive" :src="imageUrl(champion.passive.image)" class="icon passive" alt="passive"
                   @mouseenter="hoveredAbility = 'passive'">
              <div v-for="slot in SLOTS" :key="slot" class="rank">
                <img :src="imageUrl(champion[slot].image)" class="icon" :alt="slot" @mouseenter="hoveredAbility = slot">
                <button class="arrow" :disabled="!canStep(slot, 1)" @click="step(slot, 1)">▲</button>
                <button class="arrow" :disabled="!canStep(slot, -1)" @click="step(slot, -1)">▼</button>
                <span class="pips"><i v-for="n in champion[slot].maxrank" :key="n" :class="{ on: n <= build.abilityPoints[slot] }" /></span>
              </div>
              <div v-if="abilityTip" class="ability-tip">
                <b>{{ abilityTip.name }}</b>
                <span class="note">{{ abilityTip.label }}</span>
                <TooltipText v-if="abilityTip.tooltip" :tooltip="abilityTip.tooltip" class="mt-1" />
                <span v-else class="note">{{ tooltips ? 'No tooltip.' : 'Loading…' }}</span>
              </div>
            </div>
            <span class="note">{{ spentPoints }} / {{ build.level }} points</span>
          </div>
        </div>
      </div>
      <div ref="itemArea" class="equipment" :class="{ open: shopOpen }" @click="panel = { kind: 'items' }">
        <h4>Items</h4>
        <div class="slots">
          <button v-for="(item, slot) in items" :key="slot" type="button" class="slot"
                  :class="{ bad: problems[slot], removable: shopOpen && item, boots: slot === BOOTS_SLOT }"
                  :style="slotPlace(slot)" :title="slotTitle(item, slot)" @click.stop="clickItem(slot)">
            <img v-if="item" :src="imageUrl(item.image)" alt="">
          </button>
        </div>
        <span class="gold"><img :src="goldIcon" alt="gold">{{ totalGold(build.items, data.items) }}</span>
      </div>
      <div v-if="!build.dummy" ref="spellArea" class="equipment" :class="{ open: spellSlot !== null }" @click="openSpells(null)">
        <h4>Summoner spells</h4>
        <div class="flex gap-1">
          <button v-for="(spell, slot) in summonerspells" :key="slot" type="button" class="slot"
                  :class="{ on: spellSlot === slot, bad: spellProblem(spell, heldItems) }"
                  :title="spellTitle(spell)" @click.stop="openSpells(slot)">
            <img v-if="spell" :src="imageUrl(spell.image)" alt="">
          </button>
        </div>
      </div>
      <div v-if="!build.dummy" ref="runeArea" class="equipment" :class="{ open: panel?.kind === 'runes' }" @click="panel = { kind: 'runes' }">
        <h4>Runes</h4>
        <div class="page" :class="{ on: panel?.kind === 'runes' }">
          <span class="flex flex-col gap-1">
            <img v-for="(rune, row) in page.primary" :key="row" :src="rune ? imageUrl(rune.image) : undefined" class="rune"
                 :class="{ keystone: row === 0, empty: !rune }" :title="rune?.name" alt="">
          </span>
          <span class="flex flex-col gap-1">
            <img v-for="rune in page.secondary" :key="rune._id" :src="imageUrl(rune.image)" class="rune" :title="rune.name" alt="">
          </span>
          <span class="flex flex-col gap-1">
            <img v-for="(rune, row) in page.shards" :key="row" :src="rune ? imageUrl(rune.image) : undefined" class="rune shard"
                 :class="{ empty: !rune }" :title="rune?.name" alt="">
          </span>
          <span v-if="!build.runes.length && !build.runeTrees.primary" class="note">Pick Runes</span>
        </div>
      </div>
    </div>
    <StatsPanel :setup="setup" :picked="!!unit" class="stats" />
    <div v-if="panel" ref="panelArea" class="wide">
      <ChampionPicker v-if="panel.kind === 'champion'" :champions="data.champions" :selected="build.championId" :dummy="!!build.dummy"
                      @pick="pickChampion" @dummy="pickDummy" @close="panel = null" />
      <ItemPicker v-else-if="panel.kind === 'items'" :items="shopItems" :held="build.items"
                  :tooltips="tooltips?.items ?? null" :blocker="itemBlocker" @buy="buyItem" @close="panel = null" />
      <SummonerPicker v-else-if="panel.kind === 'spells'" :options="spellChoices" :slot="panel.slot" :selected="build.summonerspells"
                      :blocker="spellBlocker(panel.slot)"
                      :tooltips="tooltips?.summonerspells ?? null" @pick="pickSummoner" @clear="build.summonerspells[panel.slot] = null" @close="panel = null" />
      <RunePicker v-else :runes="data.runes" :trees="data.runeTrees" :selection="runeSelection" :tooltips="tooltips?.runes ?? null"
                  @update="setRunes" @clear="setRunes({ refs: [], trees: { primary: null, secondary: null } })" @close="panel = null" />
    </div>
    <div class="wide">
      <h4>Scenario inputs</h4>
      <div v-if="shownInputs.length" class="inputs">
        <InputField v-for="input in shownInputs" :key="input.name" :input="input" :value="valueOf(build.scenario, input)" show-origin
                    @set="value => setValue(build.scenario, input, value)" />
      </div>
      <span v-else class="note">{{ setup ? 'Nothing in this build asks for a scenario input.' : unit ? 'Loading…' : 'Pick a champion first.' }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import goldIcon from '@/assets/gold.png'
import { type Slot, SLOTS, canChange, defaultPoints } from '@/utils/abilityPoints'
import type { Side, SideSetup, TooltipResponse } from './api'
import { byId, purchase } from './buildPath'
import { type ChampionEntry, type ItemEntry, type PatchData, type SummonerEntry, imageUrl, unitOf } from './catalog'
import { POSITIONS, POSITION_ICONS, POSITION_LABELS, type Position, toggled } from './championFilter'
import { BOOTS_SLOT, type Wearer, inShop, levelCap, pickBlocker, questReward, shownSlots, slotProblems, slotsForQuest } from './equipment'
import { nextEmptySlot, totalGold } from './items'
import { scenarioInputs, setValue, valueOf } from './inputs'
import { type RuneSelection, runePage } from './runes'
import { SMITE, type SpellOption, baseKey, jungleBlocker, pickSpell, spellOptions, spellProblem, withSmite,
  withoutUpgrades } from './summoners'
import type { Build, DummySettings } from './variant'
import ChampionPicker from './ChampionPicker.vue'
import InputField from './InputField.vue'
import ItemPicker from './ItemPicker.vue'
import RunePicker from './RunePicker.vue'
import StatsPanel from './StatsPanel.vue'
import SummonerPicker from './SummonerPicker.vue'
import TooltipText from './TooltipText.vue'

// `setup`: the side's last setup answer (stats and inputs), null before the first one; `tooltips` likewise.
const props = defineProps<{ side: Side; build: Build; data: PatchData; setup: SideSetup | null;
  tooltips: TooltipResponse | null }>()

const shownInputs = computed(() => scenarioInputs(props.setup?.inputs ?? []))

const champion = computed(() => props.data.champions.find(c => c.champion_id === props.build.championId) ?? null)
const unit = computed(() => unitOf(props.build, props.data))
// The side's tint over the champion's splash art, so it's clear whose setup is open; the text side stays plain.
const background = computed(() => unit.value?.splash
  ? { backgroundImage: `linear-gradient(90deg, var(--tint) 40%, color-mix(in srgb, var(--tint) 70%, transparent)), url(${unit.value.splash})` }
  : {})

function pickChampion(picked: ChampionEntry) {
  props.build.championId = picked.champion_id
  props.build.dummy = null
  props.build.abilityPoints = defaultPoints(picked, props.build.level)
  if (props.build.summonerspells.every(s => s === null)) props.build.summonerspells = ['SummonerFlash', 'SummonerDot']
  panel.value = null
}

function pickDummy() {
  props.build.dummy ??= { bonusHealth: 0, bonusResistances: 0 }
  props.build.championId = null
  panel.value = null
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
  props.build.level = Math.min(levelCap(roleQuest.value), Math.max(1, level))
  if (champion.value) props.build.abilityPoints = defaultPoints(champion.value, props.build.level)
}

// The tooltip of the ability under the mouse, with this build's numbers (rank 1 for one without points).
const hoveredAbility = ref<Slot | 'passive' | null>(null)
const abilityTip = computed(() => {
  const slot = hoveredAbility.value
  const ability = slot === 'passive' ? champion.value?.passive : slot ? champion.value?.[slot] : null
  if (!slot || !ability) return null
  const label = slot === 'passive' ? 'Passive' : `${slot.toUpperCase()} · rank ${Math.max(1, props.build.abilityPoints[slot])}`
  return { name: ability.name, label, tooltip: props.tooltips?.abilities[slot] ?? null }
})

const spentPoints = computed(() => SLOTS.reduce((sum, slot) => sum + props.build.abilityPoints[slot], 0))
const canStep = (slot: Slot, by: 1 | -1) => !!champion.value && canChange(champion.value, props.build.abilityPoints, slot, by, props.build.level)
function step(slot: Slot, by: 1 | -1) {
  if (canStep(slot, by)) props.build.abilityPoints[slot] += by
}

type Panel = { kind: 'spells'; slot: number } | { kind: 'champion' | 'items' | 'runes' }
const panel = ref<Panel | null>(unit.value ? null : { kind: 'champion' })
const picking = computed(() => panel.value?.kind === 'champion')
const toggleChampions = () => { panel.value = picking.value ? null : { kind: 'champion' } }
const spellSlot = computed(() => panel.value?.kind === 'spells' ? panel.value.slot : null)
const shopOpen = computed(() => panel.value?.kind === 'items')
const unitArea = ref<HTMLElement | null>(null)
const itemArea = ref<HTMLElement | null>(null)
const spellArea = ref<HTMLElement | null>(null)
const runeArea = ref<HTMLElement | null>(null)
const panelArea = ref<HTMLElement | null>(null)

function closeOnOutsideClick(event: PointerEvent) {
  const target = event.target as Node
  if ([unitArea, itemArea, spellArea, runeArea, panelArea].some(area => area.value?.contains(target))) return
  panel.value = null
}
onMounted(() => document.addEventListener('pointerdown', closeOnOutsideClick))
onBeforeUnmount(() => document.removeEventListener('pointerdown', closeOnOutsideClick))

const itemOf = (id: string | null) => props.data.items.find(i => i.item_id === id) ?? null
const roleQuest = computed(() => itemOf(props.build.roleQuest))
const heldItems = computed(() => props.build.items.map(itemOf))
const items = computed(() => heldItems.value.slice(0, shownSlots(props.build.items, roleQuest.value)))

// The target dummy has no champion, quest or summoner spells of its own: only the group limits hold for it.
const wearer = computed<Wearer>(() => props.build.dummy
  ? { champion: null, level: 1, role: null, roleQuest: null, summonerspells: [] }
  : { champion: champion.value, level: props.build.level, role: props.build.role, roleQuest: roleQuest.value,
      summonerspells: props.build.summonerspells.map(key => key && baseOf(key)) })
const problems = computed(() => slotProblems(heldItems.value, wearer.value))
const shopItems = computed(() => props.data.items.filter(item => inShop(item, wearer.value)))
const itemsById = computed(() => byId(props.data.items))
const purchaseOf = (item: ItemEntry) => purchase(item, props.build.items, itemsById.value, wearer.value.roleQuest)
function itemBlocker(item: ItemEntry) {
  const bought = purchaseOf(item)
  return bought ? pickBlocker(item, bought.slot, bought.slots.map(itemOf), wearer.value) : 'No free item slot'
}

// Two rows of three like the game's inventory, the bot lane's boots slot to their right.
const slotPlace = (slot: number) => slot === BOOTS_SLOT
  ? { gridColumn: 4, gridRow: '1 / span 2' }
  : { gridColumn: slot % 3 + 1, gridRow: Math.floor(slot / 3) + 1 }

// A click on the items opens the shop. While it's open, a click on an item removes it.
function clickItem(slot: number) {
  if (shopOpen.value) props.build.items[slot] = null
  panel.value = { kind: 'items' }
}

function slotTitle(item: ItemEntry | null, slot: number) {
  if (!item) return slot === BOOTS_SLOT ? "empty · boots only (bot lane quest's reward)" : 'empty'
  const problem = problems.value[slot] ? ` · ${problems.value[slot]}` : ''
  return `${item.name} · ${item.gold} gold${problem}${shopOpen.value ? ' · click to remove' : ''}`
}

// The shop stays open: a full build still takes upgrades of its components.
function buyItem(item: ItemEntry) {
  const bought = purchaseOf(item)
  if (bought) props.build.items = bought.slots.map((id, slot) => slot === bought.slot ? item.item_id : id)
}

// A role stands for its completed quest's reward. Like in the game, the bot lane's moves the boots; levels 19 and 20
// go with the top lane's. A jungler's quest is done only with Primal Smite, picked with the summoner spells.
const UNLOCKS: Record<Exclude<Position, 'jungle'>, string> = {
  top: 'levels 19 and 20', mid: 'tier 3 boots', bot: 'the 7th item slot for boots', support: "Bounty of Worlds' upgrades"
}
const roleTitle = (role: Position) => role === 'jungle'
  ? 'Jungle: Smite, the pets and Smite\'s upgrades; Primal Smite completes the quest'
  : `${POSITION_LABELS[role]} quest completed: ${UNLOCKS[role]}`

function pickRole(clicked: Position) {
  const role = toggled(props.build.role, clicked)
  const reward = role === 'jungle' ? null : questReward(props.data.items, role)
  props.build.role = role
  props.build.roleQuest = reward?.item_id ?? null
  props.build.items = slotsForQuest(props.build.items, props.data.items, reward?.role ?? null)
  props.build.summonerspells = role === 'jungle'
    ? withSmite(props.build.summonerspells, props.data.summonerspells)
    : withoutUpgrades(props.build.summonerspells, props.data.summonerspells)
  if (props.build.level > levelCap(reward)) setLevel(levelCap(reward))
}

const summonerspells = computed(() => props.build.summonerspells.map(key => props.data.summonerspells.find(s => s.key === key) ?? null))
const baseOf = (key: string) => baseKey(props.data.summonerspells, key)
const spellTitle = (spell: SummonerEntry | null) => {
  const problem = spellProblem(spell, heldItems.value)
  return spell ? `${spell.name}${problem ? ` · ${problem}` : ''}` : 'empty'
}

// Only two slots and the swap: a click on a spell targets its slot and keeps it.
function openSpells(slot: number | null) {
  if (slot !== null) panel.value = { kind: 'spells', slot }
  else if (spellSlot.value === null) panel.value = { kind: 'spells', slot: Math.max(0, props.build.summonerspells.indexOf(null)) }
}

const jungler = computed(() => props.build.role === 'jungle' && !props.build.dummy)
const spellChoices = computed(() => spellOptions(props.data.summonerspells, props.data.items, jungler.value))

// A jungler keeps Smite in one slot; picking it in the other slot swaps them.
const spellBlocker = (slot: number) => (option: SpellOption | null) => jungler.value
  ? jungleBlocker(option, slot, props.build.summonerspells, props.data.summonerspells, heldItems.value)
  : null

// Primal Smite is the completed jungle quest: its reward comes with it, and the pet that grew into it leaves the
// items. Another Smite takes the reward back.
function pickSummoner({ spell, reward }: SpellOption) {
  const slot = spellSlot.value!
  props.build.summonerspells = pickSpell(props.build.summonerspells, slot, spell.key, (a, b) => baseOf(a) === baseOf(b))
  if (jungler.value && baseOf(spell.key) === SMITE) {
    props.build.roleQuest = reward?.item_id ?? null
    props.build.items = slotsForQuest(props.build.items, props.data.items, reward ? 'jungle' : null)
  }
  const next = nextEmptySlot(props.build.summonerspells, slot)
  panel.value = next === null ? null : { kind: 'spells', slot: next }
}

const runeSelection = computed<RuneSelection>(() => ({ refs: props.build.runes, trees: props.build.runeTrees }))
const page = computed(() => runePage(runeSelection.value, props.data.runes))
function setRunes({ refs, trees }: RuneSelection) {
  props.build.runes = refs
  props.build.runeTrees = trees
}
</script>

<style scoped>
.setup { display: grid; grid-template-columns: 1fr 230px; gap: 18px; padding: 12px;
  border-radius: 10px; border: 2px solid var(--accent); }
.build { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 18px; align-content: start; }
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
.ranks { position: relative; display: flex; align-items: flex-start; gap: 10px; }
.passive { margin-top: 4px; }
.ability-tip { position: absolute; top: calc(100% + 6px); left: 0; z-index: 5; width: min(380px, 80vw); display: flex;
  flex-direction: column; padding: 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--panel);
  box-shadow: 0 6px 20px rgba(0, 0, 0, .25); pointer-events: none; }
.rank { display: grid; grid-template-columns: auto auto; gap: 2px 4px; align-items: center; justify-items: center; }
.rank .icon { grid-row: span 2; }
.rank .pips { grid-column: span 2; }
.arrow { font-size: 9px; line-height: 1; color: var(--muted); }
.arrow:disabled { opacity: .25; }
.slots { display: grid; grid-template-columns: repeat(3, 44px); gap: 4px; margin-bottom: 4px; }
.slot { width: 44px; height: 44px; border-radius: 6px; border: 1px dashed var(--line); background: var(--panel2); overflow: hidden; }
.role { width: 26px; height: 26px; display: grid; place-items: center; border-radius: 6px; border: 1px solid transparent; }
.role:hover { border-color: var(--line); background: var(--panel2); }
.role.on { border-color: var(--accent); background: var(--panel2); }
.role img { width: 18px; height: 18px; filter: grayscale(1); opacity: .55; }
.role:hover img, .role.on img { filter: none; opacity: 1; }
.slot.on { border: 2px solid var(--accent); }
.slot.bad { border: 2px solid var(--red); }
.slot.boots { align-self: center; margin-left: 6px; }
.slot.boots:not(.on, .bad) { border-style: dotted; }
.slot img { width: 100%; height: 100%; object-fit: cover; }
.equipment { cursor: pointer; }
/* What a click opens lights up under the mouse; the title stays lit while its picker is open. */
h4, .slot, .page, .portrait { transition: color .15s, border-color .15s; }
.equipment:hover > h4, .equipment.open > h4, .champion:has(.unit:hover) > h4, .champion.open > h4 { color: var(--accent); }
.equipment:hover .slot:not(.on, .bad) { border-color: var(--muted); }
/* While the shop is open, a click takes the item out. */
.slot.removable { position: relative; }
.slot.removable:hover::after { content: '✕'; position: absolute; top: 0; right: 0; width: 16px; height: 16px; font-size: 11px;
  font-weight: 700; line-height: 16px; color: #fff; background: var(--red); border-bottom-left-radius: 6px; }
.equipment .slot:hover:not(.bad), .equipment:hover .page, .unit:hover .portrait { border-color: var(--accent); }
.equipment .slot.removable:hover:not(.bad) { border: 2px solid var(--red); }
.page { display: inline-flex; align-items: flex-start; gap: 8px; padding: 4px; border-radius: 6px; border: 1px dashed var(--line); }
.page.on { border: 2px solid var(--accent); }
.rune { width: 22px; height: 22px; border-radius: 50%; background: var(--panel2); }
.rune.keystone { width: 36px; height: 36px; }
.rune.shard { width: 16px; height: 16px; background: #111; }
.rune.empty { visibility: hidden; }
.gold { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; font-weight: 600; }
.gold img { width: 16px; height: 16px; }
@media (max-width: 700px) {
  .setup { grid-template-columns: 1fr; }
}
</style>
