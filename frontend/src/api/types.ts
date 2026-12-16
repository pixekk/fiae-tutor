import type { components } from './schema'

type Schemas = components['schemas']

export type Source = Schemas['Source']
export type SourceDetail = Schemas['SourceDetail']
export type SearchFilters = Schemas['SearchFilters']
export type ChatRequest = Schemas['ChatRequest']
export type QuizRequest = Schemas['QuizRequest']
export type QuizTask = Schemas['QuizTask']
export type ChatStats = Schemas['ChatStats']
export type FilterOptions = Schemas['FilterOptions']
export type Session = Schemas['Session']
export type Health = Schemas['Health']
export type IngestStatus = Schemas['IngestStatus']
export type StreamEvent = Schemas['StreamEvent']['event']
export type SolutionEvent = Schemas['SolutionEvent']
