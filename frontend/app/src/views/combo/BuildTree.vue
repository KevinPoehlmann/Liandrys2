<template>
  <div class="node">
    <button type="button" class="item" :class="{ held: node.slot !== null, root }" :title="title" @click="click" @contextmenu.prevent="emit('buy', node.item)">
      <img :src="imageUrl(node.item.image)" :alt="node.item.name">
      <span>{{ node.item.gold }}</span>
    </button>
    <div v-if="node.parts.length" class="parts">
      <BuildTree v-for="(part, i) in node.parts" :key="i" :node="part" class="part" @select="item => emit('select', item)"
                 @buy="item => emit('buy', item)" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { BuildNode } from './buildPath'
import { type ItemEntry, imageUrl } from './catalog'

const props = defineProps<{ node: BuildNode; root?: boolean }>()
const emit = defineEmits<{ select: [item: ItemEntry]; buy: [item: ItemEntry] }>()

// The root is the item shown already, so a click buys it; a double click out of habit still buys only one.
function click(event: MouseEvent) {
  if (!props.root) emit('select', props.node.item)
  else if (event.detail <= 1) emit('buy', props.node.item)
}

const title = computed(() => `${props.node.item.name} · ${props.node.item.gold} gold${props.node.slot !== null ? ' · in the build' : ''}${props.root ? ' · click to buy' : ''}`)
</script>

<style scoped>
.node { display: flex; flex-direction: column; align-items: center; }
.item { display: flex; flex-direction: column; align-items: center; padding: 1px; font-size: 11px; border-radius: 6px; border: 2px solid transparent; }
.item:hover { border-color: var(--muted); }
.item.held { border-color: var(--accent); }
.item img { width: 32px; height: 32px; border-radius: 4px; }
.item.root { border-color: var(--line); }
.item.root:hover { border-color: var(--accent); }
.item.root img { width: 44px; height: 44px; }
.parts { position: relative; display: flex; margin-top: 8px; }
/* The lines: one down from the item, one across its parts (cut at the outer ones' centers), one down to each part. */
.parts::before { content: ''; position: absolute; top: -8px; left: 50%; height: 8px; border-left: 1px solid var(--muted); }
.part { position: relative; padding: 8px 3px 0; }
.part::before { content: ''; position: absolute; top: 0; left: 50%; height: 8px; border-left: 1px solid var(--muted); }
.part::after { content: ''; position: absolute; top: 0; left: 0; right: 0; border-top: 1px solid var(--muted); }
.part:first-child::after { left: 50%; }
.part:last-child::after { right: 50%; }
</style>
