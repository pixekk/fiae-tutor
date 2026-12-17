import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '@/api/client'
import type { Health } from '@/api/types'
import HealthNotice from '@/components/HealthNotice.vue'
import ModelStatus from '@/components/ModelStatus.vue'
import { useHealthStore } from './health'

function health(status: Health['status']): Health {
  const ok = status !== 'offline'
  return {
    ok,
    status,
    model: 'igel',
    ollama: { ok, message: '' },
    qdrant: { ok: true, message: '' },
  }
}

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})

afterEach(() => {
  useHealthStore().stop()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('health', () => {
  it('prüft alle 30 Sekunden und pausiert im Hintergrund', async () => {
    const request = vi.spyOn(api, 'health').mockResolvedValue(health('ready'))
    useHealthStore().start()
    await vi.advanceTimersByTimeAsync(30_000)
    expect(request).toHaveBeenCalledTimes(2)

    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(120_000)
    expect(request).toHaveBeenCalledTimes(2)
  })

  it('zeigt den Hinweis bei jedem Wechsel auf Rot genau einmal', async () => {
    const request = vi.spyOn(api, 'health').mockResolvedValue(health('offline'))
    const store = useHealthStore()
    const notice = mount(HealthNotice)
    await store.check()
    expect(notice.text()).toContain(
      'Das Modell ist gerade nicht erreichbar, bitte später versuchen',
    )
    await notice.get('button').trigger('click')
    await store.check()
    expect(notice.text()).toBe('')

    request.mockResolvedValue(health('ready'))
    await store.check()
    request.mockResolvedValue(health('offline'))
    await store.check()
    expect(store.isNoticeOpen).toBe(true)
  })

  it.each([
    ['ready', 'bg-green', 'Modell bereit'],
    ['slow', 'bg-yellow', 'langsam'],
    ['waiting', 'bg-yellow', 'ausgelastet'],
    ['offline', 'bg-red', 'Modell offline'],
  ] as const)('zeigt %s in der Ampel', async (status, color, label) => {
    vi.spyOn(api, 'health').mockResolvedValue(health(status))
    await useHealthStore().check()
    const light = mount(ModelStatus)
    expect(light.find(`.${color}`).exists()).toBe(true)
    expect(light.attributes('title')).toContain(label)
  })

  it('gilt auch ohne Verbindung zum Server als offline', async () => {
    vi.spyOn(api, 'health').mockRejectedValue(new ApiError('network', 'Keine Verbindung'))
    const store = useHealthStore()
    await store.check()
    expect([store.status, store.isOnline, store.problem]).toEqual([
      'offline',
      false,
      'Keine Verbindung',
    ])
  })
})
