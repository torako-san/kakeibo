import { describe, expect, it } from 'vitest'
import { ApiRequestError, toApiError } from '../src/api/errors'

function res(status: number, body: unknown, type = 'application/json') {
  return new Response(typeof body === 'string' ? body : JSON.stringify(body), {
    status, headers: { 'Content-Type': type },
  })
}

describe('toApiError', () => {
  it('422 は項目別のエラーを持つ', async () => {
    const e = await toApiError(res(422, { message: '入力内容を確認してください', errors: { amount: '金額は1円以上' } }))
    expect(e).toEqual({ kind: 'validation', status: 422, message: '入力内容を確認してください', fields: { amount: '金額は1円以上' } })
  })
  it('404', async () => {
    expect(await toApiError(res(404, { message: '支出が見つかりません' })))
      .toEqual({ kind: 'not_found', status: 404, message: '支出が見つかりません' })
  })
  it('500(サーバーのメッセージを使う)', async () => {
    expect(await toApiError(res(500, { message: 'データベースの処理に失敗しました。' })))
      .toEqual({ kind: 'server', status: 500, message: 'データベースの処理に失敗しました。' })
  })
  it('JSON でない 5xx(開発サーバーのプロキシが API に繋がらない)は unavailable', async () => {
    const e = await toApiError(res(500, '', 'text/plain'))
    expect(e.kind).toBe('unavailable')
    expect(e.message).toContain('API')
    expect((await toApiError(res(502, 'Bad Gateway', 'text/plain'))).kind).toBe('unavailable')
  })
  it('403・413・その他', async () => {
    expect((await toApiError(res(403, { message: 'x' }))).kind).toBe('forbidden')
    expect((await toApiError(res(413, { message: 'x' }))).kind).toBe('too_large')
    expect((await toApiError(res(400, { message: 'x' }))).kind).toBe('http')
  })
  it('ApiRequestError は ApiError を持つ', () => {
    const err = new ApiRequestError({ kind: 'network', status: 0, message: 'm' })
    expect(err).toBeInstanceOf(Error)
    expect(err.message).toBe('m')
    expect(err.error.kind).toBe('network')
  })
})
