<template>
  <div class="variant" :class="side">
    <button type="button" class="body" title="Show and edit this variant" @click="emit('show')">
      <img v-if="unit" :src="unit.icon" class="portrait" alt="">
      <div v-else class="portrait" />
      <span class="name">{{ label }}</span>
    </button>
    <button type="button" class="x" title="Remove this variant" @click="emit('remove')">✕</button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Side } from './api'
import { type PatchData, unitOf } from './catalog'
import type { Build } from './variant'

// The variant that isn't shown: small, so the one being edited stands out.
const props = defineProps<{ side: Side; build: Build; data: PatchData | null; label: string }>()
const emit = defineEmits<{ show: []; remove: [] }>()

const unit = computed(() => unitOf(props.build, props.data))
</script>

<style scoped>
.variant { position: relative; display: flex; border-radius: 10px; background: var(--panel2); }
.body { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 8px 10px; }
.portrait { width: 36px; height: 36px; border-radius: 8px; object-fit: cover; background: var(--panel); opacity: .8; }
.name { font-size: 12px; font-weight: 600; white-space: nowrap; }
.x { position: absolute; top: 2px; right: 4px; font-size: 11px; color: var(--muted); }
.x:hover { color: var(--text); }
</style>
