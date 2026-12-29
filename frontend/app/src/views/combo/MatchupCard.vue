<template>
  <button class="side" :class="[side, { open }]" type="button" @click="emit('toggle')">
    <img v-if="unit" :src="unit.icon" class="portrait" alt="">
    <div v-else class="portrait" />
    <div class="summary">
      <div class="name">{{ unit ? label ?? unit.name : `Pick the ${side === 'blue' ? 'Blue' : 'Red'} Champion` }}
        <span v-if="unit && !build.dummy" class="level">lvl {{ build.level }}</span>
        <span v-if="dummyNote" class="level">{{ dummyNote }}</span>
      </div>
      <div class="mini">
        <img v-for="(icon, i) in summonerIcons" :key="'s' + i" :src="icon" class="small" alt="">
        <span class="gap" />
        <img v-for="(icon, i) in itemIcons" :key="'i' + i" :src="icon" class="small" alt="">
        <img v-for="icon in questIcon" :key="icon" :src="icon" class="small quest" alt=""
             :title="build.roleQuest ? 'role quest completed' : 'role'">
      </div>
      <div class="note">{{ keystone ? `${keystone} · ` : '' }}{{ open ? 'Close Setup ▴' : 'Edit Setup ▾' }}</div>
    </div>
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Side } from './api'
import { POSITION_ICONS } from './championFilter'
import { DUMMY_HEALTH, type PatchData, imageUrl, unitOf } from './catalog'
import type { Build } from './variant'

const props = defineProps<{ side: Side; build: Build; data: PatchData | null; open: boolean; label?: string }>()
const emit = defineEmits<{ toggle: [] }>()

const unit = computed(() => unitOf(props.build, props.data))
const dummyNote = computed(() => {
  const dummy = props.build.dummy
  if (!dummy) return null
  return `${DUMMY_HEALTH + dummy.bonusHealth} HP · ${dummy.bonusResistances} armor/MR`
})

const icons = <T extends { image: { full: string; group: string } }>(entries: (T | undefined)[]) =>
  entries.filter((e): e is T => !!e).map(e => imageUrl(e.image))

const summonerIcons = computed(() => icons(props.build.summonerspells.map(key => props.data?.summonerspells.find(s => s.key === key))))
const itemIcons = computed(() => icons(props.build.items.map(id => props.data?.items.find(i => i.item_id === id))))
const questIcon = computed(() => props.build.role && !props.build.dummy ? [POSITION_ICONS[props.build.role]] : [])

const keystone = computed(() => {
  const ref = props.build.runes.find(r => r.row === 0)
  return props.data?.runes.find(r => r.rune_id === ref?.runeId && r.tree_id === props.build.runeTrees.primary)?.name ?? null
})
</script>

<style scoped>
.side { border-radius: 10px; padding: 10px; display: flex; gap: 10px; align-items: center; border: 2px solid transparent; text-align: left; }
.side.blue { background: linear-gradient(90deg, color-mix(in srgb, var(--blue) 18%, var(--panel)), var(--panel)); }
.side.red { background: linear-gradient(270deg, color-mix(in srgb, var(--red) 18%, var(--panel)), var(--panel)); flex-direction: row-reverse; text-align: right; }
.side.open { border-color: var(--accent); }
.portrait { width: 48px; height: 48px; border-radius: 8px; object-fit: cover; flex: none; background: var(--panel2); }
.name { font-weight: 700; font-size: 16px; }
.level { font-weight: 400; color: var(--muted); }
.mini { display: flex; gap: 3px; margin-top: 4px; min-height: 20px; }
.side.red .mini { justify-content: flex-end; }
.small { width: 20px; height: 20px; border-radius: 4px; }
.gap { width: 6px; }
.quest { margin-left: 6px; }
</style>
