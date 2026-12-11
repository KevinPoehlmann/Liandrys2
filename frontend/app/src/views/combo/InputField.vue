<template>
  <div class="input" :title="input.description || undefined">
    <span class="label"><span v-if="showOrigin" class="note">{{ input.origin.name }} · </span>{{ label }}</span>
    <span v-if="control === 'choice'" class="seg">
      <button v-for="(choice, i) in input.choices" :key="choice" :class="{ on: value === i }" @click="emit('set', i)">{{ choice }}</button>
    </span>
    <input v-else-if="control === 'toggle'" type="checkbox" :checked="value === 1" @change="onToggle">
    <span v-else-if="Array.isArray(value)" class="list">
      <span v-for="(single, i) in value" :key="i" class="entry">
        <input type="number" :min="input.min ?? undefined" :max="input.max ?? undefined" :step="step" :value="single"
               @change="e => setEntry(i, e)">
        <button class="arrow" title="remove" @click="removeEntry(i)">✕</button>
      </span>
      <button class="btn" @click="addEntry">+</button>
    </span>
    <span v-else class="number">
      <input v-if="bounded" type="range" :min="input.min!" :max="input.max!" :step="step" :value="value" @input="onNumber">
      <input type="number" :min="input.min ?? undefined" :max="input.max ?? undefined" :step="step" :value="value" @change="onNumber">
    </span>
    <button v-if="changed" class="arrow" title="back to the default" @click="emit('set', input.default)">↺</button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ScenarioInput } from './api'
import { type InputValue, controlOf, stepOf } from './inputs'

const props = defineProps<{ input: ScenarioInput; value: InputValue; showOrigin?: boolean }>()
const emit = defineEmits<{ set: [value: InputValue] }>()

const control = computed(() => controlOf(props.input))
const step = computed(() => stepOf(props.input))
const bounded = computed(() => props.input.min !== null && props.input.max !== null)
const changed = computed(() => JSON.stringify(props.value) !== JSON.stringify(props.input.default))
// The name in the data is an identifier ("pyromania_start"); the description, if any, shows on hover.
const label = computed(() => props.input.name.replace(/_/g, ' '))

const numberOf = (event: Event) => Number((event.target as HTMLInputElement).value)

function onNumber(event: Event) {
  const value = numberOf(event)
  if (Number.isFinite(value)) emit('set', value)
}

const onToggle = (event: Event) => emit('set', (event.target as HTMLInputElement).checked ? 1 : 0)

const list = () => [...(props.value as number[])]
function setEntry(index: number, event: Event) {
  const value = numberOf(event)
  if (!Number.isFinite(value)) return
  const values = list()
  values[index] = value
  emit('set', values)
}
const removeEntry = (index: number) => emit('set', list().filter((_, i) => i !== index))
const addEntry = () => emit('set', [...list(), props.input.min ?? 0])
</script>

<style scoped>
.input { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.label { min-width: 150px; }
.number, .list, .entry { display: inline-flex; align-items: center; gap: 6px; }
input[type="number"] { width: 70px; }
input[type="range"] { width: 120px; }
.arrow { font-size: 11px; color: var(--muted); }
</style>
