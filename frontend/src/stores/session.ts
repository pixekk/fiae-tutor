import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { FilterOptions, SearchFilters, Session } from '@/api/types'

const RETRY_DELAY = 5000

export const useSessionStore = defineStore('session', () => {
  const session = ref<Session>({ email: null, is_admin: false })
  const options = ref<FilterOptions>({ parts: [], years: [], berufe: [] })
  const filters = ref<SearchFilters>({ part: null, year: null, beruf: null })
  let pending: Promise<void> | null = null

  async function load(): Promise<void> {
    session.value = await api.session()
  }

  function ensureLoaded(): Promise<void> {
    pending ??= load().catch(() => {
      pending = null
      window.setTimeout(ensureLoaded, RETRY_DELAY)
    })
    return pending
  }

  async function loadOptions(): Promise<void> {
    try {
      options.value = await api.filters()
    } catch {
      window.setTimeout(loadOptions, RETRY_DELAY)
    }
  }

  return { session, options, filters, ensureLoaded, loadOptions }
})
