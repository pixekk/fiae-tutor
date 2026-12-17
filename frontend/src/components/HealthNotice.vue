<script setup lang="ts">
import { X } from '@lucide/vue'
import { useHealthStore } from '@/stores/health'

const store = useHealthStore()
</script>

<template>
  <div role="status">
    <p
      v-if="store.isNoticeOpen"
      class="bg-red-soft text-red mb-3 flex items-center gap-2 rounded-[0.625rem] py-1 pr-1 pl-4 text-[0.95rem] leading-snug font-semibold"
    >
      <span class="flex-1">{{ store.problem }}</span>
      <button
        type="button"
        class="grid size-11 shrink-0 place-items-center"
        aria-label="Hinweis schließen"
        title="Hinweis schließen"
        @click="store.closeNotice"
      >
        <X class="size-4" />
      </button>
    </p>
  </div>
</template>
