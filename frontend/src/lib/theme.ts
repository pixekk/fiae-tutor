import { ref, watchEffect } from 'vue'
import { readStored, writeStored } from './storage'

const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches

export const isDark = ref(readStored('theme', prefersDark ? 'dark' : 'light') === 'dark')

export function startTheme(): void {
  watchEffect(() => {
    document.documentElement.dataset.theme = isDark.value ? 'dark' : 'light'
  })
}

export function toggleTheme(): void {
  isDark.value = !isDark.value
  writeStored('theme', isDark.value ? 'dark' : 'light')
}
