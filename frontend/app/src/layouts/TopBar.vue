<template>
  <header class="sticky top-0 z-50 bg-white dark:bg-gray-800 shadow transition-colors duration-300">
    <div class="px-6 xl:px-[100px] py-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
      
      <!-- Left: Navigation -->
      <nav class="space-x-6">
        <RouterLink
          to="/"
          class="text-gray-600 dark:text-gray-300 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors duration-200"
        >
          Combo
        </RouterLink>
        <RouterLink
          to="/about"
          class="text-gray-600 dark:text-gray-300 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors duration-200"
        >
          About
        </RouterLink>
      </nav>

      <!-- Center: Logo and Title -->
      <div class="xl:absolute xl:left-1/2 xl:-translate-x-1/2 flex items-center space-x-3">
        <img :src="icon" alt="Liandrys Icon" class="h-10 w-10 rounded-full" />
        <h1 class="text-2xl font-bold text-gray-800 dark:text-white">Liandrys2</h1>
      </div>

      <!-- Right: the open page's own controls (teleported in) and the theme toggle -->
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div id="header-controls" />
        <button
          @click="toggleTheme"
          class="text-sm px-3 py-1 rounded bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-100 hover:bg-gray-300 dark:hover:bg-gray-600 transition"
        >
          {{ isDark ? '🌞 Light' : '🌙 Dark' }}
        </button>
      </div>
    </div>
  </header>
</template>

<script setup>
import { RouterLink } from 'vue-router'
import icon from '@/assets/Liandrys.png'

const props = defineProps({
  isDark: Boolean
})

const emit = defineEmits(['toggle-theme'])

const toggleTheme = () => emit('toggle-theme')
</script>
