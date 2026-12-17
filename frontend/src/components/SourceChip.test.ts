import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '@/api/client'
import { createSource } from '@/test/fixtures'
import SourceChip from './SourceChip.vue'

afterEach(() => vi.restoreAllMocks())

describe('SourceChip', () => {
  it('zeigt Prüfung und Stelle und öffnet das Original auf der richtigen Seite', () => {
    const card = mount(SourceChip, { props: { source: createSource() } })
    expect(card.text()).toContain('FIAE · AP2 · Sommer 2031')
    expect(card.text()).toContain('Aufgabe 3 · Seite 2')
    const link = card.get('a')
    expect(link.attributes('href')).toBe(
      '/api/documents/fiae/ap2/2031-sommer/aufgaben%20igel.pdf#page=2',
    )
    expect(link.attributes('target')).toBe('_blank')
  })

  it('öffnet Dateien ohne Seite am Anfang', () => {
    const source = createSource({ file: 'skript.docx', page: null })
    const link = mount(SourceChip, { props: { source } }).get('a')
    expect(link.attributes('href')).toBe('/api/documents/skript.docx')
  })

  it('meldet ein fehlendes Original, auch wenn es erst später verschwindet', async () => {
    const source = createSource({ has_original: false })
    expect(mount(SourceChip, { props: { source } }).text()).toContain('Original nicht verfügbar')

    vi.spyOn(api, 'source').mockResolvedValue({ ...source, title: '', text: 'Igel' })
    const card = mount(SourceChip, { props: { source: createSource() } })
    expect(card.text()).toContain('Original öffnen')
    await card.get('button').trigger('click')
    await flushPromises()
    expect(card.text()).toContain('Original nicht verfügbar')
  })
})
