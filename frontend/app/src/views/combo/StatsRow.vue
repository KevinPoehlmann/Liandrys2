<template>
  <div class="stats">
    <div v-for="side in SIDES" :key="side" class="side" :class="side">
      <span v-for="entry in entries[side]" :key="entry.label + entry.value" class="entry" :title="entry.label">
        <img v-if="entry.icon" :src="STAT_ICONS[entry.icon]" class="stat-icon" :class="entry.icon" :alt="entry.label">
        <span v-else class="note">{{ entry.label }}</span>
        {{ entry.value }}
      </span>
    </div>
    <div class="when note">{{ tick === null ? 'at the start · hover the chart for any moment' : `at ${toSeconds(Math.round(tick))} s` }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { type Side, type SimulationResponse, SIDES, toSeconds } from './api'
import { type StatEntry, snapshotAt, statEntries } from './stats'
import { STAT_ICONS } from './statIcons'

const props = defineProps<{ response: SimulationResponse; tick: number | null }>()

const entries = computed(() => Object.fromEntries(SIDES.map(side => {
  const snapshot = snapshotAt(props.response, side, props.tick ?? 0)
  return [side, snapshot ? statEntries(snapshot) : []]
})) as Record<Side, StatEntry[]>)
</script>

<style scoped>
.stats { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 24px; font-size: 12px; font-variant-numeric: tabular-nums; }
.side { display: flex; flex-wrap: wrap; gap: 2px 12px; }
.side.red { justify-content: flex-end; }
.entry { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; cursor: default; }
.entry img { width: 15px; height: 15px; }
.when { grid-column: 1 / -1; text-align: center; font-size: 11px; }
@media (max-width: 700px) {
  .stats { grid-template-columns: 1fr; }
  .side.red { justify-content: flex-start; }
}
</style>
