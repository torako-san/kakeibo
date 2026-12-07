import { describe, expect, it } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { useAsyncData } from '../src/composables/useAsyncData'

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((r) => { resolve = r })
  return { promise, resolve }
}

describe('useAsyncData', () => {
  it('古い応答が、新しい結果を上書きしない(最後のリクエストの結果だけを使う)', async () => {
    const pending = new Map<string, ReturnType<typeof deferred<string>>>()
    const key = ref('a')
    const scope = effectScope()
    // 中断(signal)を無視して遅れて返るサーバーを想定する
    const state = scope.run(() => useAsyncData(key, (k) => {
      const d = deferred<string>()
      pending.set(k, d)
      return d.promise
    }))!
    key.value = 'b'
    await nextTick()
    pending.get('b')!.resolve('B')
    await Promise.resolve(); await Promise.resolve()
    expect(state.data.value).toBe('B')
    pending.get('a')!.resolve('A') // 古い応答が後から届く
    await Promise.resolve(); await Promise.resolve()
    expect(state.data.value).toBe('B')
    expect(state.status.value).toBe('ready')
    scope.stop()
  })
  it('前のリクエストは中断する', async () => {
    const signals: AbortSignal[] = []
    const key = ref(1)
    const scope = effectScope()
    scope.run(() => useAsyncData(key, (_k, signal) => { signals.push(signal); return new Promise(() => {}) }))
    key.value = 2
    await nextTick()
    expect(signals.map((s) => s.aborted)).toEqual([true, false])
    scope.stop()
    expect(signals[1]!.aborted).toBe(true)
  })
})
