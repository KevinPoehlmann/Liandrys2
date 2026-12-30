<template>
  <div class="palette">
    <span class="note">Add to <b>{{ champion }}</b> (Tab switches):</span>
    <span v-if="!slots.length" class="note">nothing, it doesn't act.</span>
    <button v-for="info in slots" :key="info.slot" class="pal" :disabled="info.rank === 0"
            :title="info.rank === 0 ? 'no ability points' : info.name" @click="emit('add', info.slot)">
      <img v-if="info.icon" :src="info.icon" class="icon" alt="">
      <span class="label">
        {{ info.name }}
        <span v-if="info.rank !== null" class="pips"><i v-for="n in info.maxRank" :key="n" :class="{ on: n <= info.rank }" /></span>
      </span>
      <kbd v-if="hotkeyOf(info.slot)">{{ hotkeyOf(info.slot) }}</kbd>
    </button>
    <span class="grow" />
    <button class="btn" :disabled="!count" @click="emit('clear')">Clear Lane</button>
  </div>
</template>

<script setup lang="ts">
import type { ActionType } from './api'
import type { SlotInfo } from './catalog'
import { HOTKEYS } from './hotkeys'

defineProps<{ champion: string; slots: SlotInfo[]; count: number }>()
const emit = defineEmits<{ add: [slot: ActionType]; clear: [] }>()

const hotkeyOf = (slot: ActionType) => Object.keys(HOTKEYS).find(key => HOTKEYS[key] === slot)?.toUpperCase()
</script>

<style scoped>
.palette { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
.pal { display: flex; align-items: center; gap: 5px; border: 1px solid var(--line); background: var(--panel2); border-radius: 7px;
  padding: 3px 8px 3px 3px; font-size: 12px; }
.pal:disabled { opacity: .4; cursor: default; }
.pal:hover:not(:disabled) { border-color: var(--muted); }
.label { display: flex; flex-direction: column; align-items: flex-start; line-height: 1.2; max-width: 110px; }
kbd { font-size: 10px; color: var(--muted); font-family: inherit; }
.grow { flex: 1; }
</style>
