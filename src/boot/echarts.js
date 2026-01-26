
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { PieChart, BarChart, LineChart } from 'echarts/charts'
import {
    GridComponent,
    TooltipComponent,
    LegendComponent,
    TitleComponent,
    VisualMapComponent,
    DatasetComponent
} from 'echarts/components'
import VChart from 'vue-echarts'

// 注册必须的组件
use([
    CanvasRenderer,
    PieChart,
    BarChart,
    LineChart,
    GridComponent,
    TooltipComponent,
    LegendComponent,
    TitleComponent,
    VisualMapComponent,
    DatasetComponent
])

export default ({ app }) => {
    // 全局注册 <v-chart> 组件
    app.component('v-chart', VChart)
}
