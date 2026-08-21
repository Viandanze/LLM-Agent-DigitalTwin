/**
 * SSE客户端封装 - LLM流式响应
 * 支持POST请求的SSE流
 */

interface EventHandler {
  (data?: any): void
}

export interface ChatRequest {
  message: string
  conversation_id?: string
  stream?: boolean
}

export class SSEClient {
  private eventSource: EventSource | null = null
  private baseUrl: string
  private conversationId: string
  private manualClose = false
  private eventHandlers: Map<string, Set<EventHandler>> = new Map()
  private abortController: AbortController | null = null

  constructor(baseUrl: string = 'http://localhost:8000/api') {
    this.baseUrl = baseUrl
    this.conversationId = this.generateId()
  }

  private generateId(): string {
    return 'conv_' + Math.random().toString(36).substring(2, 11)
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

  /**
   * 发送聊天消息并接收SSE流
   */
  async sendMessage(message: string): Promise<void> {
    this.manualClose = false
    this.abortController = new AbortController()
    this.conversationId = this.generateId()

    try {
      const response = await fetch(`${this.baseUrl}/sse/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          message,
          conversation_id: this.conversationId,
          stream: true
        }),
        signal: this.abortController.signal
      })

      if (!response.ok) {
        throw new Error(`SSE connection failed: ${response.status}`)
      }

      this.emit('connected')

      // 使用ReadableStream解析SSE
      await this.parseStream(response.body!)
    } catch (error: any) {
      if (error.name === 'AbortError') {
        console.log('[SSE] Request aborted')
      } else {
        console.error('[SSE] Error:', error)
        this.emit('error', error)
      }
    }
  }

  private async parseStream(body: ReadableStream<Uint8Array>): Promise<void> {
    const reader = body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      
      if (done) {
        break
      }

      buffer += decoder.decode(value, { stream: true })
      
      // 处理完整的SSE消息
      const lines = buffer.split('\n')
      buffer = lines.pop() || '' // 保留不完整的行

      for (const line of lines) {
        this.processLine(line)
      }
    }

    // 处理剩余的buffer
    if (buffer.trim()) {
      this.processLine(buffer)
    }
  }

  private processLine(line: string): void {
    if (!line.trim()) return

    let event = 'message'
    let data = ''

    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      data = line.slice(5).trim()
    } else {
      // 简单格式: data:xxx
      const colonIndex = line.indexOf(':')
      if (colonIndex > -1) {
        const prefix = line.slice(0, colonIndex).trim()
        data = line.slice(colonIndex + 1).trim()
        if (prefix === 'event') {
          // 已经是event格式
          return
        }
      } else {
        data = line
      }
    }

    // 解析JSON数据
    try {
      const parsed = JSON.parse(data)
      console.log(`[SSE] Event: ${event}`, parsed)
      this.emit(event, parsed)
    } catch {
      // 非JSON数据
      console.log(`[SSE] Event: ${event}, raw:`, data)
      this.emit(event, data)
    }
  }

  /**
   * 连接只读的SSE状态流（使用EventSource，适合GET请求）
   */
  connectStatusStream(room: string = '1'): void {
    this.manualClose = false
    const url = `${this.baseUrl}/sse/status/${room}`

    this.eventSource = new EventSource(url)

    this.eventSource.onopen = () => {
      console.log('[SSE] Status stream connected')
      this.emit('connected')
    }

    this.eventSource.onerror = (error) => {
      console.error('[SSE] Status stream error:', error)
      this.emit('error', error)
      // EventSource会自动重连
    }

    // 监听所有事件类型
    this.eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        this.emit('message', data)
      } catch {
        this.emit('message', event.data)
      }
    }

    // 添加特定事件监听
    this.eventSource.addEventListener('status', (event: MessageEvent) => {
      try {
        this.emit('status', JSON.parse(event.data))
      } catch {
        this.emit('status', event.data)
      }
    })

    this.eventSource.addEventListener('heartbeat', (event: MessageEvent) => {
      this.emit('heartbeat', JSON.parse(event.data))
    })
  }

  /**
   * 取消当前请求
   */
  abort(): void {
    this.manualClose = true
    this.abortController?.abort()
    this.close()
  }

  /**
   * 关闭连接
   */
  close(): void {
    this.manualClose = true
    this.abortController?.abort()
    this.eventSource?.close()
    this.eventSource = null
    this.emit('disconnected')
  }

  getConversationId(): string {
    return this.conversationId
  }
}

// 导出便捷函数
export function createChatSSE(baseUrl?: string): SSEClient {
  return new SSEClient(baseUrl)
}

export function createStatusSSE(room: string = '1', baseUrl?: string): SSEClient {
  const client = new SSEClient(baseUrl)
  client.connectStatusStream(room)
  return client
}
