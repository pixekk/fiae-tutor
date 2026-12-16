import { describe, expect, it } from 'vitest'
import { formatStats } from './stats'

describe('formatStats', () => {
  it('rechnet Nanosekunden in Tokens pro Sekunde um und kürzt den Kontext', () => {
    const stats = { eval_count: 380, eval_duration: 9_000_000_000, prompt_eval_count: 3100 }
    expect(formatStats(stats)).toBe('42 Tokens/s · 380 Tokens · Kontext 3.1k')
  })

  it('zeigt kleine Kontexte ungekürzt', () => {
    const stats = { eval_count: 10, eval_duration: 1_000_000_000, prompt_eval_count: 950 }
    expect(formatStats(stats)).toBe('10 Tokens/s · 10 Tokens · Kontext 950')
  })
})
