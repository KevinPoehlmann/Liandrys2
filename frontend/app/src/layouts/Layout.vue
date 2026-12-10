<template>
  <div class="min-h-screen flex flex-col bg-white text-black dark:bg-gray-900 dark:text-gray-100 transition-colors duration-300">
    <TopBar :is-dark="isDark" @toggle-theme="toggleTheme" />
    <main class="flex-grow w-full px-4 py-6 pt-20">
      <div class="flex max-w-7xl mx-auto">
        <aside class="flex-none w-16 lg:w-32 xl:w-48"></aside>
        <div class="flex-1 min-w-0 px-4">
          <ErrorBar />
          <router-view />
        </div>
        <aside class="flex-none w-16 lg:w-32 xl:w-48"></aside>
      </div>
    </main>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import TopBar from './TopBar.vue'
import ErrorBar from './ErrorBar.vue'

const isDark = ref(false)

const toggleTheme = () => {
  const html = document.documentElement
  isDark.value = html.classList.toggle('dark')
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}

onMounted(() => {
  const stored = localStorage.getItem('theme')
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
  isDark.value = stored === 'dark' || (!stored && prefersDark)
  if (isDark.value) document.documentElement.classList.add('dark')
})
</script>
