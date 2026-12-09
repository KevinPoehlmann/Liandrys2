<template>
  <div
    class="p-4 rounded shadow w-full h-full grid grid-cols-2 gap-4 bg-white dark:bg-gray-800"
  >
    <!-- Champion Selector -->
    <ChampionSelector
      :champion="config.champion"
      @select="selectChampion"
      :team="team"
    />

    <div class="grid grid-cols-1 gap-4">
      <!-- Level Selector -->
      <div class="flex items-center gap-3 border rounded p-2 w-fit">
        <span class="text-sm font-semibold">Level</span>
        <button @click="decreaseLevel" class="w-8 text-center px-2 py-1 rounded bg-gray-200 dark:bg-gray-700 border border-transparent hover:border-gray-300">-</button>
        <span class="text-md font-mono w-6 text-center">{{ props.config.level }}</span>
        <button @click="increaseLevel" class="w-8 text-center px-2 py-1 rounded bg-gray-200 dark:bg-gray-700 border border-transparent hover:border-gray-300">+</button>
      </div>
      
      <!-- Runes Placeholder -->
      <RuneSelector
        :runes="config.runes"
        @update="updateRunes"
      />
    </div>
    <div class="grid grid-cols-1 gap-4">

      <!-- Summoner Spells Placeholder -->
      <SummonerspellSelector
      :spells="config.summonerspells"
      @update="updateSummonerspells"
      />
      
      
      <!-- Items Placeholder -->
      <ItemSelector
      :items="config.items"
      @update="updateItems"
      />
    </div>

    <!-- Stack Configuration Placeholder -->
    <div class="p-3 border rounded bg-indigo-100 dark:bg-indigo-900 text-indigo-900 dark:text-indigo-100 w-full col-span-2">
      <span class="text-sm">Stacks Configuration Placeholder</span>
    </div>

    <!-- Action Buttons Placeholder -->
     <ActionPanel
      :team="team"
      :champion="config.champion"
      :summonerspells="config.summonerspells"
      :items="config.items"
      :abilityPoints="config.ability_points"
      @add="(action) => emit('add', action)"
      @addPoint="increaseAbilityPoint"
      @removePoint="decreaseAbilityPoint"
    />
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'

import { canChange, fitToLevel } from '@/utils/abilityPoints'

import ActionPanel from './ActionPanel.vue'
import ChampionSelector from './ChampionSelector.vue'
import SummonerspellSelector from './SummonerspellSelector.vue'
import ItemSelector from './ItemSelector.vue'
import RuneSelector from './RuneSelector.vue'

const props = defineProps({
  team: {
    type: String,
    required: true,
    validator: (value) => ['blue', 'red'].includes(value)
  },
  config: {
    type: Object,
    required: true
  }
})


const emit = defineEmits(['add'])

const increaseLevel = () => {
  if (props.config.level < 18) props.config.level++
}
const decreaseLevel = () => {
  if (props.config.level > 1) props.config.level--
}

const selectChampion = (value) => {
  props.config.champion = value
}
const updateSummonerspells = (value) => {
  props.config.summonerspells = value
}
const updateItems = (value) => {
  props.config.items = value
}
const updateRunes = (value) => {
  props.config.runes = value
}
const changeAbilityPoint = (slot, by) => {
  const { champion, level, ability_points: points } = props.config
  if (champion && canChange(champion, points, slot, by, level)) points[slot] += by
}
const increaseAbilityPoint = (slot) => changeAbilityPoint(slot, 1)
const decreaseAbilityPoint = (slot) => changeAbilityPoint(slot, -1)

watch(() => [props.config.champion, props.config.level], () => {
  const { champion, level, ability_points: points } = props.config
  if (champion) Object.assign(points, fitToLevel(champion, points, level))
})
</script>

<style scoped>
</style>
