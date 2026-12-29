<template>
  <div class="picker" @keydown.esc="emit('close')">
    <div class="flex flex-wrap items-center gap-3">
      <input ref="field" v-model="query" class="query" type="search" placeholder="Search a champion…" @keydown.enter="pickFirst">
      <div class="filter-row">
        <button v-for="position in POSITIONS" :key="position" type="button" class="filter" :class="{ on: filter.position === position }"
                :title="POSITION_LABELS[position]" @click="filter.position = toggled(filter.position, position)">
          <img :src="POSITION_ICONS[position]" :alt="POSITION_LABELS[position]">
        </button>
      </div>
      <span class="divider" />
      <div class="filter-row">
        <button v-for="championClass in CLASSES" :key="championClass" type="button" class="filter"
                :class="{ on: filter.championClass === championClass }" :title="championClass"
                @click="filter.championClass = toggled(filter.championClass, championClass)">
          <img :src="CLASS_ICONS[championClass.toLowerCase()]" :alt="championClass">
        </button>
      </div>
    </div>
    <div class="pick-grid">
      <button v-if="showDummy" type="button" class="pick" :class="{ on: dummy }" :title="DUMMY_NAME" @click="emit('dummy')">
        <img :src="dummyIcon" alt="">
        <span>{{ DUMMY_NAME }}</span>
      </button>
      <button v-for="champion in found" :key="champion.champion_id" type="button" class="pick"
              :class="{ on: champion.champion_id === selected }" :title="champion.name" @click="emit('pick', champion)">
        <img :src="imageUrl(champion.image)" alt="" loading="lazy">
        <span>{{ champion.name }}</span>
      </button>
      <span v-if="!found.length && !showDummy" class="note">No champion matches.</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import dummyIcon from '@/assets/target_dummy.svg'
import { type ChampionEntry, DUMMY_NAME, imageUrl } from './catalog'
import { type ChampionFilter, CLASSES, CLASS_ICONS, POSITIONS, POSITION_ICONS, POSITION_LABELS, matchesFilter,
  toggled } from './championFilter'
import { normalize, search } from './search'

const props = defineProps<{ champions: ChampionEntry[]; selected: string | null; dummy: boolean }>()
const emit = defineEmits<{ pick: [champion: ChampionEntry]; dummy: []; close: [] }>()

const query = ref('')
const filter = reactive<ChampionFilter>({ position: null, championClass: null })
const field = ref<HTMLInputElement | null>(null)
onMounted(() => field.value?.focus())

const filtering = computed(() => !!(filter.position || filter.championClass))
const found = computed(() => search(props.champions.filter(c => matchesFilter(c, filter)), query.value, c => [c.name, c.champion_id]))
// The dummy has no position or class, so a filter hides it.
const showDummy = computed(() => !filtering.value && normalize(DUMMY_NAME).includes(normalize(query.value)))

function pickFirst() {
  if (found.value.length) emit('pick', found.value[0])
  else if (showDummy.value) emit('dummy')
}
</script>

<style scoped>
/* As wide and high as the item shop's list: a narrower grid is easier to scan. */
.picker { display: flex; flex-direction: column; gap: 8px; max-width: 620px; }
.query { flex: 1 1 180px; min-width: 0; }
.filter-row { display: flex; gap: 2px; }
.divider { width: 1px; height: 22px; background: var(--line); }
.filter { width: 30px; height: 30px; display: grid; place-items: center; border-radius: 6px; border: 1px solid transparent; }
.filter:hover { border-color: var(--line); background: var(--panel2); }
.filter.on { border-color: var(--accent); background: var(--panel2); }
.filter img { width: 22px; height: 22px; filter: grayscale(1); opacity: .55; }
.filter:hover img, .filter.on img { filter: none; opacity: 1; }
.picker .pick-grid { grid-template-columns: repeat(auto-fill, minmax(76px, 1fr)); max-height: 440px; overflow-y: auto; }
.picker .pick img { width: 64px; height: 64px; }
</style>
