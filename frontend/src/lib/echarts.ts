// ECharts は、使うチャートと部品だけを echarts/core から読み込む(tree-shaking)。
// このモジュールは EChart.vue から動的 import され、別のチャンクになる(最初の表示を軽くする)
import { init, use } from 'echarts/core'
import { BarChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendPlainComponent, MarkLineComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([BarChart, PieChart, GridComponent, LegendPlainComponent, MarkLineComponent, TitleComponent, TooltipComponent, CanvasRenderer])

export { init }
export type { ECharts } from 'echarts/core'
