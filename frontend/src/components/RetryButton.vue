<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'

const props = defineProps<{ retryAt?: number }>()
defineEmits<{ retry: [] }>()

const now = ref(Date.now())
const timer = window.setInterval(() => (now.value = Date.now()), 1000)
const seconds = computed(() => Math.max(0, Math.ceil(((props.retryAt ?? 0) - now.value) / 1000)))

onUnmounted(() => window.clearInterval(timer))
</script>

<template>
  <button type="button" class="btn btn-plain" :disabled="seconds > 0" @click="$emit('retry')">
    Nochmal versuchen<template v-if="seconds"> (in {{ seconds }} s)</template>
  </button>
</template>
