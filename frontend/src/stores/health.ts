import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api, toApiError } from '@/api/client'
import type { Health } from '@/api/types'
import { pollWhileVisible } from '@/lib/poll'

const INTERVAL = 30_000
const MODEL_UNREACHABLE = 'Das Modell ist gerade nicht erreichbar, bitte später versuchen.'

export const useHealthStore = defineStore('health', () => {
  const health = ref<Health | null>(null)
  const serverError = ref<string | null>(null)
  const isNoticeOpen = ref(false)

  const status = computed(() => (serverError.value ? 'offline' : health.value?.status))
  const isOnline = computed(() => status.value !== undefined && status.value !== 'offline')

  const problem = computed(() => {
    if (serverError.value) return serverError.value
    if (health.value?.ollama.ok === false) return MODEL_UNREACHABLE
    return health.value?.qdrant.ok === false ? health.value.qdrant.message : null
  })

  watch(status, (current) => (isNoticeOpen.value = current === 'offline'), { flush: 'sync' })

  function closeNotice(): void {
    isNoticeOpen.value = false
  }

  async function check(): Promise<void> {
    try {
      health.value = await api.health()
      serverError.value = null
    } catch (error) {
      serverError.value = toApiError(error).message
    }
  }

  return {
    status,
    isOnline,
    problem,
    isNoticeOpen,
    closeNotice,
    check,
    ...pollWhileVisible(check, INTERVAL),
  }
})
