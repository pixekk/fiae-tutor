import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { useFlashcardStore } from '@/stores/flashcards'
import FlashcardsView from './FlashcardsView.vue'

beforeEach(() => {
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
})

describe('FlashcardsView', () => {
  it('zeigt erst die Frage, blättert und löscht', async () => {
    const store = useFlashcardStore()
    store.add({ id: '1', question: 'Frage eins', answer: 'Antwort eins', sources: [] })
    store.add({ id: '2', question: 'Frage zwei', answer: 'Antwort zwei', sources: [] })
    const view = mount(FlashcardsView)
    const click = (text: string) =>
      view
        .findAll('button')
        .find((button) => (button.attributes('aria-label') ?? button.text()).includes(text))!
        .trigger('click')

    expect(view.text()).toContain('Frage eins')
    expect(view.text()).not.toContain('Antwort eins')
    await click('Antwort zeigen')
    expect(view.text()).toContain('Antwort eins')

    await click('Nächste Karte')
    expect(view.text()).toContain('Frage zwei')
    expect(view.text()).not.toContain('Antwort zwei')
    await click('Löschen')
    expect(view.text()).toContain('1 von 1')
    await click('Löschen')
    expect(view.text()).toContain('Noch keine Lernkarten')
  })
})
