/**
 * Web Worker - MQTT消息处理
 * 目的：将MQTT消息解析从主线程移到Web Worker，减少主线程阻塞
 */

// 消息缓存
const messageBuffer = [];
const BATCH_SIZE = 10;
const BATCH_INTERVAL = 100; // ms

// 处理单个消息
function processMessage(data) {
    try {
        const parsed = typeof data === 'string' ? JSON.parse(data) : data;
        
        // 数据标准化
        const normalized = {
            deviceId: parsed.device_id || parsed.deviceId || extractDeviceId(parsed.topic),
            type: parsed.type || parsed.device_type,
            value: parsed.value ?? parsed.state,
            timestamp: parsed.timestamp || Date.now(),
            room: parsed.room || extractRoom(parsed.topic),
            metadata: parsed.metadata || {},
        };
        
        // 数据验证
        if (normalized.deviceId === undefined) {
            return null;
        }
        
        // 数据清洗
        if (typeof normalized.value === 'object') {
            // 扁平化嵌套对象
            normalized.value = flattenObject(normalized.value);
        }
        
        return normalized;
        
    } catch (error) {
        postMessage({
            type: 'error',
            message: error.message,
            originalData: data,
        });
        return null;
    }
}

// 从topic提取设备ID
function extractDeviceId(topic) {
    if (!topic) return undefined;
    const parts = topic.split('/');
    // factory/1/device/ac_1/state -> ac_1
    if (parts.length >= 4) {
        return parts[3];
    }
    return parts[parts.length - 2];
}

// 从topic提取房间
function extractRoom(topic) {
    if (!topic) return undefined;
    const parts = topic.split('/');
    return parts[1];
}

// 扁平化对象
function flattenObject(obj, prefix = '') {
    const result = {};
    
    for (const [key, value] of Object.entries(obj)) {
        const newKey = prefix ? `${prefix}.${key}` : key;
        
        if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
            Object.assign(result, flattenObject(value, newKey));
        } else {
            result[newKey] = value;
        }
    }
    
    return result;
}

// 批量处理消息
function processBatch(messages) {
    const results = [];
    const errors = [];
    
    for (const msg of messages) {
        const processed = processMessage(msg);
        if (processed) {
            results.push(processed);
        }
    }
    
    // 按时间戳排序
    results.sort((a, b) => a.timestamp - b.timestamp);
    
    // 计算统计信息
    const stats = {
        total: messages.length,
        processed: results.length,
        errors: errors.length,
        timeRange: results.length > 0 ? {
            start: results[0].timestamp,
            end: results[results.length - 1].timestamp,
        } : null,
    };
    
    return { results, stats, errors };
}

// 消息统计
const messageStats = {
    total: 0,
    processed: 0,
    errors: 0,
    lastUpdate: Date.now(),
};

// 定期统计重置
setInterval(() => {
    const now = Date.now();
    const interval = now - messageStats.lastUpdate;
    
    postMessage({
        type: 'stats',
        data: {
            ...messageStats,
            rate: Math.round(messageStats.total / (interval / 1000) * 100) / 100,
        },
    });
    
    // 重置计数器
    messageStats.total = 0;
    messageStats.processed = 0;
    messageStats.errors = 0;
    messageStats.lastUpdate = now;
}, 60000); // 每分钟报告一次

// 消息队列
let messageQueue = [];
let batchTimer = null;

function queueMessage(data) {
    messageQueue.push(data);
    messageStats.total++;
    
    // 达到批量大小时立即处理
    if (messageQueue.length >= BATCH_SIZE) {
        flushQueue();
    } else if (!batchTimer) {
        // 设置延迟刷新
        batchTimer = setTimeout(flushQueue, BATCH_INTERVAL);
    }
}

function flushQueue() {
    if (batchTimer) {
        clearTimeout(batchTimer);
        batchTimer = null;
    }
    
    if (messageQueue.length === 0) return;
    
    const messages = messageQueue;
    messageQueue = [];
    
    const { results, stats, errors } = processBatch(messages);
    
    messageStats.processed += results.length;
    messageStats.errors += errors.length;
    
    if (results.length > 0) {
        // 使用Transferable对象高效传输大数据
        const transferable = results.map(r => {
            // 创建可转移的对象
            return r;
        });
        
        postMessage({
            type: 'batch_processed',
            data: transferable,
            stats: stats,
        });
    }
}

// 消息监听
self.onmessage = function(e) {
    const { type, data } = e.data;
    
    switch (type) {
        case 'mqtt_message':
            queueMessage(data);
            break;
            
        case 'mqtt_message_raw':
            // 原始消息，直接处理
            const processed = processMessage(data);
            if (processed) {
                messageStats.processed++;
                postMessage({
                    type: 'processed_message',
                    data: processed,
                });
            } else {
                messageStats.errors++;
            }
            break;
            
        case 'mqtt_batch':
            const { results, stats } = processBatch(data.messages);
            messageStats.processed += results.length;
            
            if (results.length > 0) {
                postMessage({
                    type: 'processed_batch',
                    data: results,
                    stats: stats,
                });
            }
            break;
            
        case 'flush':
            flushQueue();
            break;
            
        case 'get_stats':
            postMessage({
                type: 'stats',
                data: messageStats,
            });
            break;
            
        case 'configure':
            // 动态配置
            if (data.batchSize) BATCH_SIZE = data.batchSize;
            if (data.batchInterval) BATCH_INTERVAL = data.batchInterval;
            break;
            
        default:
            console.warn('Unknown message type:', type);
    }
};

// 发送就绪消息
postMessage({ type: 'ready' });

console.log('[MQTT Worker] Initialized');
