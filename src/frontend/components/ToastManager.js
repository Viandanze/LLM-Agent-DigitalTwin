/**
 * Toast通知组件
 * 工业级通知系统
 */

class ToastManager {
  constructor() {
    this.container = null
    this.toasts = []
    this.idCounter = 0
    this.init()
  }

  init() {
    // 创建容器
    this.container = document.createElement('div')
    this.container.className = 'toast-container'
    this.container.innerHTML = `
      <style>
        .toast-container {
          position: fixed;
          top: 70px;
          right: 20px;
          display: flex;
          flex-direction: column;
          gap: 8px;
          z-index: 9999;
          pointer-events: none;
        }
        
        .toast {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 12px 16px;
          background: var(--bg-elevated, #2d2d4a);
          border-radius: 12px;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
          min-width: 280px;
          max-width: 400px;
          border-left: 4px solid var(--primary, #00c1d4);
          pointer-events: auto;
          animation: toastIn 0.3s ease;
        }
        
        .toast.success { border-left-color: var(--success, #00b42a); }
        .toast.error { border-left-color: var(--danger, #f53f3f); }
        .toast.warning { border-left-color: var(--warning, #ff7d00); }
        .toast.info { border-left-color: var(--info, #00c1d4); }
        
        .toast-icon {
          font-size: 20px;
          flex-shrink: 0;
        }
        
        .toast-content {
          flex: 1;
        }
        
        .toast-title {
          font-weight: 600;
          margin-bottom: 2px;
          font-size: 14px;
        }
        
        .toast-message {
          font-size: 13px;
          color: rgba(255, 255, 255, 0.7);
        }
        
        .toast-close {
          background: none;
          border: none;
          color: rgba(255, 255, 255, 0.5);
          cursor: pointer;
          font-size: 20px;
          padding: 0;
          line-height: 1;
          transition: color 0.15s ease;
        }
        
        .toast-close:hover {
          color: #fff;
        }
        
        .toast-progress {
          position: absolute;
          bottom: 0;
          left: 0;
          height: 3px;
          background: var(--primary, #00c1d4);
          border-radius: 0 0 12px 12px;
          animation: toastProgress linear forwards;
        }
        
        .toast.success .toast-progress { background: var(--success, #00b42a); }
        .toast.error .toast-progress { background: var(--danger, #f53f3f); }
        .toast.warning .toast-progress { background: var(--warning, #ff7d00); }
        
        @keyframes toastIn {
          from {
            opacity: 0;
            transform: translateX(100%);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }
        
        @keyframes toastOut {
          from {
            opacity: 1;
            transform: translateX(0);
          }
          to {
            opacity: 0;
            transform: translateX(100%);
          }
        }
        
        @keyframes toastProgress {
          from { width: 100%; }
          to { width: 0%; }
        }
      </style>
    `
    document.body.appendChild(this.container)
  }

  show(options) {
    const {
      type = 'info',
      title = '',
      message = '',
      duration = 4000,
      icon = null
    } = options

    const id = ++this.idCounter
    const icons = {
      success: '✓',
      error: '✗',
      warning: '⚠',
      info: 'ℹ'
    }

    const toast = document.createElement('div')
    toast.className = `toast ${type}`
    toast.innerHTML = `
      <span class="toast-icon">${icon || icons[type]}</span>
      <div class="toast-content">
        ${title ? `<div class="toast-title">${title}</div>` : ''}
        <div class="toast-message">${message}</div>
      </div>
      <button class="toast-close">×</button>
      ${duration > 0 ? `<div class="toast-progress" style="animation-duration: ${duration}ms"></div>` : ''}
    `

    // 关闭按钮
    toast.querySelector('.toast-close').addEventListener('click', () => {
      this.remove(id)
    })

    this.container.appendChild(toast)
    this.toasts.push({ id, element: toast })

    // 自动移除
    if (duration > 0) {
      setTimeout(() => {
        this.remove(id)
      }, duration)
    }

    return id
  }

  remove(id) {
    const index = this.toasts.findIndex(t => t.id === id)
    if (index === -1) return

    const toast = this.toasts[index].element
    toast.style.animation = 'toastOut 0.3s ease forwards'
    
    setTimeout(() => {
      toast.remove()
    }, 300)

    this.toasts.splice(index, 1)
  }

  // 快捷方法
  success(message, title = '', duration = 4000) {
    return this.show({ type: 'success', message, title, duration })
  }

  error(message, title = '', duration = 6000) {
    return this.show({ type: 'error', message, title, duration })
  }

  warning(message, title = '', duration = 5000) {
    return this.show({ type: 'warning', message, title, duration })
  }

  info(message, title = '', duration = 4000) {
    return this.show({ type: 'info', message, title, duration })
  }

  clear() {
    this.toasts.forEach(t => t.element.remove())
    this.toasts = []
  }
}

// 创建全局实例
window.showNotification = new ToastManager()
