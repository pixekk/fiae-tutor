import type { AnswerCheck, ChatStats, Source, Step } from '@/api/types'
import { readStored, userStorageKey, writeStored } from './storage'

const MAX_CHATS = 20
const MAX_MESSAGES = 50
const MAX_TURNS = MAX_MESSAGES / 2
const TITLE_LENGTH = 60

export interface Turn {
  id: string
  question: string
  answer: string
  sources: Source[]
  error: string | null
  retryAt?: number
  stats?: ChatStats | null
  thorough?: boolean
  step?: Step
  position?: number
  check?: AnswerCheck | null
}

export interface Chat {
  id: string
  updatedAt: number
  turns: Turn[]
}

export function createId(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
}

export function newChat(): Chat {
  return { id: createId(), updatedAt: Date.now(), turns: [] }
}

export function chatTitle(chat: Chat): string {
  const question = chat.turns[0]?.question ?? 'Neuer Chat'
  return question.length > TITLE_LENGTH ? `${question.slice(0, TITLE_LENGTH).trimEnd()}…` : question
}

export function loadChats(userKey: string): Chat[] {
  return readStored<Chat[]>(userStorageKey('chats', userKey), [])
}

export function storeChat(userKey: string, chat: Chat): void {
  const turns = chat.turns
    .filter((turn) => turn.answer)
    .slice(-MAX_TURNS)
    .map(({ id, question, answer, sources }) => ({ id, question, answer, sources, error: null }))
  if (!turns.length) return
  const others = loadChats(userKey).filter(({ id }) => id !== chat.id)
  const newestFirst = [{ ...chat, turns }, ...others].sort((a, b) => b.updatedAt - a.updatedAt)
  writeWithinQuota(userStorageKey('chats', userKey), newestFirst.slice(0, MAX_CHATS))
}

function writeWithinQuota(key: string, chats: Chat[]): void {
  try {
    writeStored(key, chats)
  } catch (error) {
    if (chats.length <= 1) throw error
    writeWithinQuota(key, chats.slice(0, -1))
  }
}

export function deleteStoredChat(userKey: string, chatId: string): void {
  const remaining = loadChats(userKey).filter(({ id }) => id !== chatId)
  writeStored(userStorageKey('chats', userKey), remaining)
}
