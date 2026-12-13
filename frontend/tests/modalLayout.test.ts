// ダイアログの中身が、高さの限られた画面で縮んでつぶれないことの確認(CSS のルール)。
// レイアウトは jsdom では計算されないため、ルールの有無を確かめる。実際の見え方はブラウザで確認する
// (docs/manual-test.md「幅390pxでCSVプレビューが読める」)。
import { describe, expect, it } from 'vitest'
import css from '../src/styles/app.css?raw'

/** selector に完全一致するルールの宣言部分をすべて返す。 */
function declarations(selector: string): string[] {
  const out: string[] = []
  for (const [, head = '', body = ''] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selectors = head.replace(/\/\*[\s\S]*?\*\//g, '').split(',').map((s) => s.trim())
    if (selectors.includes(selector)) out.push(body)
  }
  return out
}

describe('ダイアログの中身のレイアウト', () => {
  it('app.css を実際の内容で読めている(空だと、下のテストが意味を持たない)', () => {
    expect(css.length).toBeGreaterThan(1000)
    expect(declarations('.modal').length).toBeGreaterThan(0)
  })

  it('.modal-body の子要素は縮まない(本体がスクロールする)', () => {
    expect(declarations('.modal-body > *').some((d) => /flex-shrink:\s*0\b/.test(d))).toBe(true)
  })

  it('本体は高さの上限を持ち、はみ出した分はスクロールする', () => {
    const body = declarations('.modal-body').join(';')
    expect(body).toMatch(/max-height:/)
    expect(body).toMatch(/overflow-y:\s*auto/)
  })

  it('縮まないルールは、ダイアログの中だけに限る(全体の * や .table-wrap には付けない)', () => {
    for (const selector of ['*', '.table-wrap', '.delete-list', '.card > *']) {
      expect(declarations(selector).some((d) => /flex-shrink:\s*0\b/.test(d))).toBe(false)
    }
  })
})
