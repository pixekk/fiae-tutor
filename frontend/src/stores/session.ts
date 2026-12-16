import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { SearchFilters, Session } from '@/api/types'

export const useSessionStore = defineStore('session', () => {
  const session = ref<Session>({ email: null, is_admin: false, parts: [], years: [], berufe: [] })
  const filters = ref<SearchFilters>({ part: null, year: null, beruf: null })
  let pending: Promise<void> | null = null

  async function load(): Promise<void> {
    session.value = await api.session()
  }

  function ensureLoaded(): Promise<void> {
    pending ??= load().catch(() => {
      pending = null
    })
    return pending
  }

  return { session, filters, load, ensureLoaded }
})
