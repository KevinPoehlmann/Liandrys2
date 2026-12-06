<template>
  <p v-if="failure" class="text-red-600">Could not load the {{ config.title.toLowerCase() }}: {{ failure }}</p>
  <div v-else-if="current && original" class="h-full min-h-0 flex flex-col">
    <header class="shrink-0 bg-white border rounded shadow-sm p-3 space-y-2">
      <div class="flex flex-wrap items-center gap-4">
        <img :src="imageUrl" alt="" class="w-12 h-12 rounded shadow" />
        <div class="min-w-0">
          <h1 class="text-xl font-bold truncate">{{ current.name }}</h1>
          <p class="text-xs text-gray-500">
            {{ config.title }} · {{ current[config.idField] }} · patch {{ current.patch }}
          </p>
        </div>
        <FactList v-if="!config.factsTab" :document="current" :keys="config.facts" inline />
        <div class="ml-auto flex items-center gap-4">
          <span v-if="unsaved" class="text-sm text-amber-700">{{ unsaved }} unsaved change{{ unsaved === 1 ? '' : 's' }}</span>
          <label class="inline-flex items-center gap-2 text-sm">
            <input v-model="validated" type="checkbox" />
            Validated
          </label>
          <button class="bg-blue-600 text-white px-4 py-2 rounded shadow disabled:opacity-50" :disabled="saving"
                  @click="confirming = true">
            {{ saving ? 'Saving…' : 'Save' }}
          </button>
        </div>
      </div>
      <div class="max-h-32 overflow-y-auto empty:hidden">
        <SaveResult :error="error" :warnings="warnings" :copied="copied" :saved="saved" />
      </div>
    </header>

    <nav class="shrink-0 flex flex-wrap items-end gap-1 border-b mt-3">
      <button v-for="tab in tabs" :key="tab.id" type="button" :title="tabTitle(tab)"
              :class="['px-3 py-1 rounded-t border border-b-0 text-sm -mb-px',
                       tab.id === active.id ? 'bg-white font-semibold' : 'bg-gray-50 text-gray-600 hover:bg-white']"
              @click="select(tab)">
        {{ tab.label }}
        <span v-if="tab.field !== null" :class="isValidated(tab) ? 'text-green-600' : 'text-gray-400'">
          {{ isValidated(tab) ? '✓' : '○' }}
        </span>
        <span v-if="isChanged(tab)" class="text-amber-600">●</span>
      </button>
      <ExtraAbilityAdd v-if="type === 'champion'" :champion="current" @add="addExtra" />
      <button v-if="active.entryKey !== undefined" type="button" class="ml-auto pb-1 text-sm text-red-700 hover:underline"
              @click="removeExtra(active)">
        Remove {{ active.label }}
      </button>
      <label v-if="active.field !== null"
             :class="['pb-1 inline-flex items-center gap-1 text-sm', active.entryKey === undefined ? 'ml-auto' : 'ml-4']">
        <input v-model="showJson" type="checkbox" />
        Raw JSON
      </label>
    </nav>

    <div class="flex-1 min-h-0 grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-4 pt-3">
      <aside class="min-h-0 overflow-y-auto pr-1">
        <!-- Stays at the top while the raw data below scrolls, so a chip is always one click away. -->
        <div v-show="active.field !== null" class="sticky top-0 z-10 bg-gray-100 pb-2">
          <div class="max-h-[40vh] overflow-y-auto">
            <NamedValues :from="active.slot" />
          </div>
        </div>
        <SourcePanel :texts="active.texts" :from="active.slot" :raw="raw" :raw-keys="active.raw" :failure="rawFailure"
                     :history="historyFor(histories, active)" />
      </aside>
      <section ref="formColumn" class="min-h-0 overflow-y-auto pr-1">
        <FormBreadcrumb v-if="active.field !== null && !showJson" :scroller="formColumn" :root="active.label" />
        <FactList v-if="active.field === null" :document="current" :keys="config.facts" />
        <pre v-else-if="showJson" class="text-xs whitespace-pre-wrap break-words bg-white border rounded p-2">{{
          JSON.stringify(tabValue(current, active), null, 2) }}</pre>
        <!-- Each form mounts on its first visit and stays mounted, so its open/closed blocks survive a tab switch. -->
        <template v-for="tab in visitedForms" :key="tab.id">
          <SchemaForm v-show="!showJson && tab.id === active.id" :type="type" :field="tab.field ?? ''"
                      :entry="tab.entryKey !== undefined"
                      :container="tab.slot" :model-value="tabValue(current, tab) ?? null"
                      :original="tabValue(original, tab)" @update:model-value="setTab(tab, $event)" />
        </template>
      </section>
    </div>

    <ModalConfirm v-if="confirming" :current="current" :original="original" @confirm="confirmSave"
                  @cancel="confirming = false" />
  </div>
  <p v-else class="text-gray-500">Loading…</p>
</template>

<script setup lang="ts">
import axios from 'axios'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { changesBetween } from '@/utils/diff'
import { containersOf, EDITOR_TYPES, tabValue, withTabValue } from '@/utils/editorTypes'
import { extrasOf, withoutExtra } from '@/utils/extraAbility'
import type { SpellChoice } from '@/utils/extraAbility'
import type { EditorTab, RawSource } from '@/utils/editorTypes'
import { historyFor } from '@/utils/patchHistory'
import type { SlotHistory } from '@/utils/patchHistory'
import { useSave } from '@/utils/save'
import type { Json, JsonObject } from '@/utils/schema'
import { provideEditor } from './schema/context'
import FormBreadcrumb from './schema/FormBreadcrumb.vue'
import NamedValues from './schema/NamedValues.vue'
import SchemaForm from './schema/SchemaForm.vue'
import ExtraAbilityAdd from './sections/ExtraAbilityAdd.vue'
import FactList from './sections/FactList.vue'
import ModalConfirm from './sections/ModalConfirm.vue'
import SaveResult from './sections/SaveResult.vue'
import SourcePanel from './sections/SourcePanel.vue'

const props = defineProps<{ type: string, id: string }>()
const route = useRoute()
const router = useRouter()
const config = EDITOR_TYPES[props.type]!

const current = ref<JsonObject | null>(null)
const original = ref<JsonObject | null>(null)
const tag = ref<string | null>(null)
const failure = ref<string | null>(null)
const raw = ref<Record<string, RawSource> | null>(null)
const rawFailure = ref<string | null>(null)
const histories = ref<SlotHistory[]>([])
const editor = provideEditor(props.type, current)
const { save, saving, saved, error, warnings, copied } = useSave(`/admin/${props.type}/`, current, original, tag)

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value))
const describe = (problem: unknown) => problem instanceof Error ? problem.message : String(problem)

onMounted(async () => {
  try {
    const { data, headers } = await axios.get<JsonObject>(`/${props.type}/${props.id}`)
    tag.value = headers.etag
    current.value = copy(data)
    original.value = copy(data)
  } catch (problem) {
    failure.value = describe(problem)
  }
  await Promise.all([loadRaw(), loadSpells(), loadHistory()])
})

async function loadHistory() {
  try {
    histories.value = (await axios.get<SlotHistory[]>(`/admin/${props.type}/${props.id}/history`)).data
  } catch {
    histories.value = []  // only a hint; editing works without it
  }
}

async function loadSpells() {
  if (props.type !== 'champion') return
  try {
    editor.spells.value = (await axios.get<SpellChoice[]>(`/admin/champion/${props.id}/spells`)).data
  } catch {
    // Without raw data there is nothing to pick; the raw panel already says why.
  }
}

async function loadRaw() {
  try {
    raw.value = (await axios.get<Record<string, RawSource>>(`/admin/${props.type}/${props.id}/raw`)).data
    rawFailure.value = null
  } catch (problem) {
    rawFailure.value = describe(problem)
  }
}

const tabs = computed(() => current.value ? config.tabs(current.value) : [])
const activeId = ref(typeof route.query.tab === 'string' ? route.query.tab : '')
// Only read once the document is loaded (the template waits for it), so there is always a first tab.
const active = computed(() => tabs.value.find(tab => tab.id === activeId.value) ?? tabs.value[0]!)
const visited = ref(new Set<string>())
watch(() => active.value?.id, id => { if (id) visited.value.add(id) }, { immediate: true })
const visitedForms = computed(() => tabs.value.filter(tab => tab.field !== null && visited.value.has(tab.id)))
const showJson = ref(false)
const formColumn = ref<HTMLElement | null>(null)

function select(tab: EditorTab) {
  activeId.value = tab.id
  // A chip click must not insert into a field of a tab that is out of sight.
  editor.target.value = null
  router.replace({ query: { ...route.query, tab: tab.id } })
}

function setTab(tab: EditorTab, value: Json) {
  current.value = withTabValue(current.value!, tab, value)
}

function addExtra(extra: JsonObject) {
  current.value = { ...current.value!, extra_abilities: [...extrasOf(current.value!), extra] }
  const added = tabs.value.find(tab => tab.entryKey === extra.key)
  if (added) select(added)
}

function removeExtra(tab: EditorTab) {
  if (!window.confirm(`Remove ${tab.label}? It is gone once you save.`)) return
  current.value = withoutExtra(current.value!, tab.entryKey!)
  select(tabs.value.find(other => other.id === 'r') ?? tabs.value[0]!)
}

const isChanged = (tab: EditorTab) =>
  tab.field !== null && changesBetween(tabValue(original.value, tab) ?? null, tabValue(current.value, tab) ?? null).length > 0
const isValidated = (tab: EditorTab) => containersOf(current.value, [tab]).every(container => container.validated)
const tabTitle = (tab: EditorTab) => tab.field === null ? '' : isValidated(tab) ? 'Validated' : 'Not validated'
const unsaved = computed(() => changesBetween(original.value, current.value).length)

// The server computes the document's `validated` from its containers, so the checkbox sets theirs.
const validated = computed({
  get: () => containersOf(current.value, tabs.value).every(container => container.validated),
  set: value => containersOf(current.value, tabs.value).forEach(container => { container.validated = value }),
})

const imageUrl = computed(() => {
  const image = current.value?.image as JsonObject | undefined
  return image ? `/images/${image.group}/${image.full}` : ''
})

const confirming = ref(false)
async function confirmSave() {
  confirming.value = false
  await save()
  // A newly picked spell of an extra ability has raw data now, and a validated slot has no history left.
  if (saved.value) await Promise.all([loadRaw(), loadHistory()])
}
</script>
