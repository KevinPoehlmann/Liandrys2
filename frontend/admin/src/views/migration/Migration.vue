<template>
  <div class="p-6 space-y-4">
    <h1 class="text-2xl font-bold">Database Migration</h1>
    <div class="bg-white p-4 rounded shadow space-y-3">
      <table v-if="status" class="text-sm">
        <thead>
          <tr class="text-left"><th class="pr-6">Type</th><th class="pr-6">Version</th><th>Outdated documents</th></tr>
        </thead>
        <tbody>
          <tr v-for="(version, kind) in status.versions" :key="kind">
            <td class="pr-6">{{ kind }}</td>
            <td class="pr-6">{{ version }}</td>
            <td :class="{ 'text-yellow-700 font-semibold': status.outdated[kind] }">{{ status.outdated[kind] }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="status && !outdatedTotal">Everything is up to date.</p>
      <button class="bg-red-700 text-white py-2 px-4 rounded disabled:opacity-50" :disabled="!outdatedTotal || running"
              @click="showConfirm = true">
        {{ running ? "Migrating..." : "Migrate" }}
      </button>
      <p v-if="statusFailure" class="text-red-700">Could not load the migration status: {{ statusFailure }}</p>
      <p v-if="failure" class="text-red-700">{{ failure }}</p>
    </div>

    <div v-if="showConfirm" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div class="bg-white p-4 rounded shadow-xl">
        <h3 class="font-bold mb-2">Migrate Database?</h3>
        <p class="mb-4">This changes {{ outdatedTotal }} documents. Proceed?</p>
        <div class="flex justify-end space-x-2">
          <button class="bg-gray-200 px-4 py-1 rounded" @click="showConfirm = false">Cancel</button>
          <button class="bg-blue-600 text-white px-4 py-1 rounded" @click="runMigration">Confirm</button>
        </div>
      </div>
    </div>

    <div v-if="result" class="bg-white p-4 rounded shadow space-y-2 text-sm">
      <h3 class="font-semibold">Result</h3>
      <p v-for="(count, step) in result.migrated" :key="step">{{ step }}: {{ count }} documents</p>
      <p v-if="!Object.keys(result.migrated).length">Nothing to migrate.</p>
      <p v-for="(error, index) in result.errors" :key="index" class="text-red-700">{{ error }}</p>
      <details v-if="result.warnings.length">
        <summary class="text-yellow-700">{{ result.warnings.length }} warnings</summary>
        <p v-for="(warning, index) in result.warnings" :key="index">{{ warning }}</p>
      </details>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { describeRequestError } from '@/utils/requestError'

interface MigrationStatus {
  versions: Record<string, number>
  outdated: Record<string, number>
}

interface MigrationResult {
  migrated: Record<string, number>
  warnings: string[]
  errors: string[]
}

const status = ref<MigrationStatus | null>(null)
const result = ref<MigrationResult | null>(null)
const failure = ref("")
const statusFailure = ref("")
const showConfirm = ref(false)
const running = ref(false)

const outdatedTotal = computed(() =>
  Object.values(status.value?.outdated ?? {}).reduce((sum, count) => sum + count, 0))

onMounted(fetchStatus)

async function fetchStatus() {
  try {
    status.value = (await axios.get<MigrationStatus>("/admin/migration/")).data
    statusFailure.value = ""
  } catch (err) {
    statusFailure.value = describeRequestError(err)
  }
}

async function runMigration() {
  showConfirm.value = false
  running.value = true
  failure.value = ""
  try {
    result.value = (await axios.post<MigrationResult>("/admin/migration/")).data
  } catch (err) {
    failure.value = describeRequestError(err)
  } finally {
    running.value = false
    await fetchStatus()
  }
}
</script>
