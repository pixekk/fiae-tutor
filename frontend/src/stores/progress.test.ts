import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { hasEnoughData, rate, successRate, weakestFirst } from '@/lib/progress'
import ProgressView from '@/views/ProgressView.vue'
import { useProgressStore } from './progress'
import { useSessionStore } from './session'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

function topic(correct: number, partial: number, wrong: number, lastPracticed = 0) {
  return { correct, partial, wrong, lastPracticed }
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
})

describe('progress', () => {
  it('ordnet Prozentwerte ein', () => {
    expect([100, 80, 79, 40, 39, 0].map(rate)).toEqual([
      'correct',
      'correct',
      'partial',
      'partial',
      'wrong',
      'wrong',
    ])
  })

  it('berechnet die Quote nur aus richtigen Antworten', () => {
    expect(successRate(topic(1, 2, 1))).toBe(0.25)
    expect(successRate(topic(0, 1, 0))).toBe(0)
    expect(hasEnoughData(topic(1, 1, 0))).toBe(false)
    expect(hasEnoughData(topic(1, 1, 1))).toBe(true)
  })

  it('sortiert nach Quote, bei Gleichstand nach der ältesten Übung', () => {
    const progress = {
      sql: topic(3, 0, 1, 1),
      oop: topic(1, 0, 1, 9),
      uml: topic(2, 0, 2, 5),
      web: topic(0, 1, 0, 9),
    }
    expect(weakestFirst(progress)).toEqual(['web', 'uml', 'oop', 'sql'])
    expect(weakestFirst({})).toEqual([])
  })

  it('trennt den Lernstand nach Nutzern', () => {
    const store = useProgressStore()
    store.record(['sql'], 90)
    useSessionStore().session = { email: 'ben@example.com', is_admin: false }
    expect(store.progress).toEqual({})
    useSessionStore().session = { email: 'anna@example.com', is_admin: false }
    expect(store.progress.sql).toMatchObject({ correct: 1 })
  })

  it('markiert Themen mit weniger als drei Versuchen', () => {
    const store = useProgressStore()
    for (const percent of [90, 50, 10]) store.record(['sql'], percent)
    store.record(['netzwerk'], 100)
    const [sql, network] = mount(ProgressView).findAll('li')
    expect(sql!.text()).toContain('33 % richtig')
    expect(sql!.text()).toContain('3 Versuche')
    expect(network!.text()).toContain('zu wenig Daten')
    expect(network!.text()).toContain('1 Versuch ')
  })
})
