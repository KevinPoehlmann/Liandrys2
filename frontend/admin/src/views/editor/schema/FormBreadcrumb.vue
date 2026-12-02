<template>
  <nav ref="bar" class="sticky top-0 z-10 bg-gray-100 pb-1 flex flex-wrap items-center gap-1 text-xs text-gray-600">
    <template v-for="(crumb, index) in crumbs" :key="index">
      <span v-if="index" class="text-gray-400">›</span>
      <button type="button" :title="crumb.label" class="max-w-[14rem] truncate hover:text-blue-600 hover:underline"
              @click="jump(crumb.block)">{{ crumb.label }}</button>
    </template>
  </nav>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

// Where the form column is scrolled to: every block marked `data-crumb` (a fieldset, a collapsible section, a list
// entry) that starts above the bar's bottom edge and reaches below it, outermost first. A click scrolls back to it.
const props = defineProps<{ scroller: HTMLElement | null, root: string }>()
const bar = ref<HTMLElement | null>(null)
const path = shallowRef<HTMLElement[]>([])
const crumbs = computed(() => [
  { label: props.root, block: null },
  ...path.value.map(block => ({ label: block.dataset.crumb ?? '', block })),
])

// One pixel of slack, so the block a click just scrolled to (top exactly on the line) still counts.
function update() {
  if (!props.scroller || !bar.value) return
  const line = bar.value.getBoundingClientRect().bottom + 1
  // Hidden blocks (other tabs, closed sections) have an empty rect at 0 and drop out. Document order = outermost first.
  path.value = [...props.scroller.querySelectorAll<HTMLElement>('[data-crumb]')].filter(block => {
    const rect = block.getBoundingClientRect()
    return rect.top <= line && rect.bottom > line
  })
}

let frame = 0
const schedule = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; update() }) }

function jump(block: HTMLElement | null) {
  const scroller = props.scroller
  if (!scroller || !bar.value) return
  scroller.scrollTop = block ? scroller.scrollTop + block.getBoundingClientRect().top - bar.value.getBoundingClientRect().bottom : 0
}

// `toggle` doesn't bubble, so it is caught on the way down: opening or closing a section moves what is at the line.
function listen(scroller: HTMLElement | null | undefined, on: boolean) {
  const method = on ? 'addEventListener' : 'removeEventListener'
  scroller?.[method]('scroll', schedule)
  scroller?.[method]('toggle', schedule, true)
}

watch(() => props.scroller, (scroller, old) => { listen(old, false); listen(scroller, true); schedule() }, { immediate: true })
watch(() => props.root, () => nextTick(schedule))
onBeforeUnmount(() => { listen(props.scroller, false); cancelAnimationFrame(frame) })
</script>
