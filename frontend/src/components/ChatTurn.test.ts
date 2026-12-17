import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { Turn } from '@/stores/chat'
import ChatTurn from './ChatTurn.vue'

const turn: Turn = { id: 'a', question: 'Frage', answer: '', sources: [], error: null }

function show(changes: Partial<Turn>, isActive = true) {
  return mount(ChatTurn, { props: { turn: { ...turn, ...changes }, isActive, isSelected: true } })
}

describe('ChatTurn', () => {
  it('zeigt im Modus „Gründlich“ den aktuellen Schritt', () => {
    const view = show({ step: 'sources' })
    expect(view.text()).toContain('Teilfragen')
    expect(view.text()).toContain('Antwort prüfen')
    expect(view.get('[aria-current="step"]').text()).toBe('2. Quellen sammeln')
  })

  it('nennt nach der Prüfung die belegten Aussagen', () => {
    const view = show({ answer: 'Antwort', check: { supported: 3, total: 4 } }, false)
    expect(view.text()).toContain('Geprüft: 3 von 4 Aussagen belegt')
    expect(show({ answer: 'Antwort', check: null }, false).text()).not.toContain('Geprüft')
  })
})
