// API のエラーを、画面で扱いやすい共通の形にする
export type ApiError =
  | { kind: 'validation'; status: 422; message: string; fields: Record<string, string> }
  | { kind: 'not_found'; status: 404; message: string }
  | { kind: 'forbidden'; status: 403; message: string }
  | { kind: 'too_large'; status: 413; message: string }
  | { kind: 'server'; status: number; message: string }
  | { kind: 'unavailable'; status: number; message: string }
  | { kind: 'network'; status: 0; message: string }
  | { kind: 'http'; status: number; message: string }

export const MESSAGES = {
  unavailable: 'API サーバーに接続できません。API が起動しているか確認してください。',
  network: 'API サーバーに接続できません。ネットワークと API の起動を確認してください。',
  server: 'サーバーでエラーが発生しました',
  validation: '入力内容を確認してください',
  not_found: '見つかりません',
  forbidden: 'この操作は許可されていません',
  too_large: 'データが大きすぎます',
  http: 'エラーが発生しました',
} as const

export class ApiRequestError extends Error {
  readonly error: ApiError
  constructor(error: ApiError) {
    super(error.message)
    this.name = 'ApiRequestError'
    this.error = error
  }
}

type Body = { message?: unknown; errors?: unknown }

async function readJson(res: Response): Promise<Body | null> {
  if (!(res.headers.get('Content-Type') ?? '').includes('application/json')) return null
  try {
    const body: unknown = await res.json()
    return body !== null && typeof body === 'object' ? (body as Body) : null
  } catch {
    return null
  }
}

function stringRecord(value: unknown): Record<string, string> {
  const result: Record<string, string> = {}
  if (value !== null && typeof value === 'object') {
    for (const [k, v] of Object.entries(value)) {
      if (typeof v === 'string') result[k] = v
    }
  }
  return result
}

/** 失敗した応答(2xx 以外)を ApiError にする。 */
export async function toApiError(res: Response): Promise<ApiError> {
  const body = await readJson(res)
  const message = (fallback: string) => (typeof body?.message === 'string' ? body.message : fallback)
  const status = res.status
  // API が返すエラーは必ず JSON。JSON でない 5xx は、開発サーバーのプロキシが API に繋がらなかったもの
  if (status >= 500 && body === null) return { kind: 'unavailable', status, message: MESSAGES.unavailable }
  if (status === 422) {
    return { kind: 'validation', status, message: message(MESSAGES.validation), fields: stringRecord(body?.errors) }
  }
  if (status === 404) return { kind: 'not_found', status, message: message(MESSAGES.not_found) }
  if (status === 403) return { kind: 'forbidden', status, message: message(MESSAGES.forbidden) }
  if (status === 413) return { kind: 'too_large', status, message: message(MESSAGES.too_large) }
  if (status >= 500) return { kind: 'server', status, message: message(MESSAGES.server) }
  return { kind: 'http', status, message: message(MESSAGES.http) }
}

export function isAbortError(e: unknown): boolean {
  return e instanceof DOMException && e.name === 'AbortError'
}

/** 画面に出す ApiError。想定外の例外も network/server の形にまとめる。 */
export function asApiError(e: unknown): ApiError {
  if (e instanceof ApiRequestError) return e.error
  return { kind: 'server', status: 0, message: MESSAGES.server }
}
