import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, toApiError } from '@/api/client'
import type { Health } from '@/api/types'

const INTERVAL_ONLINE = 60_000
const INTERVAL_OFFLINE = 10_000

export const useHealthStore = defineStore('health', () => {
  const health = ref<Health | null>(null)
  const serverError = ref<string | null>(null)
  let timer: number | undefined

  const isOnline = computed(() => serverError.value === null && health.value?.ok === true)

  const problem = computed(() => {
    if (serverError.value) return serverError.value
    if (!health.value) return null
    if (!health.value.qdrant.ok) return health.value.qdrant.message
    return health.value.ollama.ok ? null : health.value.ollama.message
  })

  async function check(): Promise<void> {
    window.clearTimeout(timer)
    try {
      health.value = await api.health()
      serverError.value = null
    } catch (error) {
      serverError.value = toApiError(error).message
    }
    timer = window.setTimeout(check, isOnline.value ? INTERVAL_ONLINE : INTERVAL_OFFLINE)
  }

  return { health, isOnline, problem, check }
})
