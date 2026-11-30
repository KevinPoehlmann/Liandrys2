<template>
  <div :class="['flex items-start gap-2 rounded', marked && 'bg-amber-50 ring-1 ring-amber-400 px-1']"
       :title="marked ? `Stored: ${formatValue(original)}` : undefined">
    <div v-if="isNone" class="flex-1 text-sm text-gray-500">
      none
      <button v-if="!locked" type="button" class="ml-2 text-blue-600 hover:underline" @click="update(fresh())">
        + set
      </button>
    </div>
    <div v-else class="flex-1 min-w-0">
      <component :is="control" :schema="schema" :model-value="modelValue" :original="original" :read-only="locked"
                 @update:model-value="update" />
    </div>
    <button v-if="clearable" type="button" title="Set to none" class="text-xs text-red-600 mt-1"
            @click="update(null)">✕</button>
    <button v-if="marked && !locked" type="button" title="Undo: back to the stored value"
            class="text-xs text-amber-700 mt-1" @click="revert">↺</button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { clone, formatValue, isEqual } from '@/utils/diff'
import { defaultFor, kindOf, resolve } from '@/utils/schema'
import type { Json, Kind, SchemaNode } from '@/utils/schema'
import { useRoot } from './context'
import SchemaChoice from './SchemaChoice.vue'
import SchemaDict from './SchemaDict.vue'
import SchemaList from './SchemaList.vue'
import SchemaObject from './SchemaObject.vue'
import SchemaScalar from './SchemaScalar.vue'
import SchemaUnion from './SchemaUnion.vue'

// One value of any kind: handles `nullable`, `readOnly` and the change mark, then hands the value to the control
// for its kind. `original` is the stored value, undefined inside an entry that isn't stored yet.
const props = defineProps<{ node: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const CONTROLS: Partial<Record<Kind, unknown>> = {
  union: SchemaUnion, choice: SchemaChoice, object: SchemaObject, list: SchemaList, dict: SchemaDict,
}

const schema = computed(() => resolve(props.node, root))
const kind = computed(() => kindOf(schema.value))
const locked = computed(() => Boolean(props.readOnly || schema.value.readOnly))
const control = computed(() => CONTROLS[kind.value] ?? SchemaScalar)
// A nullable enum gets an empty option in its select instead of the set/clear buttons.
const ownNone = computed(() => Boolean(schema.value.nullable) && kind.value !== 'enum')
const isNone = computed(() => ownNone.value && props.modelValue === null)
const clearable = computed(() => ownNone.value && !locked.value)
// Single values are marked here; blocks (objects, lists, ...) get a ChangeMark in their heading instead, so a
// changed amount doesn't color every box around it.
const isLeaf = computed(() => !(kind.value in CONTROLS))
const marked = computed(() => isLeaf.value && props.original !== undefined && !isEqual(props.original, props.modelValue))

const fresh = () => defaultFor({ ...schema.value, nullable: false, default: undefined }, root)
const update = (value: Json) => emit('update:modelValue', value)
const revert = () => { if (props.original !== undefined) update(clone(props.original)) }
</script>
