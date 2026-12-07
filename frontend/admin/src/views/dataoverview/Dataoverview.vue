<template>
  <div class="p-6 space-y-4">
    <h1 class="text-2xl font-bold">Data Overview</h1>

    <!-- Patch Selector -->
    <div class="flex items-center gap-4">
      <label for="patchSelect" class="font-semibold">Patch:</label>
      <select
        id="patchSelect"
        v-model="selectedPatch"
        @change="fetchAllData"
        class="border rounded px-2 py-1"
      >
        <option
          v-for="patch in patches"
          :key="patch.patch"
          :value="patch.patch"
        >
          {{ patchLabel(patch) }}
        </option>
      </select>

      <label for="mapSelect" class="font-semibold">Map:</label>
      <select
        id="mapSelect"
        v-model="selectedMapKey"
        class="border rounded px-2 py-1"
      >
        <option
          v-for="(map, i) in maps"
          :key="i"
          :value="map"
        >
          {{ map }}
        </option>
      </select>
      

      <label class="ml-4 inline-flex items-center space-x-2">
        <input type="checkbox" v-model="onlyShowInvalid" />
        <span>Only show unvalidated</span>
      </label>

      <input
        type="search"
        v-model="search"
        placeholder="Search all…"
        autofocus
        class="ml-auto border rounded px-2 py-1 w-64"
      />
    </div>

    <!-- 4-Column Layout for Data Sections -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
      <div v-for="(group, key) in groupedData" :key="key">
        <h2 class="text-xl font-semibold mb-2 capitalize">
          {{ key }}
          <span v-if="search" class="text-sm font-normal text-gray-500">({{ filtered(group).length }})</span>
        </h2>
        <div class="flex flex-col gap-2 max-h-96 overflow-y-auto">
          <div
            v-for="item in filtered(group)"
            :key="item._id"
            @click="navigateToEditor(key, item._id)"
            :class="[
              'flex items-center p-2 rounded text-white shadow cursor-pointer transition hover:opacity-80',
              item.validated ? 'bg-green-600' : 'bg-red-600'
            ]"
          >
            <img
              :src="imageUrl(item.image)"
              alt="item.name"
              class="w-10 h-10 object-contain mr-3"
            />
            <span class="font-semibold text-sm">{{ item.name }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { useEnums } from '@/utils/enums'
import { matchesSearch } from '@/utils/search'

const router = useRouter()
const enums = useEnums()

const patches = ref([])
const maps = computed(() => (enums.Map ?? []).map(map => map.value))
const selectedPatch = ref("")
const selectedMapKey = ref("")
watch(maps, ([first]) => { selectedMapKey.value ||= first ?? "" }, { immediate: true })
const onlyShowInvalid = ref(false)
const search = ref("")

const champions = ref([])
const items = ref([])
const runes = ref([])
const summoners = ref([])

const groupedData = computed(() => ({
  champions: champions.value,
  items: items.value,
  runes: runes.value,
  summonerspells: summoners.value,
}))

const typeRouteMap = {
  champions: 'champion',
  items: 'item',
  runes: 'rune',
  summonerspells: 'summonerspell',
}

function navigateToEditor(type, id) {
  const route = typeRouteMap[type]
  router.push({ name: route, params: { id } })
}

onMounted(async () => {
  const { data } = await axios.get("/patch/all")
  patches.value = data
  if (patches.value.length > 0) {
    selectedPatch.value = (patches.value.find(patch => !patch.preview) || patches.value[0]).patch
    await fetchAllData()
  }
})

function patchLabel(patch) {
  if (patch.preview) return `${patch.patch} (PBE preview, read-only)`
  return patch.updated_at ? `${patch.patch} (hotfix ${new Date(patch.updated_at).toLocaleString()})` : patch.patch
}

function imageUrl(image) {
  return `/images/${image.group}/${image.full}`
}

function filtered(list) {
  return list.filter(obj => {
    const invalidFilter = !onlyShowInvalid.value || !obj.validated
    const mapFilter = !selectedMapKey.value || (obj.maps && obj.maps.includes(selectedMapKey.value)) || !obj.maps
    return invalidFilter && mapFilter && matchesSearch(obj.name, search.value)
  })
}

async function fetchAllData() {
  const patch = selectedPatch.value

  const fetch = async (type, target) => {
    const res = await axios.get(`/${type}/all/${patch}`)
    target.value = res.data
  }

  await Promise.all([
    fetch("champion", champions),
    fetch("item", items),
    fetch("rune", runes),
    fetch("summonerspell", summoners),
  ])
}
</script>
  