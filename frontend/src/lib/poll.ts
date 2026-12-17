export function pollWhileVisible(task: () => Promise<void>, interval: number) {
  let timer: number | undefined

  function run(): void {
    window.clearInterval(timer)
    if (document.hidden) return
    void task()
    timer = window.setInterval(task, interval)
  }

  function start(): void {
    document.addEventListener('visibilitychange', run)
    run()
  }

  function stop(): void {
    document.removeEventListener('visibilitychange', run)
    window.clearInterval(timer)
  }

  return { start, stop }
}
