<template>
  <select :value="modelValue" class="w-full px-2 py-1 border rounded text-sm"
          :class="unknown && 'text-red-700'" @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)">
    <!-- A stored name that no buff here defines stays visible instead of silently becoming the first option. -->
    <option v-if="unknown" :value="modelValue">
      {{ modelValue === '' ? '— pick a buff —' : `${modelValue} (not defined here)` }}
    </option>
    <option v-for="buff in editor.buffs.value" :key="buff" :value="buff">{{ buff }}</option>
  </select>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { useEditor } from './context'

// A buff of the same document (any container or pet passive), as the simulation and the data checks resolve it.
const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const editor = useEditor()
const unknown = computed(() => !editor.buffs.value.includes(props.modelValue))
</script>
