/**
 * 主入口 - 数字孪生3D场景 + WebSocket集成
 */
import { FactoryScene } from './scene/FactoryScene'
import { getWebSocketClient, createChatWebSocket, type WebSocketClient } from './api/websocket'

// 初始化场景
const container = document.getElementById('app')!
const scene = new FactoryScene(container)

// 全局状态
let wsClient: WebSocketClient | null = null
let chatClient: WebSocketClient | null = null
let isConnected = false

// 暴露到全局供调试
const digitalTwin = {
  scene,
  updateDevice: (id: string, state: any) => scene.updateDeviceState(id, state),
  getDevice: (id: string) => scene.getDeviceState(id),
  getAllDevices: () => scene.getAllDevices(),
  focusDevice: (id: string) => scene.focusDevice(id),
  
  // WebSocket控制
  connect: () => initWebSocket(),
  disconnect: () => disconnectWebSocket(),
  isConnected: () => isConnected,
  
  // 设备控制
  controlDevice: (deviceId: string, command: string, params: Record<string, any>) => {
    wsClient?.control(deviceId, command, params)
  },
  
  // 发送聊天消息
  sendChat: (message: string) => {
    chatClient?.sendMessage(message)
  },
  
  // 连接状态
  getStatus: () => ({
    wsConnected: wsClient?.isConnected || false,
    chatConnected: chatClient?.isConnected || false,
    totalClients: scene.getAllDevices().length
  })
}

;(window as any).digitalTwin = digitalTwin

// 初始化控制面板
initControlPanel()

// 初始化WebSocket连接
async function initWebSocket() {
  if (wsClient?.isConnected) {
    console.log('[App] WebSocket already connected')
    return
  }
  
  try {
    // 设备状态同步WebSocket
    wsClient = getWebSocketClient('1')
    
    wsClient.on('connected', () => {
      console.log('[App] Device WebSocket connected')
      isConnected = true
      updateConnectionStatus()
    })
    
    wsClient.on('disconnected', () => {
      console.log('[App] Device WebSocket disconnected')
      isConnected = false
      updateConnectionStatus()
    })
    
    wsClient.on('deviceUpdate', (data) => {
      // 更新3D场景中的设备状态
      if (data.deviceId) {
        scene.updateDeviceState(data.deviceId, data)
        console.log('[App] Device updated:', data.deviceId, data)
      }
    })
    
    wsClient.on('controlAck', (data) => {
      console.log('[App] Control acknowledged:', data)
      showNotification(`设备 ${data.device_id} 控制命令已发送`, 'success')
    })
    
    wsClient.on('error', (error) => {
      console.error('[App] WebSocket error:', error)
      showNotification('WebSocket连接错误', 'error')
    })
    
    await wsClient.connect()
    
    // 聊天WebSocket
    chatClient = createChatWebSocket()
    
    chatClient.on('connected', () => {
      console.log('[App] Chat WebSocket connected')
    })
    
    chatClient.on('agentStart', (data) => {
      console.log('[App] Agent started:', data)
      appendChatMessage('assistant', '正在思考...', true)
    })
    
    chatClient.on('thinking', (data) => {
      console.log('[App] Agent thinking:', data.content)
      updateLastMessage(`💭 ${data.content}`)
    })
    
    chatClient.on('token', (data) => {
      appendChatMessage('assistant', data.content, false)
    })
    
    chatClient.on('agentEnd', (data) => {
      console.log('[App] Agent ended')
      finalizeLastMessage()
    })
    
    await chatClient.connect()
    
  } catch (error) {
    console.error('[App] Failed to connect WebSocket:', error)
    showNotification('无法连接到服务器，请确保后端服务已启动', 'error')
  }
}

function disconnectWebSocket() {
  wsClient?.close()
  chatClient?.close()
  wsClient = null
  chatClient = null
  isConnected = false
  updateConnectionStatus()
}

function updateConnectionStatus() {
  const statusEl = document.getElementById('connection-status')
  if (statusEl) {
    statusEl.innerHTML = isConnected 
      ? '<span class="status-connected">● 已连接</span>'
      : '<span class="status-disconnected">○ 未连接</span>'
  }
}

function initControlPanel() {
  const deviceList = document.getElementById('device-list')!
  const devices = scene.getAllDevices()

  devices.forEach(device => {
    const item = document.createElement('div')
    item.className = 'device-item'
    item.innerHTML = `
      <div class="device-name">
        <span class="device-status ${device.power ? 'on' : 'off'}"></span>
        ${getDeviceIcon(device.deviceType)} ${device.deviceId}
      </div>
      <div class="device-controls" id="controls-${device.deviceId}">
        ${getDeviceControls(device)}
      </div>
    `
    deviceList.appendChild(item)
  })
}

function getDeviceIcon(type: string): string {
  const icons: Record<string, string> = {
    air_conditioner: '❄️',
    light: '💡',
    temperature_sensor: '🌡️',
    sensor: '📡'
  }
  return icons[type] || '⚙️'
}

function getDeviceControls(device: any): string {
  switch (device.deviceType) {
    case 'air_conditioner':
      return `
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'toggle', {})">
          ${device.power ? '关闭' : '开启'}
        </button>
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'set_temp', {temperature: 22})">22°C</button>
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'set_temp', {temperature: 25})">25°C</button>
      `
    case 'light':
      return `
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'toggle', {})">
          ${device.power ? '关闭' : '开启'}
        </button>
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'set_brightness', {brightness: 50})">50%</button>
        <button onclick="digitalTwin.controlDevice('${device.deviceId}', 'set_brightness', {brightness: 100})">100%</button>
      `
    default:
      return `<span class="device-info">传感器数据</span>`
  }
}

// 聊天功能
function appendChatMessage(role: 'user' | 'assistant', content: string, isNew: boolean) {
  const chatContainer = document.getElementById('chat-messages')
  if (!chatContainer) return
  
  const msgId = isNew ? `msg-${Date.now()}` : document.querySelector('.message.typing')?.id || `msg-${Date.now()}`
  
  if (isNew) {
    const div = document.createElement('div')
    div.className = `message ${role}`
    div.id = msgId
    div.innerHTML = `<div class="message-content">${content}</div>`
    chatContainer.appendChild(div)
    chatContainer.scrollTop = chatContainer.scrollHeight
  } else {
    const lastMsg = chatContainer.querySelector('.message.typing') || chatContainer.lastElementChild
    if (lastMsg && lastMsg.classList.contains('assistant')) {
      const contentEl = lastMsg.querySelector('.message-content')
      if (contentEl) {
        contentEl.textContent += content
        chatContainer.scrollTop = chatContainer.scrollHeight
      }
    }
  }
}

function updateLastMessage(content: string) {
  const chatContainer = document.getElementById('chat-messages')
  const lastMsg = chatContainer?.querySelector('.message.assistant:last-child .message-content')
  if (lastMsg) {
    lastMsg.innerHTML = content
  }
}

function finalizeLastMessage() {
  const chatContainer = document.getElementById('chat-messages')
  const lastMsg = chatContainer?.querySelector('.message.typing')
  if (lastMsg) {
    lastMsg.classList.remove('typing')
  }
}

// 通知功能
function showNotification(message: string, type: 'success' | 'error' | 'info') {
  const container = document.getElementById('notifications')
  if (!container) return
  
  const notification = document.createElement('div')
  notification.className = `notification ${type}`
  notification.textContent = message
  container.appendChild(notification)
  
  setTimeout(() => {
    notification.remove()
  }, 3000)
}

// 初始化提示
console.log('🏭 数字孪生场景已初始化')
console.log('📡 使用 digitalTwin 对象控制设备')
console.log('   - digitalTwin.connect() 连接WebSocket')
console.log('   - digitalTwin.controlDevice("ac_1", "toggle", {}) 控制设备')
console.log('   - digitalTwin.sendChat("打开3号车间空调") 发送对话')
