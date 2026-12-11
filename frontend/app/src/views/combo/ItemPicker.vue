<template>
  <div class="picker">
    <div class="flex flex-wrap items-center gap-2">
      <input ref="field" v-model="query" class="query" type="search" :placeholder="`Search an item for slot ${slot + 1}…`"
             @keydown.enter="pickBest" @keydown.esc="emit('close')">
      <button type="button" class="btn" :disabled="!selected" @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn" @click="emit('close')">Close</button>
    </div>
    <div class="filters">
      <button v-for="filter in filters" :key="filter.key" type="button" class="pill" :class="{ on: chosen.includes(filter.key) }"
              @click="toggle(filter.key)">{{ filter.label }}</button>
      <button v-if="chosen.length" type="button" class="reset note" @click="chosen = []">reset</button>
    </div>
    <div class="list">
      <section v-for="group in groups" :key="group.label">
        <h5>{{ group.label }}</h5>
        <div class="pick-grid">
          <button v-for="item in group.items" :key="item.item_id" type="button" class="pick"
                  :class="{ on: item.item_id === selected }" :title="`${item.name} · ${item.gold} gold`" @click="pick(item)">
            <img :src="imageUrl(item.image)" alt="" loading="lazy">
            <span>{{ item.name }}</span>
          </button>
        </div>
      </section>
      <span v-if="!groups.length" class="note">No item matches.</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { type ItemEntry, imageUrl } from './catalog'
import { availableFilters, bestMatch, itemGroups } from './items'

// `slot`: the slot being filled (0-based), `selected`: the item in it. Query and filters stay while the slot changes.
const props = defineProps<{ items: ItemEntry[]; slot: number; selected: string | null }>()
const emit = defineEmits<{ pick: [item: ItemEntry]; clear: []; close: [] }>()

const query = ref('')
const chosen = ref<string[]>([])
const field = ref<HTMLInputElement | null>(null)
onMounted(() => field.value?.focus())

const filters = computed(() => availableFilters(props.items))
const groups = computed(() => itemGroups(props.items, query.value, chosen.value))

function toggle(key: string) {
  chosen.value = chosen.value.includes(key) ? chosen.value.filter(k => k !== key) : [...chosen.value, key]
}

// The query is for one item; the filters usually hold for the whole build.
function pick(item: ItemEntry) {
  emit('pick', item)
  query.value = ''
  field.value?.focus()
}

function pickBest() {
  const best = bestMatch(props.items, query.value, chosen.value)
  if (best) pick(best)
}
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.query { width: 100%; max-width: 280px; }
.filters { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.reset { text-decoration: underline; }
.list { max-height: 320px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }
h5 { margin: 0 0 4px; font-size: 11px; color: var(--muted); }
</style>
