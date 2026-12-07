// 画面右下の通知(一定時間で消える)
import { onScopeDispose, ref } from 'vue'

export type Notice = { id: number; kind: 'success' | 'error'; text: string }
export const NOTICE_MS = 8000

export function useNotices() {
  const items = ref<Notice[]>([])
  const timers = new Set<ReturnType<typeof setTimeout>>()
  let nextId = 1

  function dismiss(id: number) {
    items.value = items.value.filter((n) => n.id !== id)
  }

  function push(kind: Notice['kind'], text: string) {
    const id = nextId++
    items.value = [...items.value, { id, kind, text }]
    const timer = setTimeout(() => { timers.delete(timer); dismiss(id) }, NOTICE_MS)
    timers.add(timer)
  }

  onScopeDispose(() => timers.forEach(clearTimeout))
  return { items, push, dismiss }
}
