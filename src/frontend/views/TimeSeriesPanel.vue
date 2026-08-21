<template>
  <div class="timeseries-panel">
    <!-- 顶部控制栏 -->
    <div class="panel-header">
      <div class="header-left">
        <h2>📊 时序数据监控</h2>
        <span class="subtitle">{{ selectedDevice }} - {{ selectedMetric }}</span>
      </div>
      <div class="header-controls">
        <!-- 设备选择 -->
        <select v-model="selectedDevice" @change="loadData" class="device-select">
          <option v-for="device in allDevices" :key="device.id" :value="device.id">
            {{ device.name }}
          </option>
        </select>
        
        <!-- 时间范围 -->
        <div class="time-range-selector">
          <button
            v-for="range in timeRanges"
            :key="range.value"
            :class="{ active: selectedRange === range.value }"
            @click="selectTimeRange(range.value)"
          >
            {{ range.label }}
          </button>
        </div>
        
        <!-- 操作按钮 -->
        <button class="btn-icon" @click="refreshData" title="刷新数据">🔄</button>
        <button class="btn-icon" @click="exportData(selectedMetric)" title="导出CSV">📥</button>
      </div>
    </div>
    
    <!-- 统计卡片 -->
    <div class="stats-cards">
      <div class="stat-card" v-for="stat in currentStats" :key="stat.label">
        <span class="stat-label">{{ stat.label }}</span>
        <span class="stat-value">{{ stat.value }}</span>
        <span class="stat-unit">{{ stat.unit }}</span>
      </div>
    </div>
    
    <!-- 图表网格 -->
    <div class="charts-grid">
      <!-- 温度趋势 -->
      <div class="chart-card">
        <TimeSeriesChart
          :data="temperatureData"
          metric="温度"
          unit="°C"
          title="🌡️ 温度趋势"
          :thresholds="{ warning: 28, critical: 32 }"
        />
      </div>
      
      <!-- 湿度趋势 -->
      <div class="chart-card">
        <TimeSeriesChart
          :data="humidityData"
          metric="湿度"
          unit="%"
          title="💧 湿度趋势"
          :thresholds="{ warning: 70, critical: 85 }"
        />
      </div>
      
      <!-- 功率趋势 -->
      <div class="chart-card">
        <TimeSeriesChart
          :data="powerData"
          metric="功率"
          unit="kW"
          title="⚡ 功率趋势"
          :show-area="false"
        />
      </div>
      
      <!-- 多设备对比 -->
      <div class="chart-card full-width">
        <MultiDeviceChart
          title="🏭 所有车间温度对比"
          :devices="allDeviceTempData"
          unit="°C"
        />
      </div>
    </div>
    
    <!-- 实时数据流指示器 -->
    <div class="realtime-indicator" :class="{ connected: isConnected }">
      <span class="pulse"></span>
      {{ isConnected ? '实时数据流已连接' : '连接中...' }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import TimeSeriesChart from '@/components/charts/TimeSeriesChart.vue'
import MultiDeviceChart from '@/components/charts/MultiDeviceChart.vue'
import { useTimeSeriesPanel } from './useTimeSeriesPanel'

// 使用时序面板composable
const {
  selectedRange,
  selectedDevice,
  selectedMetric,
  temperatureData,
  humidityData,
  powerData,
  allDevices,
  timeRanges,
  selectTimeRange,
  loadData,
  exportData
} = useTimeSeriesPanel()

const isConnected = ref(false)

// 计算当前统计数据
const currentStats = computed(() => {
  const tempStats = temperatureData.value
  if (!tempStats.length) return []
  
  const values = tempStats.map(d => d.value).filter(v => v != null)
  const avg = values.length ? (values.reduce((a, b) => a + b, 0) / values.length).toFixed(1) : '-'
  const max = values.length ? Math.max(...values).toFixed(1) : '-'
  const min = values.length ? Math.min(...values).toFixed(1) : '-'
  
  return [
    { label: '当前值', value: values.length ? values[values.length - 1].toFixed(1) : '-', unit: '°C' },
    { label: '平均值', value: avg, unit: '°C' },
    { label: '最大值', value: max, unit: '°C' },
    { label: '最小值', value: min, unit: '°C' },
    { label: '数据点数', value: values.length, unit: '条' }
  ]
})

// 多设备温度对比数据（简化版，实际应按设备分别获取）
const allDeviceTempData = computed(() => {
  return allDevices.value.map((device, idx) => ({
    ...device,
    color: ['#4fc3f7', '#81c784', '#ffb74d', '#e57373', '#ba68c8'][idx % 5],
    data: temperatureData.value // TODO: 实际应分别获取各设备数据
  }))
})

// 刷新数据
const refreshData = () => {
  loadData()
}

// 监听设备变化时自动刷新
watch(selectedDevice, () => {
  loadData()
})
</script>

<style scoped>
.timeseries-panel {
  padding: 20px;
  background: #121212;
  min-height: 100vh;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  flex-wrap: wrap;
  gap: 12px;
}

.header-left h2 {
  margin: 0;
  color: #e0e0e0;
  font-size: 20px;
  font-weight: 500;
}

.header-left .subtitle {
  color: #808080;
  font-size: 13px;
  margin-left: 12px;
}

.header-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.device-select {
  background: #2a2a2a;
  color: #e0e0e0;
  border: 1px solid #404040;
  border-radius: 4px;
  padding: 8px 12px;
  font-size: 13px;
}

.time-range-selector {
  display: flex;
  gap: 4px;
  background: #2a2a2a;
  border-radius: 6px;
  padding: 4px;
}

.time-range-selector button {
  background: transparent;
  color: #808080;
  border: none;
  padding: 6px 12px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.time-range-selector button:hover {
  color: #e0e0e0;
}

.time-range-selector button.active {
  background: #4fc3f7;
  color: #121212;
}

.btn-icon {
  background: #2a2a2a;
  border: 1px solid #404040;
  color: #e0e0e0;
  width: 36px;
  height: 36px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 16px;
  transition: background 0.2s;
}

.btn-icon:hover {
  background: #3a3a3a;
}

/* 统计卡片 */
.stats-cards {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.stat-card {
  background: #1e1e1e;
  border-radius: 8px;
  padding: 12px 20px;
  display: flex;
  align-items: baseline;
  gap: 6px;
  min-width: 120px;
}

.stat-label {
  color: #808080;
  font-size: 12px;
}

.stat-value {
  color: #4fc3f7;
  font-size: 20px;
  font-weight: 500;
}

.stat-unit {
  color: #606060;
  font-size: 12px;
}

/* 图表网格 */
.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.chart-card {
  background: #1a1a1a;
  border-radius: 8px;
  overflow: hidden;
}

.chart-card.full-width {
  grid-column: 1 / -1;
}

@media (max-width: 768px) {
  .charts-grid {
    grid-template-columns: 1fr;
  }
}

/* 实时指示器 */
.realtime-indicator {
  position: fixed;
  bottom: 20px;
  right: 20px;
  background: #2a2a2a;
  padding: 8px 16px;
  border-radius: 20px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #808080;
}

.realtime-indicator.connected {
  color: #81c784;
}

.realtime-indicator .pulse {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #808080;
}

.realtime-indicator.connected .pulse {
  background: #81c784;
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.2); }
}
</style>
