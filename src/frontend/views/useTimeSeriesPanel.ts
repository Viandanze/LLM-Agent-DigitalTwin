/**
 * 时序数据面板主视图
 * 整合时序图表、设备对比、数据统计
 */
import { ref, onMounted, onUnmounted, computed } from 'vue'
import TimeSeriesChart from '@/components/charts/TimeSeriesChart.vue'
import MultiDeviceChart from '@/components/charts/MultiDeviceChart.vue'

// 设备颜色映射
const DEVICE_COLORS = ['#4fc3f7', '#81c784', '#ffb74d', '#e57373', '#ba68c8', '#4dd0e1', '#aed581']

// 时间范围选项
const TIME_RANGES = [
  { label: '1小时', value: '1h', ms: 3600000 },
  { label: '6小时', value: '6h', ms: 21600000 },
  { label: '24小时', value: '24h', ms: 86400000 },
  { label: '7天', value: '7d', ms: 604800000 },
  { label: '30天', value: '30d', ms: 2592000000 }
]

interface DataPoint {
  timestamp: string
  value: number
}

interface DeviceTimeSeries {
  id: string
  name: string
  color: string
  data: DataPoint[]
}

// API请求封装
const API_BASE = '/api'

async function fetchTimeSeries(
  deviceIds: string[],
  metrics: string[],
  startTime: Date,
  endTime: Date,
  interval = '1min'
) {
  const response = await fetch(`${API_BASE}/timeseries/query`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      device_ids: deviceIds,
      metrics: metrics,
      start_time: startTime.toISOString(),
      end_time: endTime.toISOString(),
      interval: interval,
      aggregation: 'avg'
    })
  })
  return response.json()
}

async function fetchDevices() {
  const response = await fetch(`${API_BASE}/timeseries/devices`)
  return response.json()
}

export function useTimeSeriesPanel() {
  // 状态
  const selectedRange = ref('24h')
  const selectedDevice = ref('ac_3')
  const selectedMetric = ref('temperature')
  
  const temperatureData = ref<DataPoint[]>([])
  const humidityData = ref<DataPoint[]>([])
  const powerData = ref<DataPoint[]>([])
  const allDevices = ref<{ id: string; name: string; color: string }[]>([])
  
  // 计算属性
  const currentRangeMs = computed(() => {
    return TIME_RANGES.find(r => r.value === selectedRange.value)?.ms || 86400000
  })
  
  const timeRange = computed(() => {
    const end = new Date()
    const start = new Date(end.getTime() - currentRangeMs.value)
    return { start, end }
  })
  
  const allDeviceTempData = computed<DeviceTimeSeries[]>(() => {
    return allDevices.value.map((device, idx) => ({
      ...device,
      color: DEVICE_COLORS[idx % DEVICE_COLORS.length],
      data: temperatureData.value // TODO: 应该按设备分别获取
    }))
  })
  
  // 获取数据的采样间隔
  const getInterval = () => {
    if (selectedRange.value === '1h') return '1min'
    if (selectedRange.value === '6h') return '5min'
    if (selectedRange.value === '24h') return '15min'
    return '1h'
  }
  
  // 加载数据
  const loadData = async () => {
    const { start, end } = timeRange.value
    const interval = getInterval()
    
    try {
      // 获取单设备详细数据
      const [tempResult, humResult, powerResult] = await Promise.all([
        fetchTimeSeries([selectedDevice.value], ['temperature'], start, end, interval),
        fetchTimeSeries([selectedDevice.value], ['humidity'], start, end, interval),
        fetchTimeSeries([selectedDevice.value], ['power'], start, end, interval)
      ])
      
      temperatureData.value = tempResult.data?.[`${selectedDevice.value}:temperature`]?.data || []
      humidityData.value = humResult.data?.[`${selectedDevice.value}:humidity`]?.data || []
      powerData.value = powerResult.data?.[`${selectedDevice.value}:power`]?.data || []
      
      // 获取所有设备列表用于对比
      const devicesResult = await fetchDevices()
      const deviceList = devicesResult.data?.devices || ['ac_1', 'ac_2', 'ac_3']
      
      allDevices.value = deviceList.map((id: string, idx: number) => ({
        id,
        name: `设备 ${id.replace('ac_', '')}`,
        color: DEVICE_COLORS[idx % DEVICE_COLORS.length]
      }))
      
    } catch (error) {
      console.error('加载时序数据失败:', error)
    }
  }
  
  // 切换时间范围
  const selectTimeRange = (range: string) => {
    selectedRange.value = range
    loadData()
  }
  
  // 切换设备
  const selectDevice = (deviceId: string) => {
    selectedDevice.value = deviceId
    loadData()
  }
  
  // 切换指标
  const selectMetric = (metric: string) => {
    selectedMetric.value = metric
  }
  
  // 导出数据
  const exportData = (metric: string) => {
    let data: DataPoint[] = []
    let filename = ''
    
    switch (metric) {
      case 'temperature':
        data = temperatureData.value
        filename = `temperature_${selectedDevice.value}_${selectedRange.value}.csv`
        break
      case 'humidity':
        data = humidityData.value
        filename = `humidity_${selectedDevice.value}_${selectedRange.value}.csv`
        break
      case 'power':
        data = powerData.value
        filename = `power_${selectedDevice.value}_${selectedRange.value}.csv`
        break
    }
    
    const csv = 'timestamp,value\n' + data.map(d => `${d.timestamp},${d.value}`).join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  }
  
  // 实时SSE订阅
  let eventSource: EventSource | null = null
  
  const subscribeRealtime = () => {
    eventSource = new EventSource(`${API_BASE}/realtime/timeseries`)
    
    eventSource.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        
        // 根据指标类型更新对应数据
        const newPoint: DataPoint = {
          timestamp: data.timestamp || new Date().toISOString(),
          value: data.value
        }
        
        switch (data.metric) {
          case 'temperature':
            if (data.device_id === selectedDevice.value) {
              temperatureData.value.push(newPoint)
              if (temperatureData.value.length > 500) temperatureData.value.shift()
            }
            break
          case 'humidity':
            if (data.device_id === selectedDevice.value) {
              humidityData.value.push(newPoint)
              if (humidityData.value.length > 500) humidityData.value.shift()
            }
            break
          case 'power':
            if (data.device_id === selectedDevice.value) {
              powerData.value.push(newPoint)
              if (powerData.value.length > 500) powerData.value.shift()
            }
            break
        }
      } catch (err) {
        console.error('解析实时数据失败:', err)
      }
    }
    
    eventSource.onerror = () => {
      console.warn('SSE连接断开，5秒后重连...')
      setTimeout(() => {
        eventSource?.close()
        subscribeRealtime()
      }, 5000)
    }
  }
  
  // 生命周期
  onMounted(() => {
    loadData()
    subscribeRealtime()
  })
  
  onUnmounted(() => {
    eventSource?.close()
  })
  
  return {
    // 状态
    selectedRange,
    selectedDevice,
    selectedMetric,
    temperatureData,
    humidityData,
    powerData,
    allDevices,
    timeRanges: TIME_RANGES,
    
    // 方法
    selectTimeRange,
    selectDevice,
    selectMetric,
    loadData,
    exportData
  }
}
