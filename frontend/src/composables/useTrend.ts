// 月別推移(6か月 / 12か月 / 全期間)
import type { Ref } from 'vue'
import { api } from '../api/client'
import type { TrendRange } from '../api/types'
import { useAsyncData } from './useAsyncData'

export const TREND_RANGES: readonly { value: TrendRange; label: string }[] = [
  { value: '6', label: '6か月' },
  { value: '12', label: '12か月' },
  { value: 'all', label: '全期間' },
]

export function useTrend(range: Ref<TrendRange>) {
  return useAsyncData(range, (r, signal) => api.trend(r, signal))
}
