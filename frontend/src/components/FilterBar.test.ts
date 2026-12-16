import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { useSessionStore } from '@/stores/session'
import FilterBar from './FilterBar.vue'

beforeEach(() => setActivePinia(createPinia()))

describe('FilterBar', () => {
  it('sucht standardmäßig in allen Berufen und schränkt erst auf Auswahl ein', async () => {
    const store = useSessionStore()
    store.session.berufe = ['fiae', 'fisi']
    const select = mount(FilterBar).get<HTMLSelectElement>('select[aria-label="Beruf"]')
    expect(select.element.selectedOptions[0]?.text).toBe('Alle Berufe')
    expect(store.filters.beruf).toBeNull()

    await select.setValue('fisi')
    expect(store.filters.beruf).toBe('fisi')
  })

  it('bleibt ohne Auswahlmöglichkeiten ausgeblendet', () => {
    expect(mount(FilterBar).find('select').exists()).toBe(false)
  })
})
