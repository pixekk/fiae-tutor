import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '@/api/client'
import type { StreamEvent } from '@/api/types'
import { useChatStore } from '@/stores/chat'
import { useHealthStore } from '@/stores/health'
import ChatComposer from './ChatComposer.vue'

const HINT = 'Vor dir läuft noch eine andere Anfrage'
const filters = { part: null, year: null, beruf: null }

beforeEach(() => {
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
})

afterEach(() => vi.restoreAllMocks())

function answerStepwise() {
  const steps: ((event: StreamEvent) => void)[] = []
  vi.spyOn(api, 'chat').mockImplementation(async function* () {
    while (true) yield await new Promise<StreamEvent>((resolve) => steps.push(resolve))
  })
  return async (event: StreamEvent) => {
    steps.shift()!(event)
    await flushPromises()
  }
}

describe('ChatComposer', () => {
  it('hält die eigene Anfrage nicht für eine fremde', async () => {
    vi.spyOn(api, 'presence').mockResolvedValue({ online: 1, busy: 1 })
    answerStepwise()
    vi.spyOn(api, 'health').mockResolvedValue({
      ok: true,
      status: 'ready',
      model: 'igel',
      ollama: { ok: true, message: '' },
      qdrant: { ok: true, message: '' },
    })
    await useHealthStore().check()
    const view = mount(ChatComposer, {
      props: { onAsk: (question: string) => void useChatStore().ask(question, filters) },
    })
    await view.get('textarea').setValue('Frage')
    await view.get('form').trigger('submit')
    await flushPromises()
    expect(useChatStore().isStreaming).toBe(true)
    expect(view.text()).not.toContain(HINT)
  })

  it('zeigt den Hinweis nur, solange die Frage wirklich wartet', async () => {
    const send = answerStepwise()
    const view = mount(ChatComposer)
    void useChatStore().ask('Frage', filters)
    await flushPromises()
    await send({ type: 'queue', position: 1 })
    expect(view.text()).toContain(HINT)
    await send({ type: 'queue', position: 0 })
    expect(view.text()).not.toContain(HINT)
  })
})
