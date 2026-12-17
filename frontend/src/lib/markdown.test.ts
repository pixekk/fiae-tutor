import { describe, expect, it } from 'vitest'
import { renderMarkdown } from './markdown'

describe('renderMarkdown', () => {
  it('macht nur vorhandene Quellennummern klickbar', () => {
    const html = renderMarkdown('Stimmt [1][2], aber nicht [3].', 2)
    expect(html.match(/data-source="\d"/g)).toEqual(['data-source="1"', 'data-source="2"'])
    expect(html).toContain('[3]')
  })

  it('lässt Array-Zugriffe im Code in Ruhe', () => {
    expect(renderMarkdown('`liste[1]`', 2)).not.toContain('data-source')
  })

  it('gibt HTML, Bilder und Skript-Links nicht aktiv aus', () => {
    const html = renderMarkdown(
      '<img src=x onerror=alert(1)> ![x](https://example.com/x.png) [y](javascript:alert(1)) [z](https://example.com) <https://example.com>\n\n[r]\n\n[r]: https://example.com',
    )
    const container = document.createElement('div')
    container.innerHTML = html
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('a')).toBeNull()
  })

  it('beendet einen Codeblock auch mit Quelle direkt hinter dem Ende', () => {
    const html = renderMarkdown('```kotlin\nclass Beet\n``` [1][2]\n\n**Weiter**', 2)
    expect(html).toContain('<strong>Weiter</strong>')
    expect(html.match(/data-source/g)).toHaveLength(2)
    expect(html).toContain('hljs-keyword')
  })

  it('gibt jedem Codeblock einen Knopf zum Kopieren', () => {
    const html = renderMarkdown('```\neins\n```\n\n`zwei`\n\n```sql\nSELECT 1;\n```')
    expect(html.match(/data-copy/g)).toHaveLength(2)
  })

  it('hebt Code hervor', () => {
    expect(renderMarkdown('```sql\nSELECT 1;\n```')).toContain('hljs-keyword')
  })
})
