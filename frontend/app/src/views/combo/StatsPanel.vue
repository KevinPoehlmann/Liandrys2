<template>
  <div @mouseleave="hovered = null">
    <h4>Stats <span class="when">at the fight's start</span></h4>
    <template v-if="groups">
      <div v-for="(group, index) in groups" :key="index" class="group">
        <span v-for="stat in group" :key="stat.key" class="stat" :class="{ on: hovered?.key === stat.key }"
              @mouseenter="hovered = stat">
          <img :src="STAT_ICONS[stat.key]" class="stat-icon" :class="stat.key" :alt="stat.label">{{ stat.value }}
        </span>
      </div>
      <div class="detail">
        <template v-if="hovered">
          <b>{{ hovered.label }}</b>
          <span v-if="hovered.detail" class="note">{{ hovered.detail }}</span>
        </template>
        <span v-else class="note">Hover a stat for its name, base and bonus.</span>
      </div>
    </template>
    <span v-else class="note">{{ picked ? 'Loading…' : 'Pick a champion to see its stats.' }}</span>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SideSetup } from './api'
import { type PanelStat, panelStats } from './stats'
import { STAT_ICONS } from './statIcons'

// `setup`: the side's last setup answer, null before the first one.
const props = defineProps<{ setup: SideSetup | null; picked: boolean }>()

const groups = computed(() => props.setup ? panelStats(props.setup.stats, props.setup.base) : null)
const hovered = ref<PanelStat | null>(null)
</script>

<style scoped>
h4 { margin: 0 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.when { text-transform: none; letter-spacing: 0; font-weight: 400; }
.group { display: grid; grid-template-columns: 1fr 1fr; gap: 2px 12px; padding: 4px 0; border-bottom: 1px solid var(--line);
  font-size: 13px; font-variant-numeric: tabular-nums; }
.stat { display: inline-flex; align-items: center; gap: 5px; padding: 1px 3px; border-radius: 4px; white-space: nowrap; cursor: default; }
.stat.on { background: var(--panel2); }
.stat img { width: 16px; height: 16px; }
.detail { display: flex; flex-direction: column; min-height: 36px; padding-top: 6px; font-size: 12px; }
</style>
