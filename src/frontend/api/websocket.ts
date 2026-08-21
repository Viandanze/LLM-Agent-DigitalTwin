/**
 * WebSocket客户端封装
 * 设备状态同步 + Agent对话
 */

export interface WSConfig {
  url: string
  room?: string
  autoReconnect?: boolean
  reconnectInterval?: number
  heartbeatInterval?: number
}

interface EventHandler {
  (data?: any): void
}

export class WebSocketClient {
  private ws: WebSocket | null = null
  private config: Required<WSConfig>
  private reconnectTimer: number | null = null
  private heartbeatTimer: number | null = null
  private manualClose = false
  private eventHandlers: Map<string, Set<EventHandler>> = new Map()

  constructor(config: WSConfig) {
    this.config = {
      autoReconnect: true,
      reconnectInterval: 3000,
      heartbeatInterval: 30000,
      ...config
    }
  }

  // 事件监听
  on(event: string, handler: EventHandler): void {
    if (!this.eventHandlers.has(event)) {
      this.eventHandlers.set(event, new Set())
    }
    this.eventHandlers.get(event)!.add(handler)
  }

  off(event: string, handler: EventHandler): void {
    const handlers = this.eventHandlers.get(event)
    if (handlers) {
      handlers.delete(handler)
    }
  }

  private emit(event: string, data?: any): void {
    const handlers = this.eventHandlers.get(event)
    if (handlers) {
      handlers.forEach(handler => handler(data))
    }
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      const url = this.config.room 
        ? `${this.config.url}?room=${this.config.room}`
        : this.config.url
      
      console.log(`[WS] Connecting to ${url}`)
      this.ws = new WebSocket(url)
      
      this.ws.onopen = () => {
        console.log('[WS] Connected')
        this.manualClose = false
        this.startHeartbeat()
        this.emit('connected')
        resolve()
      }
      
      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          this.handleMessage(data)
        } catch (e) {
          console.error('[WS] Parse error:', e)
        }
      }
      
      this.ws.onerror = (error) => {
        console.error('[WS] Error:', error)
        this.emit('error', error)
        reject(error)
      }
      
      this.ws.onclose = () => {
        console.log('[WS] Disconnected')
        this.stopHeartbeat()
        this.emit('disconnected')
        
        if (this.config.autoReconnect && !this.manualClose) {
          this.scheduleReconnect()
        }
      }
    })
  }

  private handleMessage(data: any) {
    console.log('[WS] Received:', data.type, data)
    
    switch (data.type) {
      case 'connected':
        this.emit('connected', data)
        break
      case 'device_update':
        this.emit('deviceUpdate', data.data)
        break
      case 'control_ack':
        this.emit('controlAck', data)
        break
      case 'query_result':
        this.emit('queryResult', data)
        break
      case 'token':
        this.emit('token', data)
        break
      case 'thinking':
        this.emit('thinking', data)
        break
      case 'tool_call':
        this.emit('toolCall', data)
        break
      case 'tool_result':
        this.emit('toolResult', data)
        break
      case 'agent_start':
        this.emit('agentStart', data)
        break
      case 'agent_end':
        this.emit('agentEnd', data)
        break
      case 'pong':
        // 心跳响应
        break
      default:
        this.emit('message', data)
    }
  }

  send(data: object): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data))
    } else {
      console.warn('[WS] Cannot send, not connected')
    }
  }

  // 设备控制
  control(deviceId: string, command: string, params: Record<string, any>): void {
    this.send({
      type: 'control',
      device_id: deviceId,
      command,
      params
    })
  }

  // 状态查询
  query(deviceId: string): void {
    this.send({
      type: 'query',
      device_id: deviceId
    })
  }

  // 发送聊天消息
  sendMessage(content: string, conversationId?: string): void {
    this.send({
      type: 'message',
      content,
      conversation_id: conversationId
    })
  }

  private startHeartbeat(): void {
    this.heartbeatTimer = window.setInterval(() => {
      this.send({ type: 'ping' })
    }, this.config.heartbeatInterval)
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer)
      this.heartbeatTimer = null
    }
  }

  private scheduleReconnect(): void {
    console.log(`[WS] Reconnecting in ${this.config.reconnectInterval}ms...`)
    this.reconnectTimer = window.setTimeout(() => {
      console.log('[WS] Attempting reconnect...')
      this.connect().catch(() => {})
    }, this.config.reconnectInterval)
  }

  close(): void {
    this.manualClose = true
    this.stopHeartbeat()
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
  }

  get isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }
}

// 创建全局WebSocket管理实例
let wsInstance: WebSocketClient | null = null

export function getWebSocketClient(room?: string): WebSocketClient {
  if (!wsInstance) {
    wsInstance = new WebSocketClient({
      url: 'ws://localhost:8000/api/ws/digital-twin',
      room: room || '1',
      autoReconnect: true,
      reconnectInterval: 3000,
      heartbeatInterval: 30000
    })
  }
  return wsInstance
}

export function createChatWebSocket(conversationId?: string): WebSocketClient {
  return new WebSocketClient({
    url: 'ws://localhost:8000/api/ws/chat',
    autoReconnect: true,
    reconnectInterval: 3000,
    heartbeatInterval: 30000
  })
}
