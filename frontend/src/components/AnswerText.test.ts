import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AnswerText from './AnswerText.vue'

enableAutoUnmount(afterEach)

function show(code: string, isComplete = true) {
  const text = `Davor\n\n\`\`\`mermaid\n${code}\n\`\`\`\n\nDanach [1]`
  return mount(AnswerText, { props: { text, isComplete, sourceCount: 1 }, attachTo: document.body })
}

async function svgOf(view: ReturnType<typeof show>): Promise<string> {
  await vi.waitFor(() => expect(view.find('img').exists()).toBe(true), 10_000)
  return decodeURIComponent(view.get('img').attributes('src')!)
}

describe('AnswerText', () => {
  it('zeigt Mermaid als Diagramm und schaltet auf Text um', async () => {
    const view = show('flowchart TD\n  A["Igel"] --> B["Laub"]')
    const svg = await svgOf(view)
    expect(svg).toMatch(/^data:image\/svg\+xml,<svg/)
    expect(svg).toContain('Igel')
    expect(svg).not.toContain('foreignObject')

    const block = view.get('[data-diagram]')
    expect(block.attributes('data-view')).toBe('diagram')
    await view.get('[data-show=text]').trigger('click')
    expect(block.attributes('data-view')).toBe('text')
    expect(view.get('[data-show=text]').attributes('aria-pressed')).toBe('true')
  }, 20_000)

  it('öffnet das Diagramm per Klick groß und schließt es wieder', async () => {
    HTMLDialogElement.prototype.showModal = vi.fn(function (this: HTMLDialogElement) {
      this.open = true
    })
    HTMLDialogElement.prototype.close = vi.fn(function (this: HTMLDialogElement) {
      this.open = false
      this.dispatchEvent(new Event('close'))
    })
    const view = show('flowchart TD\n  A["Igel"] --> B["Laub"]')
    await svgOf(view)
    const preview = view.get('.diagram img')
    await preview.trigger('click')
    const dialog = view.get('dialog')
    expect((dialog.element as HTMLDialogElement).open).toBe(true)
    expect(dialog.get('img').attributes('src')).toBe(preview.attributes('src'))
    expect(Number(dialog.get('img').attributes('width'))).toBeGreaterThan(
      Number(preview.attributes('width')),
    )

    await dialog.get('img').trigger('click')
    expect(view.find('dialog').exists()).toBe(true)
    await dialog.trigger('click')
    expect(view.find('dialog').exists()).toBe(false)

    await preview.trigger('click')
    await view.get('[aria-label="Schließen"]').trigger('click')
    expect(view.find('dialog').exists()).toBe(false)
  }, 20_000)

  it('lässt kaputte Syntax als Text stehen', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const view = show('flowchart TD\n  A[[[ --> ???')
    await new Promise((resolve) => setTimeout(resolve, 500))
    expect(view.find('img').exists()).toBe(false)
    expect(view.get('[data-diagram]').attributes('data-view')).toBeUndefined()
    expect(view.get('code').text()).toContain('A[[[ --> ???')
    expect(view.text()).toContain('Danach')
    expect(document.body.textContent).not.toContain('Syntax error')
    error.mockRestore()
  })

  it('führt Skripte in Beschriftungen nicht aus', async () => {
    const run = vi.fn()
    vi.stubGlobal('run', run)
    const view = show(
      'flowchart TD\n  A["<script>run()</script><img src=x onerror=run()>Igel"] --> B["Laub"]\n  click A run',
    )
    const svg = await svgOf(view)
    const parsed = new DOMParser().parseFromString(
      svg.slice('data:image/svg+xml,'.length),
      'image/svg+xml',
    )
    expect(parsed.querySelector('script, img, foreignObject, [onerror], [onclick]')).toBeNull()
    expect(view.element.querySelector('script')).toBeNull()
    expect(run).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  }, 20_000)

  it('zeichnet erst, wenn die Antwort fertig ist', async () => {
    const view = show('flowchart TD\n  A["Igel"]', false)
    await new Promise((resolve) => setTimeout(resolve, 200))
    expect(view.find('img').exists()).toBe(false)
    await view.setProps({ isComplete: true })
    await svgOf(view)
  }, 20_000)
})
