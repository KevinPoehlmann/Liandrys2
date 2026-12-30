<template>
  <div class="picker">
    <div class="flex items-center gap-2">
      <span class="note">A primary tree with four runes, a second tree with two of different rows, and three stat shards.</span>
      <button type="button" class="btn ml-auto" :disabled="!selection.refs.length && !selection.trees.primary" @click="emit('clear')">
        Clear Page
      </button>
      <button type="button" class="btn" @click="emit('close')"><span class="cross">✕</span> Close</button>
    </div>
    <div class="body">
      <section v-for="column in columns" :key="column.label" class="column">
        <h5>{{ column.label }}</h5>
        <div v-if="column.role" class="trees">
          <button v-for="tree in column.trees" :key="tree.id" type="button" class="tree"
                  :class="{ on: tree.id === selection.trees[column.role] }" :title="tree.name"
                  @click="emit('update', pickTree(selection, column.role, tree.id, runes))"
                  @mouseenter="hovered = { name: tree.name, image: tree.image, note: `${column.label} tree` }" @mouseleave="hovered = null">
            <img :src="imageUrl(tree.image)" :alt="tree.name">
          </button>
          <span v-if="!column.trees.length" class="note">Pick the primary tree first.</span>
        </div>
        <div v-for="(row, index) in column.rows" :key="index" class="row" :class="column.rowClass(index)">
          <button v-for="rune in row" :key="rune._id" type="button" class="rune" :class="{ on: isPicked(selection.refs, rune) }"
                  :title="rune.name" @click="emit('update', pickRune(selection, rune, runes))"
                  @mouseenter="hovered = { name: rune.name, image: rune.image, note: noteOf(rune), id: rune._id }" @mouseleave="hovered = null">
            <img :src="imageUrl(rune.image)" :alt="rune.name">
          </button>
        </div>
      </section>
      <aside class="detail">
        <div v-if="hovered" class="flex items-center gap-2">
          <img :src="imageUrl(hovered.image)" class="detail-icon" alt="">
          <div class="flex flex-col">
            <b>{{ hovered.name }}</b>
            <span class="note">{{ hovered.note }}</span>
          </div>
        </div>
        <TooltipText v-if="hovered?.id && tooltips?.[hovered.id]" :tooltip="tooltips[hovered.id]" />
        <span v-if="!hovered" class="note">Point at a rune to see it here.</span>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Tooltip } from './api'
import { type Image, type RuneEntry, type RuneTreeEntry, imageUrl } from './catalog'
import { KEYSTONE_ROW, type RuneSelection, SHARD_TREE_ID, type Tree, type TreeRole, isPicked, pickRune, pickTree, sortedTrees, treeRows } from './runes'
import TooltipText from './TooltipText.vue'

// `tooltips`: by the runes' `_id`, with the build's numbers; null while they load.
const props = defineProps<{ runes: RuneEntry[]; trees: Record<string, RuneTreeEntry>; selection: RuneSelection;
  tooltips: Record<string, Tooltip> | null }>()
const emit = defineEmits<{ update: [selection: RuneSelection]; clear: []; close: [] }>()

interface Shown { name: string; image: Image; note: string; id?: string }
const hovered = ref<Shown | null>(null)

const allTrees = computed(() => sortedTrees(props.trees))
const treeName = (id: number) => allTrees.value.find(tree => tree.id === id)?.name ?? ''
const rowsOf = (treeId: number | null) => treeId === null ? [] : treeRows(props.runes, treeId)

// The secondary tree has no keystone row, the stat shards have no tree to pick.
interface Column { role: TreeRole | null; label: string; trees: Tree[]; rows: RuneEntry[][]; rowClass: (row: number) => string }
const columns = computed<Column[]>(() => {
  const { primary, secondary } = props.selection.trees
  return [
    { role: 'primary', label: 'Primary', trees: allTrees.value, rows: rowsOf(primary),
      rowClass: row => row === KEYSTONE_ROW ? 'keystones' : '' },
    { role: 'secondary', label: 'Secondary', trees: primary === null ? [] : allTrees.value.filter(tree => tree.id !== primary),
      rows: rowsOf(secondary).slice(KEYSTONE_ROW + 1), rowClass: () => '' },
    { role: null, label: 'Stat shards', trees: [], rows: rowsOf(SHARD_TREE_ID), rowClass: () => 'shards' }
  ]
})

const SHARD_ROWS = ['Offense', 'Flex', 'Defense']
function noteOf(rune: RuneEntry) {
  if (rune.tree_id === SHARD_TREE_ID) return `Stat shard · ${SHARD_ROWS[rune.row] ?? `row ${rune.row + 1}`}`
  return `${treeName(rune.tree_id)} · ${rune.row === KEYSTONE_ROW ? 'Keystone' : `row ${rune.row}`}`
}
</script>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 8px; }
.body { display: flex; flex-wrap: wrap; gap: 18px; }
.column { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 150px; }
h5 { margin: 0; font-size: 11px; color: var(--muted); }
.trees { display: flex; gap: 4px; margin-bottom: 4px; }
.tree img { width: 30px; height: 30px; }
.tree, .rune { border-radius: 50%; border: 2px solid transparent; opacity: .45; }
.tree:hover, .rune:hover { opacity: .8; }
.tree.on, .rune.on { opacity: 1; border-color: var(--accent); }
.row { display: flex; gap: 6px; }
.rune img { width: 34px; height: 34px; border-radius: 50%; background: var(--panel2); }
.keystones .rune img { width: 46px; height: 46px; }
.shards .rune img { width: 24px; height: 24px; background: #111; }
.detail { flex: 1 1 240px; min-width: 200px; max-height: 420px; overflow-y: auto; display: flex; flex-direction: column;
  gap: 8px; padding-left: 12px; border-left: 1px solid var(--line); font-size: 13px; }
.detail-icon { width: 40px; height: 40px; border-radius: 50%; }
</style>
