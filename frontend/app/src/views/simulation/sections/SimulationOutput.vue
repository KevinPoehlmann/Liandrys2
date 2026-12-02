<template>
  <div class="p-4 border rounded bg-gray-100 dark:bg-gray-800 w-full">
    <ErrorMessage v-if="error" :error="error" :closable="false" class="mb-4" />
    <h2 class="text-lg font-semibold mb-2 text-gray-900 dark:text-gray-100">Combo</h2>

    <div class="flex gap-1 flex-wrap items-center mb-4 min-h-[2.5rem]">
      <div
        v-for="(action, index) in combo"
        :key="index"
        class="w-10 h-10 rounded overflow-hidden relative cursor-pointer border-2"
        :class="action.actor === 'blue' ? 'border-blue-500' : 'border-red-500'"
        @click="remove(index)"
      >
        <img :src="getIcon(action)" class="w-full h-full object-cover" />
        <span class="absolute top-0 left-0 text-[10px] bg-black bg-opacity-70 text-white px-1 rounded-tl">
          {{ action.action_type.toUpperCase() }}
        </span>
      </div>
    </div>

    <div class="text-m text-gray-800 dark:text-gray-100">
      <p><strong>Damage:</strong> {{ (totalDamage.toFixed()) }} HP</p>
      <p><strong>Time:</strong> {{ (timeSeconds.toFixed(2)) }} seconds</p>
      <p><strong>DPS:</strong> {{ (totalDamage / (timeSeconds || 1)).toFixed() }}</p>
      <p v-for="marker in deathMarkers" :key="marker.label">
        <strong>{{ marker.label }}:</strong> {{ marker.seconds.toFixed(2) }} seconds
      </p>
      <div class="flex items-center gap-2 mt-2">
        <span>Chart until {{ visibleUntil.toFixed(1) }} s of {{ timeSeconds.toFixed(1) }} s</span>
        <button
          class="px-2 py-1 rounded border text-sm disabled:opacity-50"
          :disabled="visibleUntil >= timeSeconds"
          @click="extraSeconds += WINDOW_STEP_SECONDS"
        >+{{ WINDOW_STEP_SECONDS }} s</button>
        <button
          class="px-2 py-1 rounded border text-sm disabled:opacity-50"
          :disabled="visibleUntil >= timeSeconds"
          @click="extraSeconds = Infinity"
        >All</button>
      </div>
      <div class="w-full border rounded p-4 mt-2 border-blue-800 dark:border-blue-900">
        <div class="flex justify-between">
          <h3 class="text-lg font-semibold text-blue-800 dark:text-blue-100">
            {{blueConfig?.champion?.name || 'Blue Side'}}
          </h3>
          <ToggleButtons
          v-model="blueChartType"
          :options="['Damage', 'Tank', 'Heal']"
          />
          <ToggleButtons
          v-model="blueChartMode"
          :options="['subtype', 'source', 'total']"
          />
        </div>
        <Chart
          :tickRate="tickRate"
          :flatList="flattenedEffects"
          :mode="blueChartMode"
          actor="blue"
          :type_="blueChartType"
          :maxSeconds="visibleUntil"
          :markers="deathMarkers"
        />
      </div>
      <div class="border rounded p-4 mt-2 border-red-800 dark:border-red-900">
        <div class="flex justify-between">
          <h3 class="text-lg font-semibold text-red-800 dark:text-red-100">
            {{redConfig?.champion?.name || 'Red Side'}}
          </h3>
          <ToggleButtons
          v-model="redChartType"
          :options="['Damage', 'Tank', 'Heal']"
          />
          <ToggleButtons
          v-model="redChartMode"
          :options="['subtype', 'source', 'total']"
          />
        </div>
        <Chart
          :tickRate="tickRate"
          :flatList="flattenedEffects"
          :mode="redChartMode"
          actor="red"
          :type_="redChartType"
          :maxSeconds="visibleUntil"
          :markers="deathMarkers"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, computed } from 'vue'
import NoIcon from '@/assets/NoChampion.png'
import autoAttack from '@/assets/autoattack.png'
import Chart from './Chart.vue'
import ToggleButtons from './ToggleButtons.vue'
import ErrorMessage from '@/layouts/ErrorMessage.vue'

const props = defineProps({
  blueConfig: Object,
  redConfig: Object,
  combo: Array,
  damage: Number,
  ticks: Number,
  tickRate: Number,
  lastActionTick: Number,
  deaths: Object,
  effectList: Array,
  error: Object
})

const blueChartType = ref("Damage")
const blueChartMode = ref("subtype")

const redChartType = ref("Tank")
const redChartMode = ref("subtype")


const totalDamage = computed(() => {
  return typeof props.damage === 'number' ? props.damage : 0
})


const timeSeconds = computed(() => {
  if (typeof props.ticks === 'number' && typeof props.tickRate === 'number' && props.tickRate > 0) {
    return props.ticks / props.tickRate
  }
  return 0
})



// The chart first shows 10 s after the last action; the simulation itself runs until every effect has ended.
const WINDOW_STEP_SECONDS = 10
const extraSeconds = ref(0)

const toSeconds = (tick) => (props.tickRate > 0 ? tick / props.tickRate : 0)

const visibleUntil = computed(() => {
  const until = toSeconds(props.lastActionTick ?? 0) + WINDOW_STEP_SECONDS + extraSeconds.value
  return Math.min(until, Math.max(timeSeconds.value, WINDOW_STEP_SECONDS))
})

const deathMarkers = computed(() => Object.entries(props.deaths ?? {}).map(([actor, tick]) => ({
  label: `${actor === 'blue' ? props.blueConfig?.champion?.name ?? 'Blue' : props.redConfig?.champion?.name ?? 'Red'} dies`,
  seconds: toSeconds(tick),
})))

watch(() => props.effectList, () => { extraSeconds.value = 0 })


const emit = defineEmits(['remove'])

const remove = (index) => {
  emit('remove', index)
}

const getIcon = (action) => {
  const actor = action.actor === "blue" ? props.blueConfig : props.redConfig
  const upper = action.action_type.toUpperCase()

  if (upper === 'BA') return autoAttack
  if (['Q', 'W', 'E', 'R'].includes(upper)) {
    const spell = actor.champion?.[upper.toLowerCase()]
    return spell?.image ? `images/${spell.image.group}/${spell.image.full}` : NoIcon
  }
  if (upper.startsWith('S')) {
    const i = parseInt(upper[1]) - 1
    const spell = actor.summonerspells?.[i]
    return spell?.image ? `images/${spell.image.group}/${spell.image.full}` : NoIcon
  }
  if (upper.startsWith('I')) {
    const i = parseInt(upper[1]) - 1
    const item = actor.items?.[i]
    return item?.image ? `images/${item.image.group}/${item.image.full}` : NoIcon
  }
  return NoIcon
}


const flattenedEffects = computed(() => {
  const effects = []
  for (const frame of props.effectList ?? []) {
    const tick = frame.tick
    for (const effect of frame.result ?? []) {
      effects.push({ ...effect, tick })
    }
  }
  return effects
})


</script>

<style scoped>
</style>
