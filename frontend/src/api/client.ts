import type {
  ChatRequest,
  ExamGrade,
  ExamRequest,
  ExamTask,
  FilterOptions,
  GradeRequest,
  Health,
  IngestStatus,
  PresenceCount,
  Session,
  SourceDetail,
  StreamEvent,
} from './types'

const MAX_ERROR_LENGTH = 2000

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly retryAfter: number | null = null,
  ) {
    super(message)
  }
}

export function toApiError(error: unknown): ApiError {
  return error instanceof ApiError
    ? error
    : new ApiError('error', 'Etwas ist schiefgelaufen. Lade die Seite neu.')
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, redirect: 'manual' })
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError('network', 'Keine Verbindung zum Server. Prüfe deine Internetverbindung.')
  }
  if (response.type === 'opaqueredirect') {
    throw new ApiError('unauthorized', 'Deine Anmeldung ist abgelaufen. Lade die Seite neu.')
  }
  if (!response.ok) throw await readError(response)
  return response
}

async function readError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null)
  if (typeof body?.message === 'string') {
    return new ApiError(body.code, body.message, body.retry_after ?? null)
  }
  if (response.status === 422) return new ApiError('invalid', 'Die Eingabe ist zu lang oder leer.')
  return new ApiError('error', `Der Server antwortet nicht richtig (Status ${response.status}).`)
}

function post(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  return send(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
}

export async function* parseEvents(
  stream: ReadableStream<Uint8Array<ArrayBuffer>>,
): AsyncGenerator<StreamEvent> {
  const reader = stream.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) return
      buffer += value
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop() ?? ''
      for (const block of blocks) {
        if (block.startsWith('data: ')) yield JSON.parse(block.slice(6)).event
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}

async function* streamPost(
  path: string,
  body: unknown,
  signal: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const response = await post(path, body, signal)
  for await (const event of parseEvents(response.body!)) {
    if (event.type === 'error') {
      throw new ApiError(event.code, event.message, event.retry_after ?? null)
    }
    yield event
    if (event.type === 'done') return
  }
  throw new ApiError('interrupted', 'Die Antwort wurde unterbrochen. Versuche es noch einmal.')
}

export const api = {
  session: async (signal?: AbortSignal): Promise<Session> =>
    (await send('/session', { signal })).json(),
  filters: async (): Promise<FilterOptions> => (await send('/filters')).json(),
  presence: async (): Promise<PresenceCount> => (await send('/presence')).json(),
  health: async (): Promise<Health> => (await send('/health')).json(),
  source: async (id: string): Promise<SourceDetail> => (await send(`/sources/${id}`)).json(),
  chat: (body: ChatRequest, signal: AbortSignal) => streamPost('/chat', body, signal),
  repairDiagram: async (code: string, error: string, signal: AbortSignal): Promise<string> => {
    const body = { code, error: error.slice(0, MAX_ERROR_LENGTH) }
    let repaired = ''
    for await (const event of streamPost('/diagram/repair', body, signal)) {
      if (event.type === 'token') repaired += event.text
    }
    return repaired
  },
  nextTask: async (body: ExamRequest): Promise<ExamTask> => (await post('/exam/next', body)).json(),
  gradeAnswer: async (body: GradeRequest): Promise<ExamGrade> =>
    (await post('/exam/grade', body)).json(),
  ingestStatus: async (): Promise<IngestStatus> => (await send('/ingest')).json(),
}
