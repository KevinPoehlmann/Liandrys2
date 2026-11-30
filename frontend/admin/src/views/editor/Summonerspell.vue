<template>
  <div v-if="summoner" class="p-6 space-y-6">
    <h1 class="text-2xl font-bold">Summoner Spell Editor</h1>

    <!-- Top Info Block -->
    <div class="flex items-center gap-4">
      <img :src="imageUrl(summoner?.image)" class="w-20 h-20 rounded shadow" />
      <div>
        <p><strong>Name:</strong> {{ summoner?.name }}</p>
        <p><strong>Key:</strong> {{ summoner?.key }}</p>
        <p><strong>ID:</strong> {{ summoner?._id }}</p>
        <p><strong>Patch:</strong> {{ summoner?.patch }}</p>
      </div>
    </div>

    <details open>
      <summary class="text-lg font-semibold cursor-pointer">Ability</summary>
      <SchemaForm type="summonerspell" field="ability" v-model="summoner.ability" :original="originalSummoner.ability" />
    </details>

    <!-- Validation and Save -->
    <div class="flex items-center gap-4">
      <label class="inline-flex items-center gap-2">
        <input type="checkbox" v-model="summoner.ability.validated" />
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
      :current="summoner"
      :original="originalSummoner"
      @confirm="saveSummoner"
      @cancel="showConfirm = false"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'

import ModalConfirm from './sections/ModalConfirm.vue'
import SaveResult from './sections/SaveResult.vue'
import SchemaForm from './schema/SchemaForm.vue'
import { provideEditor } from './schema/context'
import { useSave } from '@/utils/save'

const route = useRoute()
const summoner = ref(null)
provideEditor('summonerspell', summoner)
const originalSummoner = ref(null)
const showConfirm = ref(false)
const { save, saving, saved, error, warnings } = useSave('/admin/summonerspell', summoner, originalSummoner)

onMounted(async () => {
  const { id } = route.params
  const { data } = await axios.get(`/summonerspell/${id}`)
  summoner.value = JSON.parse(JSON.stringify(data))
  originalSummoner.value = JSON.parse(JSON.stringify(data))
})

async function saveSummoner() {
  showConfirm.value = false
  await save()
}

function imageUrl(image) {
  return `/images/${image?.group}/${image?.full}`
}
</script>
