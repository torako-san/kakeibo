import { describe, expect, it } from 'vitest'
import { nextTick, reactive } from 'vue'
import { mount } from '@vue/test-utils'
import BudgetDialog from '../src/components/BudgetDialog.vue'

describe('BudgetDialog のフォーカス', () => {
  it('設定を読み込み終えたら、全体予算の欄にフォーカスを移す', async () => {
    const draft = reactive({ total: '', categories: { 1: '' } as Record<number, string> })
    const w = mount(BudgetDialog, {
      attachTo: document.body,
      props: { open: true, status: 'loading', loadError: '', draft, categories: [{ id: 1, name: '食費' }], saving: false, fieldErrors: {}, formError: '' },
    })
    await w.setProps({ status: 'ready' })
    await nextTick()
    expect(document.activeElement).toBe(w.get('input[name="total"]').element)
    w.unmount()
  })
})
