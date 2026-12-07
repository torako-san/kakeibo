// 全件の件数(CSV の「全件」の表示用)
import { ref } from 'vue'
import { api } from '../api/client'
import { useAsyncData } from './useAsyncData'

export function useExpenseCount() {
  const version = ref(0)
  const state = useAsyncData(version, async (_v, signal) => (await api.expenses({ limit: 1, offset: 0 }, signal)).total_count)
  return { count: state.data, reload: () => { version.value++ } }
}
