<template>
  <div class="picker">
    <input ref="field" v-model="query" class="query" type="search" placeholder="Search a champion…" @keydown.enter="pickFirst">
    <div class="grid">
      <button v-if="showDummy" type="button" class="entry" :class="{ on: dummy }" :title="DUMMY_NAME" @click="emit('dummy')">
        <img :src="dummyIcon" class="portrait" alt="">
        <span>{{ DUMMY_NAME }}</span>
      </button>
      <button v-for="champion in found" :key="champion.champion_id" type="button" class="entry"
              :class="{ on: champion.champion_id === selected }" :title="champion.name" @click="emit('pick', champion)">
        <img :src="imageUrl(champion.image)" class="portrait" alt="" loading="lazy">
        <span>{{ champion.name }}</span>
      </button>
      <span v-if="!found.length && !showDummy" class="note">No champion matches "{{ query }}".</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import dummyIcon from '@/assets/target_dummy.svg'
import { type ChampionEntry, DUMMY_NAME, imageUrl } from './catalog'
import { normalize, search } from './search'

const props = defineProps<{ champions: ChampionEntry[]; selected: string | null; dummy: boolean }>()
const emit = defineEmits<{ pick: [champion: ChampionEntry]; dummy: [] }>()

const query = ref('')
const field = ref<HTMLInputElement | null>(null)
onMounted(() => field.value?.focus())

const found = computed(() => search(props.champions, query.value, c => [c.name, c.champion_id]))
const showDummy = computed(() => normalize(DUMMY_NAME).includes(normalize(query.value)))

function pickFirst() {
  if (found.value.length) emit('pick', found.value[0])
  else if (showDummy.value) emit('dummy')
}
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.query { width: 100%; max-width: 280px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(64px, 1fr)); gap: 6px; max-height: 260px; overflow-y: auto; }
.entry { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 4px 2px; border-radius: 6px;
  border: 1px solid transparent; font-size: 11px; line-height: 1.1; text-align: center; }
.entry:hover { border-color: var(--line); background: var(--panel2); }
.entry.on { border-color: var(--accent); }
.portrait { width: 44px; height: 44px; border-radius: 6px; object-fit: cover; background: var(--panel2); }
</style>
