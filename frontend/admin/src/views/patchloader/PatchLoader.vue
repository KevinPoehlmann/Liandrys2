<template>
  <div class="p-6 space-y-4">
    <h1 class="text-2xl font-bold">Patch Loader</h1>

    <div class="bg-white p-4 rounded shadow">
      <h2 class="font-semibold text-lg">Current Patch</h2>
      <p>Patch: {{ currentPatch?.patch || "—" }}</p>
      <p>Build: {{ currentPatch?.build || "—" }}</p>
      <p>Last hotfix: {{ currentPatch?.updated_at ? new Date(currentPatch.updated_at).toLocaleString() : "—" }}</p>
      <div v-if="patchLoadStatus === 'no-patch'" class="rounded-md bg-blue-100 p-4 text-blue-800 border border-blue-300">
        No patch loaded yet. Run the patch loader to begin.
      </div>

      <div v-if="patchLoadStatus === 'schema-error'" class="rounded-md bg-yellow-100 p-4 text-yellow-800 border border-yellow-300">
        Patch structure is outdated. Run the migration tool.
      </div>

      <div v-if="outdatedDocuments" class="rounded-md bg-yellow-100 p-4 text-yellow-800 border border-yellow-300">
        {{ outdatedDocuments }} documents need the migration; the loader won't start before it.
        <router-link to="/migration" class="underline">Database Migration</router-link>
      </div>
      <p v-if="migrationError" class="text-sm text-red-700">Could not check the migration status: {{ migrationError }}</p>

      <div v-if="patchLoadStatus === 'unknown-error'" class="rounded-md bg-red-100 p-4 text-red-800 border border-red-300">
        Could not connect to the backend. Please check your setup.
      </div>
    </div>

    <div class="bg-white p-4 rounded shadow">
      <h2 class="font-semibold text-lg">Available Updates</h2>
      <button @click="fetchAvailable" class="bg-blue-600 text-white py-2 px-4 rounded" :disabled="checking || isLoading">
        {{ checking ? "Checking..." : "Check for Updates" }}
      </button>
      <div v-if="hasUpdates" class="mt-2">
        <ul class="list-disc ml-6">
          <li v-if="available?.hotfix"><strong>Hotfix for {{ currentPatch?.patch }}</strong> – {{ hotfixLabel(available.hotfix) }}</li>
          <li v-for="patch in available?.patches" :key="patch"><strong>{{ patch }}</strong></li>
          <li v-if="available?.preview"><strong>PBE preview {{ available.preview }}</strong></li>
        </ul>
      </div>
      <p v-else-if="available">No updates available.</p>
      <p v-if="checkError" class="mt-2 text-sm text-red-700">{{ checkError }}</p>
    </div>

    <div class="space-y-2">
      <button @click="loadPatch" class="bg-green-600 text-white py-2 px-4 rounded" :disabled="isLoading || !hasUpdates || outdatedDocuments > 0">
        {{ isLoading ? "Loading Patch..." : "Load New Patch" }}
      </button>
      <div v-if="isLoading" class="bg-white p-4 rounded shadow text-sm space-y-1">
        <p class="font-semibold">{{ progressTitle }}</p>
        <div v-for="(count, type) in progress?.counts" :key="type" class="flex items-center gap-2">
          <span class="w-32 capitalize">{{ type }}</span>
          <div class="flex-1 h-2 bg-gray-200 rounded">
            <div class="h-2 bg-green-600 rounded" :style="{ width: percent(count) + '%' }"></div>
          </div>
          <span class="w-24 text-right tabular-nums">{{ count.loaded }} / {{ count.total }}</span>
        </div>
      </div>
      <p v-if="loadError" class="text-sm text-red-700">Could not start the load: {{ loadError }}</p>
      <p v-if="pollError" class="text-sm text-red-700">{{ pollError }}</p>
    </div>

    <div class="bg-gray-100 p-4 rounded shadow text-sm whitespace-pre-wrap">
      <h2 class="font-semibold text-lg">Loader Log</h2>
      <div class="flex items-center justify-between mb-2">
        <button
          @click="fetchLog"
          class="bg-gray-800 text-white text-xs px-2 py-1 rounded hover:bg-gray-700"
        >
          Refresh
        </button>
        <label class="flex items-center cursor-pointer text-xs text-gray-700">
          <div class="relative">
            <input type="checkbox" v-model="autoScroll" class="sr-only peer" />
            <div class="w-10 h-5 bg-gray-300 rounded-full peer-checked:bg-blue-600 transition-colors"></div>
            <div
            class="absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full transition-transform peer-checked:translate-x-5"
            ></div>
          </div>
          <span class="ml-2">Autoscroll</span>
        </label>
      </div>
      <pre v-if="log"
        ref="logBox"
        class="bg-black text-green-400 p-2 rounded overflow-y-auto max-h-96 min-h-40"
      >{{ log }}</pre>
      <p v-else class="italic text-gray-500">No log content available yet.</p>
      <p v-if="logError" class="text-red-700">Could not load the log file: {{ logError }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import axios from 'axios'
import { describeRequestError } from '@/utils/requestError'

interface Patch {
  patch: string
  build: string | null
  updated_at: string | null
}

interface Hotfix {
  build: string
  build_changed: boolean
  wiki_dates: string[]
}

interface Available {
  patches: string[]
  hotfix: Hotfix | null
  preview: string | null
}

interface Count {
  loaded: number
  total: number
}

interface Progress {
  patch: string
  kind: 'load' | 'patch' | 'preview' | 'hotfix'
  counts: Record<string, Count> | null
}

interface LoadStatus {
  loading: boolean
  progress: Progress | null
}

const POLL_MS = 2000
const KIND_LABELS: Record<Progress['kind'], string> = {
  load: 'Loading',
  patch: 'Patching forward to',
  preview: 'Loading the PBE preview',
  hotfix: 'Hotfixing',
}

const currentPatch = ref<Patch | null>(null)
const patchLoadStatus = ref("")
const available = ref<Available | null>(null)
const hasUpdates = computed(() => Boolean(available.value?.patches.length || available.value?.hotfix || available.value?.preview))
const checking = ref(false)
const log = ref("")
const logBox = ref<HTMLElement | null>(null)
const autoScroll = ref(true)
const isLoading = ref(false)
const progress = ref<Progress | null>(null)
const pollError = ref("")
const checkError = ref("")
const loadError = ref("")
const logError = ref("")
const migrationError = ref("")
const outdatedDocuments = ref(0)
let pollTimer: ReturnType<typeof setTimeout> | null = null
// A poll still awaiting its requests on unmount finds no timer to clear, so it checks this before scheduling the next.
let unmounted = false

const progressTitle = computed(() => {
  if (!progress.value) return 'Starting...'
  return `${KIND_LABELS[progress.value.kind]} ${progress.value.patch}`
})

onMounted(() => {
  fetchCurrentPatch()
  fetchMigrationStatus()
  poll()
})

onUnmounted(() => {
  unmounted = true
  stopPolling()
})

async function fetchMigrationStatus() {
  try {
    const { data } = await axios.get<{ outdated: Record<string, number> }>("/admin/migration/")
    outdatedDocuments.value = Object.values(data.outdated).reduce((sum, count) => sum + count, 0)
    migrationError.value = ""
  } catch (err) {
    migrationError.value = describeRequestError(err)
  }
}

async function fetchCurrentPatch() {
  try {
    const { data } = await axios.get<Patch>("/patch/")
    currentPatch.value = data
    patchLoadStatus.value = ""
  } catch (err) {
    const status = axios.isAxiosError(err) ? err.response?.status ?? 500 : 500
    patchLoadStatus.value = status === 404 ? "no-patch" : status === 422 ? "schema-error" : "unknown-error"
    currentPatch.value = null
  }
}

async function fetchAvailable() {
  checking.value = true
  try {
    const { data } = await axios.get<Available>("/admin/patch/status")
    available.value = data
    checkError.value = ""
  } catch (err) {
    available.value = null
    checkError.value = describeRequestError(err)
  } finally {
    checking.value = false
  }
}

function hotfixLabel(hotfix: Hotfix) {
  const parts = []
  if (hotfix.build_changed) parts.push(`new build ${hotfix.build}`)
  if (hotfix.wiki_dates.length) parts.push(`wiki: ${hotfix.wiki_dates.map(date => new Date(date).toLocaleDateString()).join(', ')}`)
  return parts.join(', ')
}

function percent(count: Count) {
  return count.total ? Math.min(100, (count.loaded / count.total) * 100) : 0
}

async function loadPatch() {
  try {
    await axios.post("/admin/patch/")
    loadError.value = ""
  } catch (err) {
    loadError.value = describeRequestError(err)
    return
  }
  // The load takes the lock before the backend answers the next request, so the first poll already sees it.
  isLoading.value = true
  poll()
}

// Status before log: once the status says "done", the log fetched after it is complete.
async function poll() {
  stopPolling()
  const wasLoading = isLoading.value
  try {
    const { data } = await axios.get<LoadStatus>("/admin/patch/load/status")
    isLoading.value = data.loading
    progress.value = data.progress
    pollError.value = ""
  } catch (err) {
    // isLoading keeps its last value, so only a running load is polled again.
    pollError.value = isLoading.value
      ? "Could not check the load status; retrying."
      : `Could not check the load status: ${describeRequestError(err)}`
  }
  await fetchLog()
  if (unmounted) return
  if (wasLoading && !isLoading.value) {
    await finishLoad()
  }
  if (isLoading.value) {
    pollTimer = setTimeout(poll, POLL_MS)
  }
}

async function finishLoad() {
  available.value = null
  progress.value = null
  await fetchCurrentPatch()
}

function stopPolling() {
  if (pollTimer !== null) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

async function fetchLog() {
  try {
    const { data } = await axios.get<string>("/logs/load_current.log", { responseType: 'text' })
    log.value = data
    logError.value = ""
  } catch (err) {
    logError.value = describeRequestError(err)
  }
}

watch(log, () => {
  nextTick(() => {
    if (logBox.value && autoScroll.value) {
      logBox.value.scrollTop = logBox.value.scrollHeight
    }
  })
})
</script>
