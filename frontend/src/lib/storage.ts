export function readStored<T>(key: string, fallback: T, storage: Storage = localStorage): T {
  const raw = storage.getItem(key)
  if (!raw) return fallback
  try {
    return JSON.parse(raw)
  } catch {
    return fallback
  }
}

export function writeStored(key: string, value: unknown, storage: Storage = localStorage): void {
  storage.setItem(key, JSON.stringify(value))
}

export function userStorageKey(name: string, userKey: string): string {
  return `${name}:${userKey}`
}
