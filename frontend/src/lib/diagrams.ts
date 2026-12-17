import type { Mermaid } from 'mermaid'

let library: Promise<Mermaid> | undefined
let renderCount = 0

function loadLibrary(): Promise<Mermaid> {
  library ??= import('mermaid').then((module) => module.default)
  return library
}

const DIAGRAM_BLOCK = /^```mermaid[^\n]*\n([\s\S]*?)^```/gm

async function findSyntaxError(code: string): Promise<string | null> {
  const mermaid = await loadLibrary()
  try {
    await mermaid.parse(code)
    return null
  } catch (error) {
    return error instanceof Error ? error.message : String(error)
  }
}

/** Lässt ungültige Diagramme je einmal korrigieren. Bleibt eins kaputt, steht es später als Text da. */
export async function repairDiagrams(
  text: string,
  repair: (code: string, error: string) => Promise<string>,
): Promise<string> {
  let repaired = text
  for (const [block, code] of text.matchAll(DIAGRAM_BLOCK)) {
    const error = await findSyntaxError(code!)
    if (!error) continue
    const fixed = (await repair(code!, error)).trim()
    if (await findSyntaxError(fixed)) continue
    repaired = repaired.replace(block, () => `\`\`\`mermaid\n${fixed}\n\`\`\``)
  }
  return repaired
}

async function drawImage(source: string, isDark: boolean): Promise<HTMLButtonElement> {
  const mermaid = await loadLibrary()
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    imageLabels: false,
    suppressErrorRendering: true,
    theme: isDark ? 'dark' : 'default',
    fontFamily: 'Arial, sans-serif',
  })
  const { svg, width, height } = await mermaid.render(`diagram-${++renderCount}`, source)
  const image = document.createElement('img')
  image.alt = 'Diagramm, die Textfassung zeigt der Knopf „Text“'
  image.width = Math.ceil(width)
  image.height = Math.ceil(height)
  image.src = `data:image/svg+xml,${encodeURIComponent(svg)}`
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'diagram'
  button.title = 'Diagramm vergrößern'
  button.append(image)
  return button
}

export async function renderDiagrams(container: HTMLElement, isDark: boolean): Promise<void> {
  for (const block of container.querySelectorAll<HTMLElement>('[data-diagram]')) {
    try {
      const image = await drawImage(block.querySelector('code')!.textContent, isDark)
      block.querySelector('.diagram')?.remove()
      block.append(image)
      if (!block.dataset.view) showDiagram(block, true)
    } catch {
      block.querySelector('.diagram')?.remove()
      delete block.dataset.view
    }
  }
}

function showDiagram(block: HTMLElement, isDiagram: boolean): void {
  block.dataset.view = isDiagram ? 'diagram' : 'text'
  for (const button of block.querySelectorAll<HTMLElement>('[data-show]')) {
    const isActive = button.dataset.show === block.dataset.view
    button.setAttribute('aria-pressed', String(isActive))
  }
}

export function switchDiagramView(event: MouseEvent): void {
  const button = (event.target as HTMLElement).closest<HTMLElement>('[data-show]')
  if (!button) return
  showDiagram(button.closest<HTMLElement>('[data-diagram]')!, button.dataset.show === 'diagram')
}
