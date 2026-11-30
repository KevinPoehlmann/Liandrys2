<template>
  <p v-if="failure" class="text-sm text-red-600">Could not load the {{ type }} schema: {{ failure }}</p>
  <SchemaRoot v-else-if="root && node" :root="root" :node="node" :model-value="modelValue" :original="original"
              @update:model-value="emit('update:modelValue', $event)" />
  <p v-else class="text-sm text-gray-500">Loading the form…</p>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import type { Json, RootSchema } from '@/utils/schema'
import { loadSchema } from './context'
import SchemaRoot from './SchemaRoot.vue'

// One field of a document (`q`, `passives`, …), rendered from the document type's editor schema. `original` is the
// field's stored value; what differs from it is marked and can be undone.
const props = defineProps<{ type: string, field: string, modelValue: Json, original: Json }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = shallowRef<RootSchema | null>(null)
const failure = ref<string | null>(null)
const node = computed(() => root.value?.properties?.[props.field])

onMounted(async () => {
  try {
    root.value = await loadSchema(props.type)
  } catch (error) {
    failure.value = error instanceof Error ? error.message : String(error)
  }
})
</script>
