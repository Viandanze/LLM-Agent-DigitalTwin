<template>
  <div class="multi-device-chart">
    <div class="chart-header">
      <h3>{{ title }}</h3>
      <div class="device-legend">
        <span
          v-for="device in devices"
          :key="device.id"
          class="legend-item"
          :style="{ color: device.color }"
          @click="toggleDevice(device.id)"
          :class="{ inactive: !activeDevices.includes(device.id) }"
        >
          <span class="dot" :style="{ background: device.color }"></span>
          {{ device.name }}
        </span>
      </div>
    </div>
    <div ref="chartRef" class="chart-container"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import * as echarts from 'echarts'

interface DeviceData {
  id: string
  name: string
  color: string
  data: Array<{ timestamp: string; value: number }>
}

interface Props {
  title: string
  devices: DeviceData[]
  unit: string
}

const props = defineProps<Props>()
const chartRef = ref<HTMLElement>()
const activeDevices = ref<string[]>([])

let chartInstance: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null

// 默认显示所有设备
props.devices.forEach(d => activeDevices.value.push(d.id))

const toggleDevice = (deviceId: string) => {
  const idx = activeDevices.value.indexOf(deviceId)
  if (idx >= 0) {
    activeDevices.value.splice(idx, 1)
  } else {
    activeDevices.value.push(deviceId)
  }
  updateChart()
}

const chartOptions = computed(() => {
  const activeSeries = props.devices
    .filter(d => activeDevices.value.includes(d.id))
    .map(device => ({
      name: device.name,
      type: 'line' as const,
      data: device.data.map(d => [new Date(d.timestamp).getTime(), d.value]),
      smooth: true,
      lineStyle: { width: 2, color: device.color },
      itemStyle: { color: device.color },
      symbol: 'none'
    }))

  return {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(30, 30, 30, 0.95)',
      borderColor: '#404040',
      textStyle: { color: '#e0e0e0' },
      formatter: (params: any) => {
        if (!params || !params.length) return ''
        const time = new Date(params[0].axisValue).toLocaleString('zh-CN', {
          month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
        })
        let html = `<b>${time}</b><br/>`
        params.forEach((p: any) => {
          html += `${p.marker} ${p.seriesName}: <b>${p.value?.[1]?.toFixed(1) || '-'}</b> ${props.unit}<br/>`
        })
        return html
      }
    },
    legend: { show: false },
    grid: { left: 55, right: 25, top: 20, bottom: 50 },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#404040' } },
      axisTick: { lineStyle: { color: '#404040' } },
      axisLabel: {
        color: '#808080',
        formatter: (value: number) => {
          const d = new Date(value)
          return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}h`
        }
      },
      splitLine: { show: false }
    },
    yAxis: {
      type: 'value',
      name: props.unit,
      nameTextStyle: { color: '#808080', padding: [0, 0, 0, 40] },
      axisLine: { lineStyle: { color: '#404040' } },
      axisTick: { lineStyle: { color: '#404040' } },
      axisLabel: { color: '#808080' },
      splitLine: { lineStyle: { color: '#2a2a2a' } }
    },
    series: activeSeries,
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
        fillerColor: 'rgba(129, 199, 132, 0.2)',
        handleStyle: { color: '#81c784', borderColor: '#81c784' },
        textStyle: { color: '#808080', fontSize: 10 }
      }
    ]
  }
})

const updateChart = () => {
  if (!chartInstance) return
  chartInstance.setOption(chartOptions.value, { notMerge: true })
}

onMounted(() => {
  if (chartRef.value) {
    chartInstance = echarts.init(chartRef.value)
    chartInstance.setOption(chartOptions.value)
    
    resizeObserver = new ResizeObserver(() => chartInstance?.resize())
    resizeObserver.observe(chartRef.value)
  }
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  chartInstance?.dispose()
  chartInstance = null
})

watch(() => props.devices, () => {
  updateChart()
}, { deep: true })
</script>

<style scoped>
.multi-device-chart {
  background: #1e1e1e;
  border-radius: 8px;
  padding: 16px;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  flex-wrap: wrap;
  gap: 8px;
}

.chart-header h3 {
  margin: 0;
  color: #e0e0e0;
  font-size: 14px;
  font-weight: normal;
}

.device-legend {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
  transition: background 0.2s;
}

.legend-item:hover {
  background: rgba(255, 255, 255, 0.1);
}

.legend-item.inactive {
  opacity: 0.4;
  text-decoration: line-through;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.chart-container {
  width: 100%;
  height: 280px;
}
</style>
