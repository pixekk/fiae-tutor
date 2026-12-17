import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import kotlin from 'highlight.js/lib/languages/kotlin'
import php from 'highlight.js/lib/languages/php'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import MarkdownIt from 'markdown-it'

const COPY_BUTTON = '<button type="button" class="copy-button" data-copy>Kopieren</button>'
const VIEW_BUTTONS =
  '<div class="view-buttons" role="group" aria-label="Ansicht"><button type="button" data-show="diagram">Diagramm</button><button type="button" data-show="text">Text</button></div>'

const languages = {
  bash,
  csharp,
  css,
  java,
  javascript,
  json,
  kotlin,
  php,
  python,
  sql,
  typescript,
  xml,
}
for (const [name, language] of Object.entries(languages)) hljs.registerLanguage(name, language)

const markdown = new MarkdownIt({
  html: false,
  linkify: false,
  highlight: (code, language) =>
    hljs.getLanguage(language) ? hljs.highlight(code, { language }).value : '',
})

// Adressen aus Dokumenten oder vom Modell könnten Daten nach außen tragen. Es gibt deshalb keine Bilder und Links.
markdown.disable(['image', 'link', 'autolink', 'reference'])

markdown.inline.ruler.before('link', 'citation', (state, silent) => {
  const match = /^\[(\d{1,2})\]/.exec(state.src.slice(state.pos))
  const number = Number(match?.[1])
  if (!match || number < 1 || number > Number(state.env.sourceCount)) return false
  if (!silent) state.push('citation', '', 0).content = String(number)
  state.pos += match[0].length
  return true
})

markdown.renderer.rules.citation = (tokens, index) => {
  const number = tokens[index]!.content
  return `<button type="button" class="citation" data-source="${number}" aria-label="Quelle ${number} anzeigen">${number}</button>`
}

for (const name of ['fence', 'code_block'] as const) {
  const render = markdown.renderer.rules[name]!
  markdown.renderer.rules[name] = (...args) =>
    `<div class="code-block">${COPY_BUTTON}${render(...args)}</div>`
}

const renderFence = markdown.renderer.rules.fence!
markdown.renderer.rules.fence = (tokens, index, ...rest) => {
  if (tokens[index]!.info.trim().toLowerCase() !== 'mermaid') {
    return renderFence(tokens, index, ...rest)
  }
  const code = markdown.utils.escapeHtml(tokens[index]!.content)
  return `<div class="code-block" data-diagram>${COPY_BUTTON}${VIEW_BUTTONS}<pre><code>${code}</code></pre></div>`
}

// Das Modell schreibt Quellen oft direkt hinter das Ende eines Codeblocks. Markdown erkennt das Ende
// dann nicht und zeigt den Rest der Antwort als Code an.
const CITATION_AFTER_FENCE = /^([ \t]*)(```|~~~)[ \t]*((?:\[\d{1,2}\][ \t.,]*)+)$/gm

export function renderMarkdown(text: string, sourceCount = 0): string {
  const repaired = text.replace(CITATION_AFTER_FENCE, '$1$2\n\n$1$3')
  return markdown.render(repaired, { sourceCount })
}
