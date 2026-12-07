<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TrendRange } from './api/types'
import { useBudgetEditor } from './composables/useBudgetEditor'
import { useCsvExport } from './composables/useCsvExport'
import { useCsvImport } from './composables/useCsvImport'
import { useDeleteFlow } from './composables/useDeleteFlow'
import { useExpenseCount } from './composables/useExpenseCount'
import { useExpenseEditor } from './composables/useExpenseEditor'
import { useExpenseList } from './composables/useExpenseList'
import { useMonthData } from './composables/useMonthData'
import { useNotices } from './composables/useNotices'
import { useSelection } from './composables/useSelection'
import { useTrend } from './composables/useTrend'
import { categoryColors } from './lib/charts'
import { type YearMonth, currentYearMonth, toIsoDate } from './lib/month'
import { GONE_MESSAGE } from './lib/notices'
import BudgetCard from './components/BudgetCard.vue'
import BudgetDialog from './components/BudgetDialog.vue'
import CsvCard from './components/CsvCard.vue'
import CsvImportDialog from './components/CsvImportDialog.vue'
import CategoryDonut from './components/CategoryDonut.vue'
import ChartTabs from './components/ChartTabs.vue'
import DeleteDialog from './components/DeleteDialog.vue'
import ExpenseFormDialog from './components/ExpenseFormDialog.vue'
import ExpensesCard from './components/ExpensesCard.vue'
import MonthNav from './components/MonthNav.vue'
import NoticeArea from './components/NoticeArea.vue'
import StatusMessage from './components/StatusMessage.vue'
import SummaryCards from './components/SummaryCards.vue'
import TotalBudgetCard from './components/TotalBudgetCard.vue'
import TrendChart from './components/TrendChart.vue'

const today = currentYearMonth()
const month = ref<YearMonth>(today)
const trendRange = ref<TrendRange>('6')
const todayIso = ref(toIsoDate(new Date()))

const monthData = useMonthData(month)
const trend = useTrend(trendRange)
const expenseList = useExpenseList(month)
const selection = useSelection(expenseList.rows)
const notices = useNotices()
const expenseCount = useExpenseCount()

const { status, data, error } = monthData
const { status: trendStatus, data: trendData, error: trendError } = trend
const { filters, rows, page, pages, totalCount, totalAmount } = expenseList
const { status: listStatus, error: listError } = expenseList.list
const { selected, targets, editTarget, header } = selection

const categories = computed(() => data.value?.categories ?? [])
const colors = computed(() => categoryColors(categories.value))

/** 書き込みの後: 選択を空にし、通知して、表示中のデータをすべて読み直す。 */
function afterWrite(kind: 'success' | 'error', message: string) {
  selection.clear()
  notices.push(kind, message)
  monthData.reload()
  trend.reload()
  expenseList.reload()
  expenseCount.reload()
}

const editor = useExpenseEditor({
  onSaved: (message) => afterWrite('success', message),
  onGone: () => afterWrite('error', GONE_MESSAGE),
})
const deleteFlow = useDeleteFlow({ onDeleted: (message) => afterWrite('success', message) })
const { open: editorOpen, mode: editorMode, target: editorTarget, saving, fieldErrors, formError } = editor
const { open: deleteOpen, targets: deleteTargets, deleting, error: deleteError } = deleteFlow

// 予算: 保存したら、予算の表示(月のデータ・推移の予算線)を読み直す
const budgetEditor = useBudgetEditor({
  month,
  categories,
  onSaved: (message) => {
    notices.push('success', message)
    monthData.reload()
    trend.reload()
  },
})
const { open: budgetOpen, status: budgetStatus, loadError: budgetLoadError, draft: budgetDraft, saving: budgetSaving,
  fieldErrors: budgetFieldErrors, formError: budgetFormError } = budgetEditor

// CSV: 取り込みに成功したら、選択を空にして、画面のデータをすべて読み直す
const csvExport = useCsvExport()
const csvImport = useCsvImport({ onImported: (message) => afterWrite('success', message) })
const { downloading, error: exportError } = csvExport
const { open: importOpen, phase: importPhase, fileName: importFileName, preview: importPreview, error: importError,
  includeDuplicates, toImport, canImport } = csvImport

function openCreate() {
  todayIso.value = toIsoDate(new Date())
  editor.openCreate()
}
function openEdit() {
  if (editTarget.value) editor.openEdit(editTarget.value)
}
function toggleAll(on: boolean) {
  if (on) selection.selectAll()
  else selection.clear()
}
</script>

<template>
  <div class="page">
    <header class="page-header">
      <h1 class="page-title">💴 kakeibo</h1>
      <button type="button" class="button button-primary button-large" data-test="add" :disabled="categories.length === 0"
        @click="openCreate">＋ 支出を登録</button>
    </header>

    <MonthNav v-model:month="month" :today="today" />

    <StatusMessage v-if="status === 'loading' && !data" kind="loading" class="card" />
    <StatusMessage v-else-if="status === 'error'" kind="error" :error="error" class="card" @retry="monthData.reload()" />
    <div v-else-if="data" class="month-content">
      <div :class="{ stale: status === 'loading' }" class="month-content">
        <SummaryCards :summary="data.summary" />
        <TotalBudgetCard v-if="data.budget.total" :month="month" :status="data.budget.total" />
      </div>
      <div class="columns">
        <div class="column">
          <ChartTabs>
            <template #category>
              <CategoryDonut :totals="data.categoryTotals" :categories="data.categories" :total="data.summary.total" />
            </template>
            <template #trend>
              <TrendChart v-model:range="trendRange" :month="month" :status="trendStatus" :trend="trendData"
                :error="trendError" @retry="trend.reload()" />
            </template>
          </ChartTabs>
          <BudgetCard :items="data.budget.categories" @edit="budgetEditor.openDialog()" />
        </div>
        <div class="column">
          <ExpensesCard v-model:filters="filters" :categories="categories" :colors="colors" :rows="rows"
            :status="listStatus" :error="listError" :selected="selected" :header="header"
            :selected-count="targets.length" :can-edit="editTarget !== null" :total-count="totalCount"
            :total-amount="totalAmount" :page="page" :pages="pages" :page-size="expenseList.pageSize"
            @toggle="selection.toggle" @toggle-all="toggleAll" @select-all="selection.selectAll()"
            @clear="selection.clear()" @edit="openEdit" @delete="deleteFlow.openFor(targets)"
            @page="expenseList.setPage" @retry="expenseList.reload()" />
          <CsvCard :filtered-count="totalCount" :all-count="expenseCount.count.value" :downloading="downloading"
            :error="exportError" @download="(scope) => csvExport.download(scope, expenseList.appliedFilters.value)"
            @open-import="csvImport.openDialog()" />
        </div>
      </div>
    </div>

    <ExpenseFormDialog :open="editorOpen" :mode="editorMode" :initial="editorTarget" :categories="categories"
      :today="todayIso" :saving="saving" :field-errors="fieldErrors" :form-error="formError"
      @submit="editor.submit" @close="editor.close()" />
    <DeleteDialog :open="deleteOpen" :targets="deleteTargets" :colors="colors" :deleting="deleting" :error="deleteError"
      @confirm="deleteFlow.confirm()" @close="deleteFlow.close()" />
    <BudgetDialog :open="budgetOpen" :status="budgetStatus" :load-error="budgetLoadError" :draft="budgetDraft"
      :categories="categories" :saving="budgetSaving" :field-errors="budgetFieldErrors" :form-error="budgetFormError"
      @submit="budgetEditor.submit()" @close="budgetEditor.close()" @retry="budgetEditor.openDialog()" />
    <CsvImportDialog :open="importOpen" :phase="importPhase" :file-name="importFileName" :preview="importPreview"
      :error="importError" :include-duplicates="includeDuplicates" :to-import="toImport" :can-import="canImport"
      @select="csvImport.selectFile" @import="csvImport.runImport()" @close="csvImport.close()"
      @update:include-duplicates="(v) => (includeDuplicates = v)" />
    <NoticeArea :items="notices.items.value" @dismiss="notices.dismiss" />
  </div>
</template>
