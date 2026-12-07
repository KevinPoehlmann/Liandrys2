<template>
  <div class="relative pb-1">
    <button type="button" class="px-2 py-1 text-sm text-blue-700 hover:underline" @click="toggle">+ Extra ability</button>
    <form v-if="open" class="absolute left-0 top-full z-20 w-80 bg-white border rounded shadow p-3 space-y-2 text-sm"
          @submit.prevent="add">
      <p v-if="failure" class="text-red-600">{{ failure }}</p>
      <label class="block">
        Spell
        <select v-model="choice" class="block w-full border rounded px-1 py-0.5">
          <option :value="null">None (no data from the loader)</option>
          <option v-for="option in choices" :key="option.spell" :value="option">
            {{ choiceLabel(option) }}
          </option>
        </select>
      </label>
      <label v-if="!choice?.name" class="block">
        Name
        <input v-model.trim="name" class="block w-full border rounded px-1 py-0.5" />
        <span class="text-xs text-gray-500">The spell has none; the loader finds the wiki page by this one.</span>
      </label>
      <label class="block">
        Key
        <input v-model.trim="key" class="block w-full border rounded px-1 py-0.5 font-mono" />
      </label>
      <p v-if="problem" class="text-xs text-red-600">{{ problem }}</p>
      <div class="flex gap-4">
        <label>
          Ranks with
          <select v-model="rankFrom" class="border rounded px-1 py-0.5">
            <option v-for="slot in RANK_SLOTS" :key="slot" :value="slot">{{ slot.toUpperCase() }}</option>
          </select>
        </label>
        <label>
          Max rank
          <input v-model.number="maxrank" type="number" min="1" class="w-14 border rounded px-1 py-0.5" />
        </label>
      </div>
      <p class="text-xs text-gray-500">Tooltip and values (and the name, if it has one) come from the spell when you save.</p>
      <div class="flex justify-end gap-2">
        <button type="button" class="px-3 py-1 rounded bg-gray-200 hover:bg-gray-300" @click="open = false">Cancel</button>
        <button type="submit" class="px-3 py-1 rounded bg-blue-600 text-white disabled:opacity-50"
                :disabled="!!problem || !blank">
          Add
        </button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { choiceLabel, keyProblem, newExtraAbility, RANK_SLOTS, suggestedKey, unusedChoices } from '@/utils/extraAbility'
import type { SpellChoice } from '@/utils/extraAbility'
import { defaultFor, isObject, resolve } from '@/utils/schema'
import type { JsonObject } from '@/utils/schema'
import { loadSchema, useEditor } from '../schema/context'

const props = defineProps<{ champion: JsonObject }>()
const emit = defineEmits<{ add: [extra: JsonObject] }>()

const open = ref(false)
const failure = ref<string | null>(null)
const blank = ref<JsonObject | null>(null)
const choice = ref<SpellChoice | null>(null)
const name = ref('')
const key = ref('')
const rankFrom = ref('r')
const maxrank = ref(1)

const editor = useEditor()
const choices = computed(() => unusedChoices(editor.spells.value, props.champion))
const problem = computed(() => keyProblem(props.champion, key.value))

watch(choice, picked => { if (picked) key.value = suggestedKey(picked.name || name.value) })
watch(name, typed => { if (!choice.value?.name) key.value = suggestedKey(typed) })
watch(rankFrom, slot => {
  const ability = props.champion[slot]
  maxrank.value = isObject(ability) && typeof ability.maxrank === 'number' ? ability.maxrank : 1
}, { immediate: true })

async function toggle() {
  open.value = !open.value
  if (!open.value || blank.value) return
  try {
    const root = await loadSchema('champion')
    const entry = resolve(root.properties!.extra_abilities!, root).items!
    blank.value = defaultFor(entry, root) as JsonObject
  } catch (error) {
    failure.value = error instanceof Error ? error.message : String(error)
  }
}

function add() {
  if (problem.value || !blank.value) return
  emit('add', newExtraAbility(blank.value, props.champion,
    { key: key.value, name: name.value, rankFrom: rankFrom.value, maxrank: maxrank.value, choice: choice.value }))
  open.value = false
  choice.value = null
  name.value = ''
  key.value = ''
}
</script>
