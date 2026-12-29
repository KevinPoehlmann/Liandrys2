<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <input ref="field" v-model="query" class="query" type="search" :placeholder="`Search an item for slot ${slot + 1}…`"
             @keydown.enter="pickBest" @keydown.esc="emit('close')">
      <button type="button" class="btn" :disabled="!selected" @click="emit('clear')">Clear slot</button>
      <button type="button" class="btn ml-auto" @click="emit('close')">Close</button>
    </div>
    <div class="body">
      <div class="filters">
        <button v-for="filter in filters" :key="filter.key" type="button" class="filter" :class="{ on: chosen.includes(filter.key) }"
                :title="filter.label" @click="toggle(filter.key)">
          <img v-if="STAT_ICONS[filter.key]" :src="STAT_ICONS[filter.key]" :alt="filter.label">
          <span v-else>Active</span>
        </button>
        <button v-if="chosen.length" type="button" class="reset note" title="Reset the filters" @click="chosen = []">✕</button>
      </div>
      <div class="list">
        <section v-for="group in groups" :key="group.label">
          <h5>{{ group.label }}</h5>
          <div class="pick-grid">
            <button v-for="item in group.items" :key="item.item_id" type="button" class="pick"
                    :class="{ on: item.item_id === selected, blocked: blocker(item) }" :aria-disabled="!!blocker(item)" @click="pick(item)"
                    @mouseenter="hovered = item" @mouseleave="hovered = null">
              <img :src="imageUrl(item.image)" alt="" loading="lazy">
              <span>{{ item.name }}</span>
            </button>
          </div>
        </section>
        <span v-if="!groups.length" class="note">No item matches.</span>
      </div>
      <aside class="detail">
        <template v-if="shown">
          <div class="flex items-center gap-2">
            <img :src="imageUrl(shown.image)" class="detail-icon" alt="">
            <div>
              <b>{{ shown.name }}</b>
              <span class="gold"><img :src="goldIcon" alt="gold">{{ shown.gold }}</span>
            </div>
          </div>
          <span v-if="blocker(shown)" class="blocker">{{ blocker(shown) }}</span>
          <TooltipText v-if="tooltips?.[shown._id]?.lines.length" :tooltip="tooltips[shown._id]" />
          <template v-else>
            <ul class="stats">
              <li v-for="line in statLines(shown.stats)" :key="line">{{ line }}</li>
            </ul>
            <span v-if="shown.active" class="note">Has an active.</span>
          </template>
        </template>
        <span v-else class="note">Point at an item to see it here.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import goldIcon from '@/assets/gold.png'
import type { Tooltip } from './api'
import { type ItemEntry, imageUrl } from './catalog'
import { availableFilters, bestMatch, itemGroups, statLines } from './items'
import { STAT_ICONS } from './statIcons'
import TooltipText from './TooltipText.vue'

// `slot`: the slot being filled (0-based), `selected`: the item in it. Query and filters stay while the slot changes.
// `tooltips`: by the items' `_id`, with the build's numbers; null while they load (the stats stand in).
// `blocker`: why the build can't take an item, or null; such an item stays visible, greyed out, with the reason.
const props = defineProps<{ items: ItemEntry[]; slot: number; selected: string | null; tooltips: Record<string, Tooltip> | null;
  blocker: (item: ItemEntry) => string | null }>()
const emit = defineEmits<{ pick: [item: ItemEntry]; clear: []; close: [] }>()

const query = ref('')
const chosen = ref<string[]>([])
const field = ref<HTMLInputElement | null>(null)
onMounted(() => field.value?.focus())

const filters = computed(() => availableFilters(props.items))
// The detail column shows the item under the mouse, else the one in the slot.
const hovered = ref<ItemEntry | null>(null)
const shown = computed(() => hovered.value ?? props.items.find(item => item.item_id === props.selected) ?? null)
const groups = computed(() => itemGroups(props.items, query.value, chosen.value))

function toggle(key: string) {
  chosen.value = chosen.value.includes(key) ? chosen.value.filter(k => k !== key) : [...chosen.value, key]
}

// The query is for one item; the filters usually hold for the whole build.
function pick(item: ItemEntry) {
  if (props.blocker(item)) return
  emit('pick', item)
  hovered.value = null
  query.value = ''
  field.value?.focus()
}

function pickBest() {
  const best = bestMatch(props.items.filter(item => !props.blocker(item)), query.value, chosen.value)
  if (best) pick(best)
}
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.query { width: 100%; max-width: 280px; }
/* Filters | items | detail like the in-game shop; capping the items keeps the grid easy to scan. */
.body { display: flex; gap: 12px; }
.filters { display: flex; flex-direction: column; gap: 3px; flex: none; }
.filter { width: 34px; height: 28px; display: grid; place-items: center; border-radius: 6px; border: 1px solid transparent;
  font-size: 9px; color: var(--muted); }
.filter:hover { border-color: var(--line); background: var(--panel2); }
.filter.on { border-color: var(--accent); background: var(--panel2); color: var(--text); }
.filter img { width: 20px; height: 20px; }
.reset { font-size: 11px; }
/* The right padding takes a long name in the last column (Morellonomicon), which would bring a horizontal scrollbar. */
.list { flex: 0 1 620px; min-width: 0; padding-right: 8px; max-height: 440px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }
h5 { margin: 0 0 4px; font-size: 11px; color: var(--muted); }
.detail { flex: 1 1 240px; min-width: 200px; max-height: 440px; overflow-y: auto; display: flex; flex-direction: column;
  gap: 8px; padding-left: 12px; border-left: 1px solid var(--line); font-size: 13px; }
.detail-icon { width: 48px; height: 48px; border-radius: 6px; }
.gold { display: flex; align-items: center; gap: 3px; font-size: 12px; font-weight: 600; }
.gold img { width: 16px; height: 16px; }
.stats { display: flex; flex-direction: column; gap: 2px; }
/* aria-disabled instead of disabled: a disabled button gets no mouseenter, and the detail column needs it for the reason. */
.pick.blocked { cursor: not-allowed; }
.pick.blocked img { filter: grayscale(1); opacity: .4; }
.pick.blocked span { color: var(--muted); }
.blocker { color: var(--red); font-size: 12px; }
</style>
