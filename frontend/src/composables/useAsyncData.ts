// 非同期の読み込みを「読み込み中・エラー・完了」の状態で持つ。
// 依存する値(月・期間)が変わったら読み直し、前の読み込みは中断する
import { type Ref, type WatchSource, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { type ApiError, asApiError, isAbortError } from '../api/errors'

export type AsyncStatus = 'loading' | 'error' | 'ready'

export type AsyncData<T> = {
  status: Ref<AsyncStatus>
  data: Ref<T | null>
  error: Ref<ApiError | null>
  reload: () => void
}

export function useAsyncData<T, S>(source: WatchSource<S>, load: (value: S, signal: AbortSignal) => Promise<T>): AsyncData<T> {
  const status = ref<AsyncStatus>('loading')
  const data = shallowRef<T | null>(null)
  const error = shallowRef<ApiError | null>(null)
  let controller: AbortController | null = null
  let current: S

  async function run(value: S) {
    current = value
    controller?.abort()
    const mine = new AbortController()
    controller = mine
    status.value = 'loading'
    error.value = null
    try {
      const result = await load(value, mine.signal)
      if (mine.signal.aborted) return
      data.value = result
      status.value = 'ready'
    } catch (e) {
      if (mine.signal.aborted || isAbortError(e)) return
      data.value = null
      error.value = asApiError(e)
      status.value = 'error'
    }
  }

  watch(source, (value) => { void run(value) }, { immediate: true })
  onScopeDispose(() => controller?.abort())

  return { status, data, error, reload: () => { void run(current) } }
}
