<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <input ref="field" v-model="query" class="query" type="search" placeholder="Search an item…"
             @keydown.enter="buyBest" @keydown.esc="emit('close')">
      <div v-if="hasClasses" class="classes">
        <button v-for="shopClass in SHOP_CLASSES" :key="shopClass" type="button" class="filter" :class="{ on: chosenClass === shopClass }"
                :title="shopClass" @click="chosenClass = toggled(chosenClass, shopClass)">
          <img :src="CLASS_ICONS[shopClass.toLowerCase()]" :alt="shopClass">
        </button>
      </div>
      <span class="note">Click shows an item; right click, double click or Enter buys it.</span>
      <button type="button" class="btn ml-auto" @click="emit('close')"><span class="cross">✕</span> Close</button>
    </div>
    <!-- A double click buys; without this it would also select the texts and icons around it. -->
    <div class="body" @mousedown="event => event.detail > 1 && event.preventDefault()">
      <div class="filters">
        <button type="button" class="filter reset" :disabled="!chosen.length" title="Reset the filters" @click="chosen = []">✕</button>
        <button v-for="(filter, i) in filters" :key="filter.key" type="button" class="filter"
                :class="{ on: chosen.includes(filter.key), first: filter.group !== filters[i - 1]?.group }"
                :title="filter.label" @click="toggle(filter.key)">
          <img :src="STAT_ICONS[filter.key]" class="stat-icon" :class="filter.key" :alt="filter.label">
        </button>
      </div>
      <div class="list">
        <section v-for="group in groups" :key="group.label">
          <h5>{{ group.label }}</h5>
          <div class="pick-grid">
            <button v-for="item in group.items" :key="item.item_id" type="button" class="pick"
                    :class="{ on: item.item_id === shown?.item_id, blocked: blocker(item) }" :title="[item.name, blocker(item)].filter(Boolean).join(' · ')"
                    @click="shown = item" @dblclick="buy(item)" @contextmenu.prevent="buy(item)">
              <img :src="imageUrl(item.image)" :alt="item.name" loading="lazy">
              <span>{{ item.gold }}</span>
            </button>
          </div>
        </section>
        <span v-if="!groups.length" class="note">No item matches.</span>
      </div>
      <aside class="detail" @click.capture="buyOnSecondClick">
        <template v-if="shown && path">
          <div v-if="upgrades.length">
            <h5>Builds Into</h5>
            <div class="upgrades">
              <button v-for="item in upgrades" :key="item.item_id" type="button" :title="`${item.name} · ${item.gold} gold`"
                      @click="browse(item)" @contextmenu.prevent="buy(item)">
                <img :src="imageUrl(item.image)" :alt="item.name">
              </button>
            </div>
          </div>
          <BuildTree :node="path" root class="tree" @select="browse" @buy="buy" />
          <button type="button" class="btn purchase" :disabled="!!blocker(shown)" @click="buy(shown)">Purchase Item</button>
          <span v-if="blocker(shown)" class="blocker">{{ blocker(shown) }}</span>
          <div class="flex items-center gap-2">
            <img :src="imageUrl(shown.image)" class="detail-icon" alt="">
            <div>
              <b>{{ shown.name }}</b>
              <span class="gold"><img :src="goldIcon" alt="gold">{{ shown.gold }}</span>
            </div>
          </div>
          <div class="description">
            <TooltipText v-if="tooltips?.[shown._id]?.lines.length" :tooltip="tooltips[shown._id]" />
            <ul v-else class="stats">
              <li v-for="line in statLines(shown.stats)" :key="line.text">
                <img v-if="line.icon" :src="STAT_ICONS[line.icon]" class="stat-icon" :class="line.icon" alt="">{{ line.text }}
              </li>
            </ul>
          </div>
        </template>
        <span v-else class="note">Click an item to see its stats and build path.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import goldIcon from '@/assets/gold.png'
import type { Tooltip } from './api'
import { buildPath, byId } from './buildPath'
import { type ItemEntry, imageUrl } from './catalog'
import { type ChampionClass, CLASS_ICONS, toggled } from './championFilter'
import { SHOP_CLASSES, availableFilters, bestMatch, itemGroups, itemsOfClass, pickable, statLines } from './items'
import { STAT_ICONS } from './statIcons'
import BuildTree from './BuildTree.vue'
import TooltipText from './TooltipText.vue'

// `held`: the build's items by slot, for the components it already has. The filters stay while the build fills up.
// `tooltips`: by the items' `_id`, with the build's numbers; null while they load (the stats stand in).
// `blocker`: why the build can't take an item, or null; such an item stays visible, greyed out, with the reason.
const props = defineProps<{ items: ItemEntry[]; held: (string | null)[]; tooltips: Record<string, Tooltip> | null;
  blocker: (item: ItemEntry) => string | null }>()
const emit = defineEmits<{ buy: [item: ItemEntry]; close: [] }>()

const query = ref('')
const chosen = ref<string[]>([])
const chosenClass = ref<ChampionClass | null>(null)
// Items from before the migration have no classes.
const hasClasses = computed(() => props.items.some(item => item.shop_classes.length))
const offered = computed(() => itemsOfClass(props.items, chosenClass.value))
const field = ref<HTMLInputElement | null>(null)
onMounted(() => field.value?.focus())

const filters = computed(() => availableFilters(props.items))
const shown = ref<ItemEntry | null>(null)
const itemsById = computed(() => byId(props.items))
const path = computed(() => shown.value && buildPath(shown.value, props.held, itemsById.value))
const upgrades = computed(() => (shown.value?.into ?? [])
  .map(id => itemsById.value.get(id))
  .filter((item): item is ItemEntry => !!item && pickable(item)))
const groups = computed(() => itemGroups(offered.value, query.value, chosen.value))

function toggle(key: string) {
  chosen.value = chosen.value.includes(key) ? chosen.value.filter(k => k !== key) : [...chosen.value, key]
}

// The query is for one item; the filters usually hold for the whole build.
function buy(item: ItemEntry) {
  shown.value = item
  if (props.blocker(item)) return
  emit('buy', item)
  query.value = ''
  field.value?.focus({ preventScroll: true })
}

// In the detail column the first click already swaps the build path under the mouse, so a double click's second click
// lands anywhere in it: it buys what the first one picked.
let browsing = false
function browse(item: ItemEntry) {
  shown.value = item
  browsing = true
}
function buyOnSecondClick(event: MouseEvent) {
  if (browsing && event.detail === 2 && shown.value) {
    event.stopPropagation()
    buy(shown.value)
  }
  browsing = false
}

function buyBest() {
  const best = bestMatch(offered.value.filter(item => !props.blocker(item)), query.value, chosen.value)
  if (best) buy(best)
}
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.query { width: 100%; max-width: 280px; }
/* Filters | items | detail like the in-game shop; capping the items keeps the grid easy to scan. */
.body { display: flex; gap: 12px; }
.filters { display: flex; flex-direction: column; gap: 3px; flex: none; }
.filter { width: 34px; height: 25px; display: grid; place-items: center; border-radius: 6px; border: 1px solid transparent;
  font-size: 9px; color: var(--muted); }
.filter:hover { border-color: var(--line); background: var(--panel2); }
.filter.on { border-color: var(--accent); background: var(--panel2); color: var(--text); }
.filter img { width: 20px; height: 20px; }
.filter.first { position: relative; margin-top: 7px; }
.filter.first::before { content: ''; position: absolute; top: -6px; left: 4px; right: 4px; border-top: 1px solid var(--line); }
.reset { font-size: 11px; }
.reset:disabled { opacity: .35; pointer-events: none; }
.list { flex: 0 1 620px; min-width: 0;  max-height: 500px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; }
.list .pick-grid { grid-template-columns: repeat(auto-fill, minmax(52px, 1fr)); gap: 4px; }
h5 { margin: 0 0 4px; font-size: 11px; color: var(--muted); }
.list h5 { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--text); }
.detail { flex: 1 1 240px; min-width: 200px; max-height: 500px; overflow-y: auto; display: flex; flex-direction: column;
  gap: 8px; padding-left: 12px; border-left: 1px solid var(--line); font-size: 13px; }
.upgrades { display: flex; flex-wrap: wrap; gap: 4px; }
.upgrades img { width: 44px; height: 44px; border-radius: 4px; }
.tree { flex: none; }
.purchase { flex: none; padding: 6px; font-weight: 600; }
.purchase:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.detail-icon { width: 40px; height: 40px; border-radius: 6px; }
.gold { display: flex; align-items: center; gap: 3px; font-size: 12px; font-weight: 600; }
.gold img { width: 16px; height: 16px; }
/* Only the text scrolls, so the build path and the button stay in place. */
.description { flex: 1 1 auto; min-height: 90px; overflow-y: auto; }
.stats { display: flex; flex-direction: column; gap: 2px; }
.stats li { display: flex; align-items: center; gap: 4px; }
.stats img { width: 14px; height: 14px; }
.classes { display: flex; gap: 2px; }
.classes img { filter: grayscale(1); opacity: .55; }
.classes .filter:hover img, .classes .filter.on img { filter: none; opacity: 1; }
.pick.blocked img { filter: grayscale(1); opacity: .4; }
.pick.blocked span { color: var(--muted); }
.blocker { color: var(--red); font-size: 12px; }
</style>
