<template>
  <div class="tooltip-text">
    <p v-for="(line, index) in tooltip.lines" :key="index" :class="{ gap: !line.length }">
      <template v-for="(segment, part) in line" :key="part">
        <img v-if="segment.icon" v-show="iconOf(segment.icon)" :src="iconOf(segment.icon) ?? undefined" class="glyph stat-icon"
             :class="iconFile(segment.icon)" alt="">
        <span v-else :class="[lookOf(segment.style), { unknown: segment.unknown }]"
              :title="segment.unknown ? 'A value only the game knows' : undefined">{{ segment.text }}</span>
      </template>
    </p>
  </div>
</template>

<script setup lang="ts">
import type { Tooltip } from './api'
import { STAT_ICONS } from './statIcons'
import { iconFile, lookOf } from './tooltips'

defineProps<{ tooltip: Tooltip }>()

const iconOf = (icon: string) => STAT_ICONS[iconFile(icon) ?? ''] ?? null
</script>

<style scoped>
.tooltip-text { display: flex; flex-direction: column; font-size: 12px; line-height: 1.45; }
.tooltip-text p { margin: 0; }
.tooltip-text p.gap { height: 6px; }
/* Not `.icon`: combo.css sizes that one for the timeline. */
.glyph { display: inline; width: 14px; height: 14px; vertical-align: -2px; margin-right: 2px; }
.magic { color: var(--series-1); font-weight: 600; }
.physical { color: var(--series-2); font-weight: 600; }
/* The chart's light gray for true damage is too faint on the light panel; bold text reads as Riot's white. */
.true { font-weight: 700; }
.heal { color: var(--series-3); }
.shield, .mr { color: var(--series-1); }
.status, .speed { color: var(--series-7); }
.keyword, .gold { color: var(--accent); }
.name, .strong { font-weight: 700; }
.ad, .armor { color: var(--series-2); }
.ap, .mana { color: var(--series-7); }
.rule { color: var(--muted); font-style: italic; }
.unknown { color: var(--muted); cursor: help; }
</style>
