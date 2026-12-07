// 開発サーバー(Vite)のプロキシ先。環境変数 KAKEIBO_API_URL で変えられる(テスト用の API に向けるため)。
// 外部に向けないよう、ローカルの http(127.0.0.1 / localhost)で、パスのない URL だけを受け付ける
export const DEFAULT_API_URL = 'http://127.0.0.1:8000'

export function apiTarget(value: string | undefined): string {
  const raw = (value ?? '').trim()
  if (raw === '') return DEFAULT_API_URL
  let url: URL
  try {
    url = new URL(raw)
  } catch {
    throw new Error(`KAKEIBO_API_URL の形式が正しくありません: ${raw}`)
  }
  const local = url.hostname === '127.0.0.1' || url.hostname === 'localhost'
  if (url.protocol !== 'http:' || !local || url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
    throw new Error(`KAKEIBO_API_URL は http://127.0.0.1:<ポート> または http://localhost:<ポート> にしてください: ${raw}`)
  }
  return url.origin
}
