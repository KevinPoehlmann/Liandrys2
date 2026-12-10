import { type InjectionKey, type Ref, computed, ref } from 'vue'
import { computeScale, zoomAround } from './scale'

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
