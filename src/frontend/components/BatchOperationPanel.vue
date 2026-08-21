<template>
  <div class="batch-operation-panel">
    <div class="panel-header">
      <h3>批量操作</h3>
      <button class="help-btn" @click="$emit('show-help')" title="帮助">?</button>
    </div>
    
    <!-- 快捷场景按钮 -->
    <div class="quick-scenes">
      <div class="section-title">快捷场景</div>
      <div class="scene-grid">
        <button
          v-for="scene in presetScenes"
          :key="scene.scene_id"
          class="scene-btn"
          :style="{ '--accent': scene.color }"
          @click="executeScene(scene)"
          :disabled="executing || !scene.enabled"
        >
          <span class="scene-icon">{{ scene.icon }}</span>
          <span class="scene-name">{{ scene.name }}</span>
        </button>
      </div>
    </div>
    
    <!-- 自定义批量操作 -->
    <div class="custom-batch">
      <div class="section-title">自然语言控制</div>
      <textarea
        v-model="customCommand"
        placeholder="输入指令，如：关闭所有车间的空调"
        rows="3"
        :disabled="executing"
      ></textarea>
      <div class="command-actions">
        <button 
          class="execute-btn"
          @click="executeCustomCommand"
          :disabled="!customCommand.trim() || executing"
        >
          {{ executing ? '执行中...' : '执行' }}
        </button>
        <button 
          class="preview-btn"
          @click="previewCommand"
          :disabled="!customCommand.trim() || executing"
        >
          预览
        </button>
      </div>
    </div>
    
    <!-- 执行进度 -->
    <div v-if="currentBatch" class="batch-progress">
      <div class="progress-header">
        <span class="batch-name">{{ currentBatch.name }}</span>
        <span class="batch-status" :class="currentBatch.status">
          {{ getStatusLabel(currentBatch.status) }}
        </span>
      </div>
      
      <div class="progress-bar-container">
        <div 
          class="progress-bar"
          :style="{ width: progressPercent + '%' }"
          :class="currentBatch.status"
        ></div>
      </div>
      
      <div class="progress-stats">
        <span>成功: {{ currentBatch.success_count }}</span>
        <span>失败: {{ currentBatch.failed_count }}</span>
        <span>成功率: {{ successRate }}%</span>
      </div>
      
      <!-- 操作结果列表 -->
      <div v-if="currentBatch.results && currentBatch.results.length > 0" class="operation-list">
        <div
          v-for="result in currentBatch.results"
          :key="result.operation_id"
          class="operation-item"
          :class="result.status"
        >
          <span class="device-icon">{{ getDeviceIcon(result.device_type) }}</span>
          <span class="device-id">{{ result.device_id }}</span>
          <span class="action-name">{{ result.action }}</span>
          <span class="status-badge" :class="result.status">
            {{ result.status === 'success' ? '✓' : result.status === 'failed' ? '✗' : '⏳' }}
          </span>
        </div>
      </div>
    </div>
    
    <!-- 预览弹窗 -->
    <div v-if="showPreview && previewData" class="preview-modal">
      <div class="preview-content">
        <h4>执行预览</h4>
        <p class="preview-summary">将执行 {{ previewData.operation_count }} 个操作</p>
        <div class="preview-operations">
          <div
            v-for="(op, idx) in previewData.operations"
            :key="idx"
            class="preview-op"
          >
            <span class="op-device">{{ op.device_id || op.device_selector }}</span>
            <span class="op-arrow">→</span>
            <span class="op-action">{{ op.action }}
              <template v-if="op.params && Object.keys(op.params).length">
                ({{ formatParams(op.params) }})
              </template>
            </span>
          </div>
        </div>
        <div class="preview-actions">
          <button @click="showPreview = false">取消</button>
          <button class="confirm-btn" @click="confirmPreview">确认执行</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { mqttClient } from '@/mqtt/client'
import { batchApi, scenesApi } from '@/api'

interface Scene {
  scene_id: string
  name: string
  icon: string
  color: string
  enabled: boolean
  trigger_type: string
}

interface BatchResult {
  batch_id: string
  name: string
  status: string
  total_operations: number
  success_count: number
  failed_count: number
  results: Array<{
    operation_id: string
    device_id: string
    device_type: string
    action: string
    status: string
  }>
}

const presetScenes = ref<Scene[]>([])
const customCommand = ref('')
const executing = ref(false)
const currentBatch = ref<BatchResult | null>(null)
const showPreview = ref(false)
const previewData = ref<{ operation_count: number; operations: any[] } | null>(null)

const progressPercent = computed(() => {
  if (!currentBatch.value) return 0
  const total = currentBatch.value.success_count + currentBatch.value.failed_count
  return (total / currentBatch.value.total_operations) * 100
})

const successRate = computed(() => {
  if (!currentBatch.value) return 0
  if (currentBatch.value.total_operations === 0) return 0
  return Math.round((currentBatch.value.success_count / currentBatch.value.total_operations) * 100)
})

onMounted(async () => {
  // 加载预定义场景
  try {
    const scenes = await scenesApi.list()
    presetScenes.value = scenes.scenes
  } catch (e) {
    console.error('Failed to load scenes:', e)
  }
  
  // 订阅批量操作进度
  if (mqttClient) {
    mqttClient.subscribe('batch/*', (topic, payload) => {
      if (currentBatch.value && payload.batch_id === currentBatch.value.batch_id) {
        currentBatch.value = { ...currentBatch.value, ...payload }
      }
    })
  }
})

function getStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    'pending': '等待中',
    'running': '执行中',
    'success': '成功',
    'failed': '失败',
    'partial': '部分成功',
    'rolled_back': '已回滚'
  }
  return labels[status] || status
}

function getDeviceIcon(deviceType: string): string {
  const icons: Record<string, string> = {
    'ac': '❄️',
    'light': '💡',
    'sensor': '📊',
    'valve': '🔧',
    'default': '📦'
  }
  return icons[deviceType] || icons.default
}

function formatParams(params: Record<string, any>): string {
  return Object.entries(params)
    .map(([k, v]) => `${k}: ${v}`)
    .join(', ')
}

async function executeScene(scene: Scene) {
  executing.value = true
  try {
    const result = await scenesApi.execute(scene.scene_id)
    currentBatch.value = {
      batch_id: result.batch_id || scene.scene_id,
      name: scene.name,
      status: 'running',
      total_operations: result.summary?.total || 0,
      success_count: 0,
      failed_count: 0,
      results: []
    }
  } catch (e) {
    console.error('Failed to execute scene:', e)
  } finally {
    executing.value = false
  }
}

async function previewCommand() {
  try {
    const result = await batchApi.previewNaturalLanguage(customCommand.value)
    previewData.value = result
    showPreview.value = true
  } catch (e) {
    console.error('Failed to preview command:', e)
  }
}

async function confirmPreview() {
  showPreview.value = false
  await executeCustomCommand()
}

async function executeCustomCommand() {
  if (!customCommand.value.trim()) return
  
  executing.value = true
  try {
    const response = await batchApi.executeNaturalLanguage(customCommand.value)
    currentBatch.value = {
      ...response,
      results: []
    }
    
    // 订阅进度更新
    if (mqttClient) {
      mqttClient.subscribe(`batch:${response.batch_id}`, (topic, payload) => {
        currentBatch.value = { ...currentBatch.value!, ...payload }
        if (payload.results) {
          currentBatch.value!.results = payload.results
        }
      })
    }
    
    customCommand.value = ''
  } catch (e) {
    console.error('Failed to execute command:', e)
  } finally {
    executing.value = false
  }
}
</script>

<style scoped>
.batch-operation-panel {
  background: #1e1e2e;
  border-radius: 12px;
  padding: 16px;
  color: #fff;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.panel-header h3 {
  margin: 0;
  font-size: 18px;
}

.help-btn {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #3a3a4a;
  border: none;
  color: #fff;
  cursor: pointer;
}

.section-title {
  font-size: 12px;
  color: #888;
  margin-bottom: 8px;
  text-transform: uppercase;
}

.quick-scenes {
  margin-bottom: 20px;
}

.scene-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.scene-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 8px;
  border: none;
  border-radius: 8px;
  background: var(--accent);
  color: #fff;
  cursor: pointer;
  transition: transform 0.2s, opacity 0.2s;
}

.scene-btn:hover:not(:disabled) {
  transform: translateY(-2px);
}

.scene-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.scene-icon {
  font-size: 24px;
  margin-bottom: 4px;
}

.scene-name {
  font-size: 11px;
  text-align: center;
}

.custom-batch textarea {
  width: 100%;
  padding: 12px;
  border: 1px solid #3a3a4a;
  border-radius: 8px;
  background: #2a2a3a;
  color: #fff;
  font-size: 14px;
  resize: none;
  margin-bottom: 8px;
}

.custom-batch textarea:focus {
  outline: none;
  border-color: #4a9eff;
}

.command-actions {
  display: flex;
  gap: 8px;
}

.execute-btn, .preview-btn {
  flex: 1;
  padding: 10px;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-weight: 500;
}

.execute-btn {
  background: #4a9eff;
  color: #fff;
}

.preview-btn {
  background: #3a3a4a;
  color: #fff;
}

.execute-btn:disabled, .preview-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.batch-progress {
  margin-top: 20px;
  padding: 16px;
  background: #2a2a3a;
  border-radius: 8px;
}

.progress-header {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
}

.batch-status {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
}

.batch-status.running { background: #4a9eff; }
.batch-status.success { background: #4CAF50; }
.batch-status.failed { background: #F44336; }

.progress-bar-container {
  height: 8px;
  background: #1e1e2e;
  border-radius: 4px;
  overflow: hidden;
}

.progress-bar {
  height: 100%;
  background: #4a9eff;
  transition: width 0.3s;
}

.progress-bar.success { background: #4CAF50; }
.progress-bar.failed { background: #F44336; }

.progress-stats {
  display: flex;
  justify-content: space-around;
  margin-top: 8px;
  font-size: 12px;
  color: #888;
}

.operation-list {
  margin-top: 12px;
  max-height: 200px;
  overflow-y: auto;
}

.operation-item {
  display: flex;
  align-items: center;
  padding: 8px;
  border-radius: 4px;
  margin-bottom: 4px;
  background: #1e1e2e;
  font-size: 13px;
}

.operation-item .device-id {
  flex: 1;
  margin-left: 8px;
}

.operation-item .action-name {
  color: #888;
  margin-right: 8px;
}

.operation-item.success .status-badge { color: #4CAF50; }
.operation-item.failed .status-badge { color: #F44336; }

.preview-modal {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0,0,0,0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.preview-content {
  background: #2a2a3a;
  padding: 24px;
  border-radius: 12px;
  max-width: 500px;
  width: 90%;
  max-height: 80vh;
  overflow-y: auto;
}

.preview-content h4 {
  margin: 0 0 16px;
}

.preview-summary {
  color: #888;
  margin-bottom: 16px;
}

.preview-operations {
  max-height: 300px;
  overflow-y: auto;
}

.preview-op {
  padding: 8px;
  background: #1e1e2e;
  border-radius: 4px;
  margin-bottom: 8px;
  font-size: 13px;
}

.preview-op .op-device {
  color: #4a9eff;
}

.preview-op .op-action {
  color: #4CAF50;
}

.preview-actions {
  display: flex;
  gap: 8px;
  margin-top: 16px;
}

.preview-actions button {
  flex: 1;
  padding: 10px;
  border: none;
  border-radius: 8px;
  cursor: pointer;
}

.preview-actions button:first-child {
  background: #3a3a4a;
  color: #fff;
}

.preview-actions .confirm-btn {
  background: #4a9eff;
  color: #fff;
}
</style>
