<template>
  <div v-if="error" class="p-3 rounded border border-red-300 bg-red-50 text-red-800 text-sm">
    <p class="font-semibold">Not saved</p>
    <p class="whitespace-pre-wrap">{{ error }}</p>
  </div>
  <div v-else-if="warnings.length" class="p-3 rounded border border-amber-300 bg-amber-50 text-amber-900 text-sm">
    <p class="font-semibold">Saved with warnings</p>
    <ul class="list-disc pl-5">
      <li v-for="warning in warnings" :key="warning">{{ warning }}</li>
    </ul>
  </div>
  <p v-else-if="saved" class="text-sm text-green-700">Saved.</p>
  <p v-if="!error && copied.length" class="text-sm text-green-700">
    Also copied to the later unvalidated patches: {{ copied.join(' · ') }}
  </p>
</template>

<script setup>
defineProps({
  error: String,
  warnings: Array,
  copied: Array,
  saved: Boolean
})
</script>
