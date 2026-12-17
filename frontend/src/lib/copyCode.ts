const FEEDBACK_DURATION = 2000

export async function copyCode(event: MouseEvent): Promise<void> {
  const button = (event.target as HTMLElement).closest<HTMLElement>('[data-copy]')
  if (!button) return
  const code = button.parentElement!.querySelector('code')!.textContent
  try {
    await navigator.clipboard.writeText(code)
    button.textContent = 'Kopiert'
  } catch {
    button.textContent = 'Kopieren nicht möglich'
  }
  window.setTimeout(() => (button.textContent = 'Kopieren'), FEEDBACK_DURATION)
}
