import { describe, expect, it } from 'vitest'
import { DEFAULT_API_URL, apiTarget } from '../src/lib/apiTarget'

describe('apiTarget(開発サーバーのプロキシ先)', () => {
  it('未指定・空なら、これまでどおり http://127.0.0.1:8000', () => {
    expect(DEFAULT_API_URL).toBe('http://127.0.0.1:8000')
    expect(apiTarget(undefined)).toBe('http://127.0.0.1:8000')
    expect(apiTarget('  ')).toBe('http://127.0.0.1:8000')
  })
  it('ローカルの http だけを受け付ける', () => {
    expect(apiTarget('http://127.0.0.1:8010')).toBe('http://127.0.0.1:8010')
    expect(apiTarget('http://localhost:8010/')).toBe('http://localhost:8010')
  })
  it('外部のホスト・パス付き・http 以外は、起動を止める', () => {
    for (const bad of ['http://192.168.0.10:8000', 'https://127.0.0.1:8010', 'http://example.com', 'http://127.0.0.1:8010/api',
      'http://127.0.0.1.evil.example:8010', '127.0.0.1:8010', 'http://user@127.0.0.1:8010']) {
      expect(() => apiTarget(bad), bad).toThrow(/KAKEIBO_API_URL/)
    }
  })
})
