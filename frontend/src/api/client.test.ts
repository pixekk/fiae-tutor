import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, parseEvents } from './client'

function streamOf(...parts: string[]): ReadableStream<Uint8Array<ArrayBuffer>> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const part of parts) controller.enqueue(encoder.encode(part))
      controller.close()
    },
  })
}

async function collect<T>(events: AsyncIterable<T>): Promise<T[]> {
  const result: T[] = []
  for await (const event of events) result.push(event)
  return result
}

function chat() {
  const filters = { part: null, year: null }
  const body = { question: 'x', history: [], filters, thorough: false }
  return collect(api.chat(body, new AbortController().signal))
}

afterEach(() => vi.unstubAllGlobals())

describe('parseEvents', () => {
  it('setzt zerteilte Ereignisse zusammen und überspringt Kommentare', async () => {
    const stream = streamOf(
      ': verbunden\n\nda',
      'ta: {"event":{"type":"token","text":"Hal',
      'lo"}}\n\ndata: {"event":{"type":"done"}}\n',
      '\n',
    )
    expect(await collect(parseEvents(stream))).toEqual([
      { type: 'token', text: 'Hallo' },
      { type: 'done' },
    ])
  })
})

describe('api', () => {
  it('macht aus einem Fehlerereignis einen ApiError', async () => {
    const body = streamOf(
      'data: {"event":{"type":"error","code":"ollama_offline","message":"Offline"}}\n\n',
    )
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body)))
    await expect(chat()).rejects.toMatchObject({ code: 'ollama_offline', message: 'Offline' })
  })

  it('reicht die Statistik im letzten Ereignis durch', async () => {
    const stats = { eval_count: 2, eval_duration: 1, prompt_eval_count: 3 }
    const done = { type: 'done', stats }
    const body = streamOf(`data: ${JSON.stringify({ event: done })}\n\n`)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body)))
    expect(await chat()).toEqual([done])
  })

  it('erkennt eine abgerissene Antwort', async () => {
    const body = streamOf('data: {"event":{"type":"token","text":"Hal"}}\n\n')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body)))
    await expect(chat()).rejects.toMatchObject({ code: 'interrupted' })
  })

  it('übernimmt die Meldung des Servers', async () => {
    const response = Response.json(
      { code: 'rate_limited', message: 'Zu viele', retry_after: 7 },
      { status: 429 },
    )
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
    await expect(chat()).rejects.toEqual(new ApiError('rate_limited', 'Zu viele', 7))
  })

  it('erkennt eine abgelaufene Anmeldung an der Umleitung', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ type: 'opaqueredirect' }))
    await expect(api.session()).rejects.toMatchObject({ code: 'unauthorized' })
  })

  it('erklärt einen nicht erreichbaren Server', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.health()).rejects.toMatchObject({ code: 'network' })
  })
})
