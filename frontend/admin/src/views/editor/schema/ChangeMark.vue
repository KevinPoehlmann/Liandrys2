<template>
  <span v-if="original === undefined" class="ml-1 text-xs font-normal text-emerald-700">new</span>
  <span v-else-if="changed" class="ml-1 text-xs font-normal text-amber-700">
    changed
    <button v-if="!readOnly" type="button" title="Undo: back to the stored value" class="ml-1 hover:underline"
            @click.prevent.stop="emit('revert', clone(original))">↺ undo</button>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { clone, isEqual } from '@/utils/diff'
import type { Json } from '@/utils/schema'

// For blocks (objects, lists, list entries): `original` undefined means the entry isn't stored yet.
const props = defineProps<{ value: Json, original: Json | undefined, readOnly?: boolean }>()
const emit = defineEmits<{ revert: [value: Json] }>()
const changed = computed(() => !isEqual(props.original, props.value))
</script>
