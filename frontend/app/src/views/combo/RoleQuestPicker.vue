<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <span class="note">The completed role quest's reward; without one, no quest counts.</span>
      <button type="button" class="btn ml-auto" :disabled="!selected" @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn" @click="emit('close')">Close</button>
    </div>
    <div class="body">
      <div class="roles">
        <section v-for="group in groups" :key="group.role" class="role">
          <img :src="POSITION_ICONS[group.role]" class="role-icon" :alt="POSITION_LABELS[group.role]" :title="POSITION_LABELS[group.role]">
          <div class="pick-grid">
            <button v-for="reward in group.rewards" :key="reward.item_id" type="button" class="pick"
                    :class="{ on: reward.item_id === selected }" @click="emit('pick', reward)"
                    @mouseenter="hovered = reward" @mouseleave="hovered = null">
              <img :src="imageUrl(reward.image)" alt="">
              <span>{{ reward.name }}</span>
            </button>
          </div>
        </section>
        <span v-if="!groups.length" class="note">This patch has no role quest rewards.</span>
      </div>
      <aside class="detail">
        <template v-if="shown">
          <div class="flex items-center gap-2">
            <img :src="imageUrl(shown.image)" class="detail-icon" alt="">
            <b>{{ shown.name }}</b>
          </div>
          <TooltipText v-if="tooltips?.[shown._id]?.lines.length" :tooltip="tooltips[shown._id]" />
        </template>
        <span v-else class="note">Point at a reward to see it here.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Tooltip } from './api'
import { type ItemEntry, imageUrl } from './catalog'
import { POSITION_ICONS, POSITION_LABELS } from './championFilter'
import { questGroups } from './equipment'
import TooltipText from './TooltipText.vue'

// `selected`: the reward's item id; `tooltips` by the items' `_id`.
const props = defineProps<{ items: ItemEntry[]; selected: string | null; tooltips: Record<string, Tooltip> | null }>()
const emit = defineEmits<{ pick: [reward: ItemEntry]; clear: []; close: [] }>()

const groups = computed(() => questGroups(props.items))
const hovered = ref<ItemEntry | null>(null)
const shown = computed(() => hovered.value ?? props.items.find(item => item.item_id === props.selected) ?? null)
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.body { display: flex; gap: 12px; }
.roles { flex: 0 1 620px; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.role { display: flex; align-items: center; gap: 10px; }
.role-icon { width: 24px; height: 24px; flex: none; }
.pick-grid { flex: 1; }
.detail { flex: 1 1 240px; min-width: 200px; display: flex; flex-direction: column; gap: 8px; padding-left: 12px;
  border-left: 1px solid var(--line); font-size: 13px; }
.detail-icon { width: 40px; height: 40px; border-radius: 6px; }
</style>
