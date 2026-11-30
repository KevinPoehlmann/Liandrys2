<template>
  <div class="flex items-center gap-2">
    <img v-if="image" :src="`/images/${image.group}/${image.full}`" alt="" class="w-8 h-8 rounded shadow" />
    <select :value="modelValue" class="flex-1 px-2 py-1 border rounded text-sm" :class="unknown && 'text-red-700'"
            @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)">
      <option v-if="unknown" :value="modelValue">
        {{ modelValue === '' ? '— pick an icon —' : `${modelValue} (not among the champion's icons)` }}
      </option>
      <option v-for="key in keys" :key="key" :value="key">{{ key }}</option>
    </select>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { useEditor } from './context'

// A key of the champion's icons (its HUD folder, kept by the loader), shown with its image.
const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const editor = useEditor()
const keys = computed(() => Object.keys(editor.icons.value).sort())
const image = computed(() => editor.icons.value[props.modelValue])
const unknown = computed(() => !keys.value.includes(props.modelValue))
</script>
