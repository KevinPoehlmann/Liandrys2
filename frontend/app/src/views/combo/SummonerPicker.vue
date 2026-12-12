<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <span class="note">Summoner spell for slot {{ slot + 1 }}; one from the other slot swaps places.</span>
      <button type="button" class="btn ml-auto" :disabled="!selected[slot]" @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn" @click="emit('close')">Close</button>
    </div>
    <div class="body">
      <div class="pick-grid">
        <button v-for="spell in spells" :key="spell.key" type="button" class="pick"
                :class="{ on: spell.key === selected[slot], other: otherSlot(spell) }"
                :title="otherSlot(spell) ? `${spell.name} · in slot ${selected.indexOf(spell.key) + 1}, swaps` : spell.name"
                @click="emit('pick', spell.key)" @mouseenter="hovered = spell" @mouseleave="hovered = null">
          <img :src="imageUrl(spell.image)" alt="">
          <span>{{ spell.name }}</span>
        </button>
      </div>
      <aside class="detail">
        <template v-if="shown">
          <div class="flex items-center gap-2">
            <img :src="imageUrl(shown.image)" class="detail-icon" alt="">
            <b>{{ shown.name }}</b>
          </div>
          <TooltipText v-if="tooltips?.[shown._id]" :tooltip="tooltips[shown._id]" />
        </template>
        <span v-else class="note">Point at a spell to see it here.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Tooltip } from './api'
import { type SummonerEntry, imageUrl } from './catalog'
import TooltipText from './TooltipText.vue'

// `slot`: the slot being filled (0-based), `selected`: the keys in both slots; `tooltips` by the spells' `_id`.
const props = defineProps<{ spells: SummonerEntry[]; slot: number; selected: (string | null)[]; tooltips: Record<string, Tooltip> | null }>()
const emit = defineEmits<{ pick: [key: string]; clear: []; close: [] }>()

const otherSlot = (spell: SummonerEntry) => spell.key !== props.selected[props.slot] && props.selected.includes(spell.key)

// Like the shop: the spell under the mouse, else the one in the slot.
const hovered = ref<SummonerEntry | null>(null)
const shown = computed(() => hovered.value ?? props.spells.find(spell => spell.key === props.selected[props.slot]) ?? null)
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.body { display: flex; gap: 12px; }
.pick-grid { flex: 0 1 620px; min-width: 0; align-content: start; }
.pick.other img { opacity: .45; }
.detail { flex: 1 1 240px; min-width: 200px; display: flex; flex-direction: column; gap: 8px; padding-left: 12px;
  border-left: 1px solid var(--line); font-size: 13px; }
.detail-icon { width: 40px; height: 40px; border-radius: 6px; }
</style>
