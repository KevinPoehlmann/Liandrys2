<template>
  <div class="flex h-screen bg-gray-100 text-gray-900">
    <aside v-if="collapsed" class="w-10 bg-white border-r shadow-sm pt-4 flex justify-center">
      <button type="button" title="Show the menu" class="text-gray-500 hover:text-gray-900" @click="toggle">»</button>
    </aside>
    <aside v-else class="w-64 shrink-0 bg-white border-r shadow-sm p-4">
      <div class="flex items-start justify-between mb-6">
        <h1 class="text-2xl font-bold">Liandrys Admin</h1>
        <button type="button" title="Hide the menu" class="text-gray-500 hover:text-gray-900" @click="toggle">«</button>
      </div>
      <nav class="space-y-2">
        <router-link to="/" class="block px-2 py-1 rounded hover:bg-gray-100">Patch Loader</router-link>
        <router-link to="/data" class="block px-2 py-1 rounded hover:bg-gray-100">Data Overview</router-link>
        <router-link to="/migration" class="block px-2 py-1 rounded hover:bg-gray-100">Database Migration</router-link>
      </nav>
    </aside>

    <main class="flex-1 min-w-0 overflow-y-auto p-6">
      <slot />
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const KEY = 'admin.sidebarCollapsed'

// Only a convenience: without storage (private window) the menu simply starts open.
function stored(): boolean {
  try {
    return localStorage.getItem(KEY) === 'true'
  } catch {
    return false
  }
}

const collapsed = ref(stored())

function toggle() {
  collapsed.value = !collapsed.value
  try {
    localStorage.setItem(KEY, String(collapsed.value))
  } catch {
    // keeps working for this page view
  }
}
</script>
