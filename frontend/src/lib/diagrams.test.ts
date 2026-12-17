import { describe, expect, it, vi } from 'vitest'
import { repairDiagrams } from './diagrams'

const VALID = 'classDiagram\n  class Igel {\n    -String name\n    +Igel(name)\n  }'
const BROKEN = 'flowchart TD\n  A[[[ --> ???'

function answer(...codes: string[]): string {
  return `Davor\n\n${codes.map((code) => `\`\`\`mermaid\n${code}\n\`\`\``).join('\n\n')}\n[1]`
}

describe('repairDiagrams', () => {
  it('fragt bei gültigen Diagrammen und anderem Code nicht nach', async () => {
    const repair = vi.fn()
    const text = `${answer(VALID)}\n\n\`\`\`sql\nSELECT ???\n\`\`\``
    expect(await repairDiagrams(text, repair)).toBe(text)
    expect(repair).not.toHaveBeenCalled()
  }, 20_000)

  it('ersetzt nur das kaputte Diagramm durch die Korrektur', async () => {
    const fixed = 'flowchart TD\n  A["Igel $&"] --> B["Laub"]'
    const repair = vi.fn().mockResolvedValue(`${fixed}\n`)
    expect(await repairDiagrams(answer(VALID, BROKEN), repair)).toBe(answer(VALID, fixed))
    expect(repair).toHaveBeenCalledExactlyOnceWith(`${BROKEN}\n`, expect.stringMatching(/\S/))
  }, 20_000)

  it('behält nach einer misslungenen Korrektur den ursprünglichen Text', async () => {
    const repair = vi.fn().mockResolvedValue('flowchart TD\n  B((( -->')
    expect(await repairDiagrams(answer(BROKEN), repair)).toBe(answer(BROKEN))
    expect(repair).toHaveBeenCalledOnce()
  }, 20_000)
})
