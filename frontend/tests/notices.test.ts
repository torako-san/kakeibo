import { describe, expect, it } from 'vitest'
import { GONE_MESSAGE, conversionNote, deletedMessage, savedMessage } from '../src/lib/notices'

const saved = { id: 1, date: '2026-12-06', amount: 1234, category_id: 1, category_name: '食費', memo: '' }

describe('通知の文言(Streamlit 版と同じ)', () => {
  it('入力と保存した金額が見た目上ちがうときだけ、変換を知らせる', () => {
    expect(conversionNote('１２３４円', 1234)).toBe('(入力「１２３４円」→ ¥1,234 として保存)')
    expect(conversionNote('￥1,500', 1500)).toBe('(入力「￥1,500」→ ¥1,500 として保存)')
    expect(conversionNote(' 1234 ', 1234)).toBe('')
    expect(conversionNote('1234', 1234)).toBe('')
  })
  it('登録・更新', () => {
    expect(savedMessage('create', saved, '１２３４円')).toBe('12/06 食費 ¥1,234 を登録しました(入力「１２３４円」→ ¥1,234 として保存)')
    expect(savedMessage('update', saved, '1234')).toBe('12/06 食費 ¥1,234 に更新しました')
  })
  it('削除', () => {
    expect(deletedMessage(3, 3)).toBe('3件を削除しました')
    expect(deletedMessage(3, 2)).toBe('2件を削除しました(1件は既に削除されていました)')
  })
  it('既に削除されていた', () => {
    expect(GONE_MESSAGE).toBe('この明細は既に削除されています。編集内容は保存されませんでした。')
  })
})
