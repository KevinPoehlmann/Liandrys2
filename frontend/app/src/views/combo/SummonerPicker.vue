<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <span class="note">Summoner spell for slot {{ slot + 1 }}; one from the other slot swaps places.</span>
      <button type="button" class="btn ml-auto" :disabled="!selected[slot] || !!blocker(null)" :title="blocker(null) ?? undefined"
              @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn" @click="emit('close')">Close</button>
    </div>
    <div class="body">
      <div class="pick-grid">
        <button v-for="option in options" :key="option.id" type="button" class="pick"
                :class="{ on: isOn(option), other: otherSlot(option), blocked: blocker(option) }" :aria-disabled="!!blocker(option)"
                :title="title(option)" @click="pick(option)" @mouseenter="hovered = option" @mouseleave="hovered = null">
          <span class="spell-icon">
            <img :src="imageUrl(option.spell.image)" alt="">
            <img v-if="option.pet" :src="imageUrl(option.pet.image)" class="pet" alt="">
          </span>
          <span>{{ label(option) }}</span>
        </button>
      </div>
      <aside class="detail">
        <template v-if="shown">
          <div class="flex items-center gap-2">
            <img :src="imageUrl(shown.spell.image)" class="detail-icon" alt="">
            <b>{{ shown.spell.name }}</b>
          </div>
          <span v-if="shown.pet" class="note">Upgraded by {{ shown.pet.name }}: the jungle quest's reward.</span>
          <span v-if="blocker(shown)" class="blocker">{{ blocker(shown) }}</span>
          <TooltipText v-if="tooltips?.[shown.spell._id]" :tooltip="tooltips[shown.spell._id]" />
        </template>
        <span v-else class="note">Point at a spell to see it here.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Tooltip } from './api'
import { imageUrl } from './catalog'
import type { SpellOption } from './summoners'
import TooltipText from './TooltipText.vue'

// `slot`: the slot being filled (0-based), `selected`: the keys in both slots, `quest`: the role quest's reward
// (a jungler's Smite variant); `blocker`: why an option (null: clearing the slot) isn't allowed, or null.
const props = defineProps<{ options: SpellOption[]; slot: number; selected: (string | null)[]; quest: string | null;
  tooltips: Record<string, Tooltip> | null; blocker: (option: SpellOption | null) => string | null }>()
const emit = defineEmits<{ pick: [option: SpellOption]; clear: []; close: [] }>()

const label = (option: SpellOption) => option.pet ? `${option.spell.name} · ${option.pet.name.split(' ')[0]}` : option.spell.name
const matchesPet = (option: SpellOption) => !option.reward || option.reward.item_id === props.quest
const isOn = (option: SpellOption) => option.spell.key === props.selected[props.slot] && matchesPet(option)
const otherSlot = (option: SpellOption) =>
  option.spell.key !== props.selected[props.slot] && props.selected.includes(option.spell.key) && matchesPet(option)

const title = (option: SpellOption) => props.blocker(option)
  ?? (otherSlot(option) ? `${label(option)} · in slot ${props.selected.indexOf(option.spell.key) + 1}, swaps` : label(option))

function pick(option: SpellOption) {
  if (!props.blocker(option)) emit('pick', option)
}

// Like the shop: the spell under the mouse, else the one in the slot.
const hovered = ref<SpellOption | null>(null)
const shown = computed(() => hovered.value ?? props.options.find(isOn) ?? null)
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.body { display: flex; gap: 12px; }
.pick-grid { flex: 0 1 620px; min-width: 0; align-content: start; }
.pick.other img { opacity: .45; }
/* Not `.icon`: combo.css sizes that one for the timeline. */
.spell-icon { position: relative; display: block; width: 44px; height: 44px; flex: none; }
.pick.blocked { cursor: not-allowed; }
.pick.blocked img { filter: grayscale(1); opacity: .4; }
.blocker { color: var(--red); font-size: 12px; }
.spell-icon .pet { position: absolute; right: -4px; bottom: -4px; width: 22px; height: 22px; border-radius: 50%;
  border: 1px solid var(--line); }
.detail { flex: 1 1 240px; min-width: 200px; display: flex; flex-direction: column; gap: 8px; padding-left: 12px;
  border-left: 1px solid var(--line); font-size: 13px; }
.detail-icon { width: 40px; height: 40px; border-radius: 6px; }
</style>
