<template>
  <span class="source">
    <img v-if="icon" :src="icon" :alt="title">
    <template v-if="text">{{ text }}</template>
  </span>
</template>

<script setup lang="ts">
defineProps<{ icon: string | null; text: string; title: string; letter?: string }>()
</script>

<style scoped>
.source { display: inline-flex; align-items: center; gap: 4px; }
.source img { width: 20px; height: 20px; border-radius: 4px; }
</style>
