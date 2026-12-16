<script setup lang="ts">
import { onMounted } from 'vue'
import AppHeader from './components/AppHeader.vue'
import { useHealthStore } from './stores/health'
import { useSessionStore } from './stores/session'

const health = useHealthStore()
const session = useSessionStore()

onMounted(() => {
  void health.check()
  void session.ensureLoaded()
  void session.loadOptions()
})
</script>

<template>
  <div class="flex min-h-dvh flex-col">
    <AppHeader />
    <RouterView />
  </div>
</template>
