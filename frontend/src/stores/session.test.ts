import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '@/api/client'
import { useSessionStore } from './session'

const known = { email: 'test@example.com', is_admin: true }

beforeEach(() => {
  vi.useFakeTimers()
  sessionStorage.clear()
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('session', () => {
  it('behält den letzten Wert bei einem Fehler und versucht es nach 5 Sekunden erneut', async () => {
    sessionStorage.setItem('session', JSON.stringify(known))
    const request = vi
      .spyOn(api, 'session')
      .mockRejectedValueOnce(new ApiError('network', 'offline'))
      .mockResolvedValue({ email: 'neu@example.com', is_admin: false })
    const store = useSessionStore()
    await store.ensureLoaded()
    expect(store.session).toEqual(known)

    await vi.advanceTimersByTimeAsync(4999)
    expect(request).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(store.session.email).toBe('neu@example.com')
    expect(JSON.parse(sessionStorage.getItem('session')!).email).toBe('neu@example.com')
  })
})
