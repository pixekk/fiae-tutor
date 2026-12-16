import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import php from 'highlight.js/lib/languages/php'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import MarkdownIt from 'markdown-it'

const languages = {
  bash,
  csharp,
  css,
  java,
  javascript,
  json,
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

markdown.disable('image')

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

export function renderMarkdown(text: string, sourceCount = 0): string {
  return markdown.render(text, { sourceCount })
}
