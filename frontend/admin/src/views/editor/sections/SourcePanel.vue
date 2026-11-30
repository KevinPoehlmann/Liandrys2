<template>
  <div class="space-y-3 text-sm">
    <section v-if="tooltip">
      <h3 class="font-semibold mb-1">Tooltip</h3>
      <TooltipText :text="tooltip" :from="from" class="bg-white border rounded p-2" />
    </section>

    <section v-if="changes.length">
      <h3 class="font-semibold mb-1">Changes this patch</h3>
      <ul class="list-disc pl-5 bg-amber-50 border border-amber-300 rounded p-2 space-y-1">
        <li v-for="(change, index) in changes" :key="index">
          {{ change.text }}
          <span class="text-xs text-gray-500">({{ change.source }}{{ change.hotfix ? ', hotfix' : '' }})</span>
          <ul v-if="change.details?.length" class="list-[circle] pl-5">
            <li v-for="detail in change.details" :key="detail">{{ detail }}</li>
          </ul>
        </li>
      </ul>
    </section>

    <p v-if="failure" class="text-red-600">Could not load the raw data: {{ failure }}</p>
    <section v-for="key in rawKeys" :key="key">
      <h3 class="font-semibold mb-1">Raw data: {{ key }}</h3>
      <p v-if="!raw" class="text-gray-500">Loading…</p>
      <p v-else-if="!raw[key]" class="text-gray-500">None loaded.</p>
      <div v-else class="space-y-1">
        <div v-if="raw[key].texts.length" class="bg-white border rounded p-2 space-y-2">
          <div v-for="text in raw[key].texts" :key="text.label">
            <h4 class="text-xs font-semibold uppercase text-gray-500">{{ text.label }}</h4>
            <p class="whitespace-pre-wrap">{{ text.text }}</p>
          </div>
        </div>
        <details v-for="template in raw[key].wiki" :key="template.title" class="border rounded bg-white">
          <summary class="px-2 py-1 cursor-pointer">Wiki: {{ template.title }}</summary>
          <pre class="px-2 pb-2 text-xs whitespace-pre-wrap break-words">{{ template.text }}</pre>
        </details>
        <details v-if="hasEntries(raw[key].wiki_data)" class="border rounded bg-white">
          <summary class="px-2 py-1 cursor-pointer">Wiki data module</summary>
          <pre class="px-2 pb-2 text-xs whitespace-pre-wrap break-words">{{ pretty(raw[key].wiki_data) }}</pre>
        </details>
        <details v-if="hasEntries(raw[key].record)" class="border rounded bg-white">
          <summary class="px-2 py-1 cursor-pointer">CommunityDragon record</summary>
          <pre class="px-2 pb-2 text-xs whitespace-pre-wrap break-words">{{ pretty(raw[key].record) }}</pre>
        </details>
      </div>
    </section>
    <p v-if="!tooltip && !changes.length && !rawKeys.length" class="text-gray-500">No texts or raw data here.</p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { RawSource } from '@/utils/editorTypes'
import { isObject } from '@/utils/schema'
import type { JsonObject } from '@/utils/schema'
import TooltipText from '../schema/TooltipText.vue'

interface Change { source: string, text: string, details?: string[], hotfix?: string | null }

// `from` is the tab's container slot, whose values the tooltip's placeholders read first.
const props = defineProps<{ texts: JsonObject | null, from: string | null, raw: Record<string, RawSource> | null,
  rawKeys: string[], failure: string | null }>()

const tooltip = computed(() => typeof props.texts?.tooltip === 'string' ? props.texts.tooltip : '')
const changes = computed(() => Array.isArray(props.texts?.changes) ? props.texts.changes as unknown as Change[] : [])
const hasEntries = (value: JsonObject | undefined) => isObject(value) && Object.keys(value).length > 0
const pretty = (value: JsonObject) => JSON.stringify(value, null, 2)
</script>
