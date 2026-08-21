// 设备类型枚举
export enum DeviceType {
  AIR_CONDITIONER = 'air_conditioner',
  LIGHT = 'light',
  SENSOR_TEMP_HUMID = 'sensor_temp_humid',
  SENSOR_ULTRASONIC = 'sensor_ultrasonic',
  VALVE = 'valve'
}

// 设备状态
export interface DeviceState {
  deviceId: string
  deviceType: DeviceType
  room: number  // 车间编号 1-3
  status: 'online' | 'offline' | 'error'
  // 空调
  power?: boolean
  temperature?: number  // 温度设定 16-30
  mode?: 'cool' | 'heat' | 'fan'
  // 照明
  brightness?: number  // 亮度 0-100
  // 传感器
  value?: number  // 传感器读数
  unit?: string
  // 通用
  lastUpdate: string
}

// 3D场景中的设备引用
export interface SceneDevice {
  id: string
  type: DeviceType
  state: DeviceState
  updateState: (state: Partial<DeviceState>) => void
}
