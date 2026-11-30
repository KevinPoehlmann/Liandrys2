<template>
  <div v-if="champion" class="p-6 space-y-6">
    <h1 class="text-2xl font-bold">Champion Editor</h1>

    <!-- Top Info Block -->
    <div class="flex items-center gap-4">
      <img :src="imageUrl(champion?.image)" class="w-20 h-20 rounded shadow" />
      <div>
        <p><strong>Name:</strong> {{ champion?.name }}</p>
        <p><strong>Key:</strong> {{ champion?.key }}</p>
        <p><strong>ID:</strong> {{ champion?._id }}</p>
        <p><strong>Champion ID:</strong> {{ champion?.champion_id }}</p>
        <p><strong>Patch:</strong> {{ champion?.patch }}</p>
        <p><strong>Last Changed:</strong> {{ champion?.last_changed }}</p>
      </div>
    </div>

    <!-- Collapsible Sections -->
    <details open>
      <summary class="text-lg font-semibold cursor-pointer">Base Stats</summary>
      <ChampionStats :champion="champion" />
    </details>

    <details>
      <summary class="text-lg font-semibold cursor-pointer">Passive</summary>
      <SchemaForm type="champion" field="passive" container="passive" v-model="champion.passive" :original="originalChampion.passive" />
    </details>

    <details v-for="slot in ['q', 'w', 'e', 'r']" :key="slot">
      <summary class="text-lg font-semibold cursor-pointer uppercase">{{ slot }} Ability</summary>
      <SchemaForm type="champion" :field="slot" :container="slot" v-model="champion[slot]" :original="originalChampion[slot]" />
    </details>

    <details>
      <summary class="text-lg font-semibold cursor-pointer">Extra Abilities</summary>
      <SchemaForm type="champion" field="extra_abilities" v-model="champion.extra_abilities"
                  :original="originalChampion.extra_abilities" />
    </details>

    <!-- Validation and Save -->
    <div class="flex items-center gap-4">
      <label class="inline-flex items-center gap-2">
        <input type="checkbox" v-model="validated" />
        <span>Validated</span>
      </label>
      <button class="bg-blue-600 text-white px-4 py-2 rounded shadow disabled:opacity-50" :disabled="saving"
              @click="showConfirm = true">
        {{ saving ? 'Saving…' : 'Save Changes' }}
      </button>
    </div>
    <SaveResult :error="error" :warnings="warnings" :saved="saved" />

    <!-- Confirmation Modal -->
    <ModalConfirm
      v-if="showConfirm"
      :current="champion"
      :original="originalChampion"
      @confirm="saveChampion"
      @cancel="showConfirm = false"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'

import ChampionStats from './sections/ChampionStats.vue'
import ModalConfirm from './sections/ModalConfirm.vue'
import SaveResult from './sections/SaveResult.vue'
import SchemaForm from './schema/SchemaForm.vue'
import { provideEditor } from './schema/context'
import { useSave } from '@/utils/save'

const route = useRoute()
const champion = ref(null)
provideEditor('champion', champion)

// The server computes champion.validated from the passive and the abilities, so the checkbox sets those.
const containers = () => {
  const { passive, q, w, e, r, extra_abilities = [] } = champion.value
  return [passive, q, w, e, r, ...extra_abilities]
}
const validated = computed({
  get: () => containers().every(container => container.validated),
  set: value => containers().forEach(container => { container.validated = value })
})
const originalChampion = ref(null)
const showConfirm = ref(false)
const { save, saving, saved, error, warnings } = useSave('/admin/champion/', champion, originalChampion)

onMounted(async () => {
  const { id } = route.params
  const { data } = await axios.get(`/champion/${id}`)
  champion.value = JSON.parse(JSON.stringify(data))
  originalChampion.value = JSON.parse(JSON.stringify(data))
})

function imageUrl(image) {
  return `/images/${image?.group}/${image?.full}`
}


async function saveChampion() {
  showConfirm.value = false
  await save()
}
</script>

<style scoped>
details summary::-webkit-details-marker {
  display: none;
}
</style>