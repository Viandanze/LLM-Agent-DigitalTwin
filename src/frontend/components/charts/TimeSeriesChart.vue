<template>
  <div class="timeseries-chart" ref="chartRef"></div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import * as echarts from 'echarts'

interface DataPoint {
  timestamp: string
  value: number
}

interface Props {
  data: DataPoint[]
  metric: string
  unit: string
  title?: string
  showArea?: boolean
  thresholds?: { warning: number; critical: number }
  height?: string
}

const props = withDefaults(defineProps<Props>(), {
  showArea: true,
  thresholds: () => ({ warning: 30, critical: 35 }),
  height: '280px'
})

const chartRef = ref<HTMLElement>()
let chartInstance: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null

const chartOptions = computed<echarts.EChartsOption>(() => {
  const chartData = props.data.map(d => [
    new Date(d.timestamp).getTime(),
    d.value
  ])

  return {
    backgroundColor: 'transparent',
    title: {
      text: props.title || props.metric,
      left: 'center',
      top: 5,
      textStyle: { color: '#e0e0e0', fontSize: 14, fontWeight: 'normal' }
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(30, 30, 30, 0.95)',
      borderColor: '#404040',
      textStyle: { color: '#e0e0e0' },
      formatter: (params: any) => {
        if (!params || !params[0]) return ''
        const p = params[0]
        const time = new Date(p.value[0]).toLocaleString('zh-CN', {
          month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
        })
        return `<b>${time}</b><br/>${props.metric}: <b>${p.value[1]?.toFixed(1) || '-'}</b> ${props.unit}`
      }
    },
    grid: { left: 50, right: 20, top: 45, bottom: 50 },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#404040' } },
      axisTick: { lineStyle: { color: '#404040' } },
      axisLabel: {
        color: '#808080',
        formatter: (value: number) => {
          const d = new Date(value)
          return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`
        }
      },
      splitLine: { show: false }
    },
    yAxis: {
      type: 'value',
      name: props.unit,
      nameTextStyle: { color: '#808080', padding: [0, 0, 0, 35] },
      axisLine: { lineStyle: { color: '#404040' } },
      axisTick: { lineStyle: { color: '#404040' } },
      axisLabel: { color: '#808080' },
      splitLine: { lineStyle: { color: '#2a2a2a' } }
    },
    series: [
      {
        type: 'line',
        data: chartData,
        smooth: true,
        symbol: 'circle',
        symbolSize: 5,
        lineStyle: { width: 2, color: '#4fc3f7' },
        itemStyle: { color: '#4fc3f7' },
        areaStyle: props.showArea ? {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(79, 195, 247, 0.35)' },
            { offset: 1, color: 'rgba(79, 195, 247, 0.02)' }
          ])
        } : undefined,
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { type: 'dashed', width: 1 },
          data: [
            {
              yAxis: props.thresholds.warning,
              lineStyle: { color: '#ff9800' },
              label: { formatter: '⚠️ {c}', color: '#ff9800', fontSize: 10 }
            },
            {
              yAxis: props.thresholds.critical,
              lineStyle: { color: '#f44336' },
              label: { formatter: '🔴 {c}', color: '#f44336', fontSize: 10 }
            }
          ]
        }
      }
    ],
    dataZoom: [
      { type: 'inside', start: 0, end: 100 },
      {
        type: 'slider',
        start: 0,
        end: 100,
        height: 18,
        bottom: 8,
        borderColor: '#404040',
        backgroundColor: 'rgba(50, 50, 50, 0.5)',
        fillerColor: 'rgba(79, 195, 247, 0.2)',
        handleStyle: { color: '#4fc3f7', borderColor: '#4fc3f7' },
        textStyle: { color: '#808080', fontSize: 10 }
      }
    ]
  }
})

const initChart = () => {
  if (!chartRef.value) return
  
  chartInstance = echarts.init(chartRef.value)
  chartInstance.setOption(chartOptions.value)
  
  // 监听容器大小变化
  resizeObserver = new ResizeObserver(() => {
    chartInstance?.resize()
  })
  resizeObserver.observe(chartRef.value)
}

const updateChart = () => {
  if (!chartInstance) return
  
  // 大数据量降采样（限制渲染点数）
  const MAX_POINTS = 2000
  let dataToRender = props.data
  
  if (props.data.length > MAX_POINTS) {
    const step = Math.ceil(props.data.length / MAX_POINTS)
    dataToRender = props.data.filter((_, i) => i % step === 0)
  }
  
  chartInstance.setOption(chartOptions.value, { notMerge: true })
}

onMounted(() => {
  initChart()
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  chartInstance?.dispose()
  chartInstance = null
})

watch(() => props.data, () => {
  updateChart()
}, { deep: true })
</script>

<style scoped>
.timeseries-chart {
  width: 100%;
  height: v-bind(height);
  background: #1e1e1e;
  border-radius: 8px;
}
</style>
