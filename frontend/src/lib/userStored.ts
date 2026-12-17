import { ref, watch, type Ref } from 'vue'
import { useSessionStore } from '@/stores/session'
import { readStored, userStorageKey, writeStored } from './storage'

export function useUserStored<T>(name: string, createEmpty: () => T) {
  const session = useSessionStore()

  function load(): T {
    if (!session.userKey) return createEmpty()
    return readStored(userStorageKey(name, session.userKey), createEmpty())
  }

  const value = ref(load()) as Ref<T>
  watch(
    () => session.userKey,
    () => (value.value = load()),
    { flush: 'sync' },
  )

  function update(change: (current: T) => T): void {
    if (!session.userKey) return
    const changed = change(load())
    writeStored(userStorageKey(name, session.userKey), changed)
    value.value = changed
  }

  return { value, update }
}
