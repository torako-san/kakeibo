// openapi-typescript で生成した型(schema.d.ts)に、画面で使う名前を付ける。
// schema.d.ts は `npm run gen:api` で docs/openapi.json から作り直す(手で編集しない)
import type { components } from './schema'

type Schemas = components['schemas']

export type Category = Schemas['Category']
export type MonthSummary = Schemas['MonthSummary']
export type CategoryTotal = Schemas['CategoryTotal']
export type Trend = Schemas['Trend']
export type TrendPoint = Schemas['TrendPoint']
export type TrendRange = Trend['range']
export type BudgetStatus = Schemas['BudgetStatus']
export type BudgetLevel = BudgetStatus['level']
export type BudgetOverview = Schemas['BudgetOverview']
export type CategoryBudgetStatus = Schemas['CategoryBudgetStatus']
export type BudgetSettings = Schemas['BudgetSettings']
export type Expense = Schemas['Expense']
export type ExpensePage = Schemas['ExpensePage']
export type DeleteResult = Schemas['DeleteResult']
export type ErrorResponse = Schemas['ErrorResponse']
export type ImportPreview = Schemas['ImportPreview']
export type ImportPreviewRow = Schemas['ImportPreviewRow']
export type ImportErrorRow = Schemas['ImportErrorRow']
export type ImportResult = Schemas['ImportResult']

// 書き込み系の入力。金額は画面で正規化せず、入力された文字列のまま送る(正規化はサーバー側)
export type ExpenseInput = Omit<Schemas['ExpenseIn'], 'amount'> & { amount: string }
export type BudgetInput = {
  total: string | null
  categories?: Record<number, string | null>
}
