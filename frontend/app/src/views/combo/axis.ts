import { type InjectionKey, type Ref, computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { computeScale, xToTick, zoomAround } from './scale'

// The time axis the timeline and the chart share: zoom, scroll, and the moments both draw as lines.

export function createAxis(endTick: Ref<number>) {
  const zoom = ref<number | null>(null)
  const scrollLeft = ref(0)
  const viewport = ref(800)
  const hoverTick = ref<number | null>(null)  // the crosshair
  const previewTick = ref<number | null>(null)  // "start at an event": the hovered entry's moment
  const scale = computed(() => computeScale(endTick.value, viewport.value, zoom.value))

  function scrollTo(left: number) {
    scrollLeft.value = Math.min(Math.max(0, left), Math.max(0, scale.value.width - scale.value.viewport))
  }

  function zoomAt(factor: number, anchorX: number) {
    const next = zoomAround(scale.value, factor, anchorX, scrollLeft.value)
    zoom.value = next.zoom
    scrollTo(next.scrollLeft)
  }

  function fit() {
    zoom.value = scale.value.fit
    scrollLeft.value = 0
  }

  return { zoom, scrollLeft, viewport, hoverTick, previewTick, scale, scrollTo, zoomAt, fit }
}

export type Axis = ReturnType<typeof createAxis>
export const AXIS: InjectionKey<Axis> = Symbol('axis')

/** A scrolled element on the axis (the timeline, the chart): follows its scroll, zooms with the wheel, sets the crosshair. */
export function useAxisScroller(axis: Axis, scroller: Ref<HTMLElement | null>) {
  // The wheel zooms around the cursor; a sideways swipe (trackpad, shift + wheel) still scrolls.
  function onWheel(event: WheelEvent) {
    if (Math.abs(event.deltaX) >= Math.abs(event.deltaY) || event.shiftKey) return
    event.preventDefault()
    axis.zoomAt(Math.exp(-event.deltaY * 0.0015), event.clientX - scroller.value!.getBoundingClientRect().left)
  }

  function onScroll() {
    if (scroller.value) axis.scrollLeft.value = scroller.value.scrollLeft
  }

  function onHover(event: MouseEvent) {
    const left = scroller.value!.getBoundingClientRect().left
    axis.hoverTick.value = xToTick(axis.scale.value, event.clientX - left + axis.scrollLeft.value)
  }

  const onLeave = () => (axis.hoverTick.value = null)

  // The axis owns the scroll position, so every scroller follows the one that moved.
  watch([axis.scrollLeft, () => axis.scale.value.width], async () => {
    await nextTick()
    if (scroller.value && Math.abs(scroller.value.scrollLeft - axis.scrollLeft.value) > 0.5) {
      scroller.value.scrollLeft = axis.scrollLeft.value
    }
  })

  const resize = new ResizeObserver(entries => { axis.viewport.value = entries[0].contentRect.width })
  onMounted(() => resize.observe(scroller.value!))
  onBeforeUnmount(() => resize.disconnect())

  return { onWheel, onScroll, onHover, onLeave }
}
