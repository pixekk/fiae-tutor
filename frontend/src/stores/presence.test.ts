import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '@/api/client'
import { useChatStore } from './chat'
import { usePresenceStore } from './presence'

function setHidden(hidden: boolean): void {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(hidden)
  document.dispatchEvent(new Event('visibilitychange'))
}

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  setActivePinia(createPinia())
})

afterEach(() => {
  usePresenceStore().stop()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('presence', () => {
  it('meldet sich alle 30 Sekunden und behält bei einem Fehler den letzten Wert', async () => {
    const request = vi
      .spyOn(api, 'presence')
      .mockResolvedValueOnce({ online: 3, busy: 1 })
      .mockRejectedValue(new ApiError('network', 'offline'))
    const store = usePresenceStore()
    store.start()
    await vi.advanceTimersByTimeAsync(0)
    expect(store.count).toEqual({ online: 3, busy: 1 })

    await vi.advanceTimersByTimeAsync(30_000)
    expect(request).toHaveBeenCalledTimes(2)
    expect(store.count).toEqual({ online: 3, busy: 1 })
  })

  it('pausiert im Hintergrund und meldet sich bei der Rückkehr sofort', async () => {
    const request = vi.spyOn(api, 'presence').mockResolvedValue({ online: 1, busy: 0 })
    usePresenceStore().start()
    setHidden(true)
    await vi.advanceTimersByTimeAsync(120_000)
    expect(request).toHaveBeenCalledTimes(1)
    setHidden(false)
    expect(request).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(30_000)
    expect(request).toHaveBeenCalledTimes(3)
  })

  it('zählt die eigene Anfrage nicht als anderen Nutzer', async () => {
    const request = vi.spyOn(api, 'presence').mockResolvedValue({ online: 2, busy: 1 })
    const chat = useChatStore()
    const store = usePresenceStore()
    await store.refresh()
    expect(store.isOthersTurn).toBe(true)

    chat.activeId = 'eigene'
    await store.refresh()
    expect(store.isOthersTurn).toBe(false)

    request.mockResolvedValue({ online: 2, busy: 2 })
    await store.refresh()
    expect(store.isOthersTurn).toBe(true)
  })
})
