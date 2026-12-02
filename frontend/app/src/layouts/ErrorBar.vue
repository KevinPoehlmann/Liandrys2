<template>
  <div v-if="shownErrors.length" class="max-w-7xl mx-auto mb-4 space-y-2">
    <ErrorMessage
      v-for="error in shownErrors"
      :key="error.key"
      :error="error"
      @close="clearError(error.key)"
    />
  </div>
</template>

<script setup lang="ts">
import ErrorMessage from './ErrorMessage.vue'
import { clearError, shownErrors } from '@/utils/errors'
</script>
