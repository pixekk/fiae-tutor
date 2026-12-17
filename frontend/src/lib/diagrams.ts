import type { Mermaid } from 'mermaid'

let library: Promise<Mermaid> | undefined
let renderCount = 0

function loadLibrary(): Promise<Mermaid> {
  library ??= import('mermaid').then((module) => module.default)
  return library
}

async function drawImage(source: string, isDark: boolean): Promise<HTMLImageElement> {
  const mermaid = await loadLibrary()
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    imageLabels: false,
    suppressErrorRendering: true,
    theme: isDark ? 'dark' : 'default',
    fontFamily: 'Arial, sans-serif',
  })
  const { svg, width } = await mermaid.render(`diagram-${++renderCount}`, source)
  const image = document.createElement('img')
  image.className = 'diagram'
  image.alt = 'Diagramm, die Textfassung zeigt der Knopf „Text“'
  image.width = Math.ceil(width)
  image.src = `data:image/svg+xml,${encodeURIComponent(svg)}`
  return image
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
