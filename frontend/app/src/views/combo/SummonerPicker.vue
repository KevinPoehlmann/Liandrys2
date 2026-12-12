<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <span class="note">Summoner spell for slot {{ slot + 1 }}; one from the other slot swaps places.</span>
      <button type="button" class="btn ml-auto" :disabled="!selected[slot]" @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn" @click="emit('close')">Close</button>
    </div>
    <div class="pick-grid">
      <button v-for="spell in spells" :key="spell.key" type="button" class="pick"
              :class="{ on: spell.key === selected[slot], other: otherSlot(spell) }"
              :title="otherSlot(spell) ? `${spell.name} · in slot ${selected.indexOf(spell.key) + 1}, swaps` : spell.name"
              @click="emit('pick', spell.key)">
        <img :src="imageUrl(spell.image)" alt="">
        <span>{{ spell.name }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { type SummonerEntry, imageUrl } from './catalog'

// `slot`: the slot being filled (0-based), `selected`: the keys in both slots.
const props = defineProps<{ spells: SummonerEntry[]; slot: number; selected: (string | null)[] }>()
const emit = defineEmits<{ pick: [key: string]; clear: []; close: [] }>()

const otherSlot = (spell: SummonerEntry) => spell.key !== props.selected[props.slot] && props.selected.includes(spell.key)
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.pick-grid { max-width: 620px; }
.pick.other img { opacity: .45; }
</style>
