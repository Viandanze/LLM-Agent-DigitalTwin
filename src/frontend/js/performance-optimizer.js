/**
 * Three.js性能优化器
 * 提供自适应LOD、渲染优化、内存管理等功能
 */
class PerformanceOptimizer {
    constructor(renderer, scene, camera) {
        this.renderer = renderer;
        this.scene = scene;
        this.camera = camera;
        
        // 性能状态
        this.stats = {
            fps: 60,
            drawCalls: 0,
            triangles: 0,
            textures: 0,
            geometries: 0,
        };
        
        // FPS计算
        this.frameCount = 0;
        this.lastFPSTime = performance.now();
        this.currentFPS = 60;
        
        // LOD配置
        this.lodConfig = {
            high: { distance: 50, pixelRatio: 2 },
            medium: { distance: 100, pixelRatio: 1 },
            low: { distance: Infinity, pixelRatio: 0.5 },
        };
        
        // 自动优化阈值
        this.autoOptimizeEnabled = true;
        this.fpsThreshold = 30;
        
        // 性能模式
        this.performanceMode = 'balanced'; // 'performance', 'balanced', 'quality'
        
        // 绑定方法
        this._updateStats = this._updateStats.bind(this);
    }
    
    /**
     * 启动性能监控
     */
    start() {
        this._startRenderLoop();
    }
    
    /**
     * 更新LOD
     */
    updateLOD() {
        if (!this.camera) return;
        
        const distance = this.camera.position.length();
        let targetPixelRatio = 1;
        
        // 根据距离选择质量等级
        if (distance > 100) {
            targetPixelRatio = 0.5;
        } else if (distance > 50) {
            targetPixelRatio = 1;
        } else {
            targetPixelRatio = Math.min(2, window.devicePixelRatio);
        }
        
        // 性能模式调整
        if (this.performanceMode === 'performance') {
            targetPixelRatio = Math.min(targetPixelRatio, 1);
        } else if (this.performanceMode === 'quality') {
            targetPixelRatio = Math.min(targetPixelRatio, 2);
        }
        
        // 渐变调整
        const current = this.renderer.getPixelRatio();
        if (Math.abs(current - targetPixelRatio) > 0.1) {
            const newRatio = current + (targetPixelRatio - current) * 0.1;
            this.renderer.setPixelRatio(Math.min(2, newRatio));
        }
    }
    
    /**
     * 启用视锥体裁剪
     */
    enableFrustumCulling() {
        if (!this.scene) return;
        
        this.scene.traverse((object) => {
            if (object.isMesh || object.isLight) {
                object.frustumCulled = true;
            }
        });
    }
    
    /**
     * 优化几何体
     */
    optimizeGeometries() {
        if (!this.scene) return;
        
        const geometries = new Map();
        
        // 合并相同几何体
        this.scene.traverse((object) => {
            if (object.isMesh && object.geometry) {
                const geoKey = this._getGeometryKey(object.geometry);
                if (!geometries.has(geoKey)) {
                    geometries.set(geoKey, []);
                }
                geometries.get(geoKey).push(object);
            }
        });
        
        // 标记可共享的几何体
        geometries.forEach((objects, key) => {
            if (objects.length > 1) {
                objects.forEach(obj => {
                    // 复用相同几何体
                    if (obj !== objects[0]) {
                        obj.geometry = objects[0].geometry;
                    }
                });
            }
        });
    }
    
    /**
     * 获取几何体唯一键
     */
    _getGeometryKey(geometry) {
        const params = geometry.parameters || {};
        return Object.keys(params)
            .sort()
            .map(k => `${k}:${params[k]}`)
            .join('|');
    }
    
    /**
     * 创建实例化网格
     */
    createInstancedMesh(geometry, material, count, positions) {
        const instancedMesh = new THREE.InstancedMesh(geometry, material, count);
        
        const matrix = new THREE.Matrix4();
        const color = new THREE.Color();
        
        for (let i = 0; i < count; i++) {
            // 设置位置
            if (positions && positions[i]) {
                matrix.setPosition(positions[i].x, positions[i].y, positions[i].z);
            } else {
                matrix.setPosition(
                    (Math.random() - 0.5) * 20,
                    0,
                    (Math.random() - 0.5) * 20
                );
            }
            
            // 设置随机颜色
            color.setHex(Math.random() * 0xffffff);
            
            instancedMesh.setMatrixAt(i, matrix);
            instancedMesh.setColorAt(i, color);
        }
        
        instancedMesh.instanceMatrix.needsUpdate = true;
        if (instancedMesh.instanceColor) {
            instancedMesh.instanceColor.needsUpdate = true;
        }
        
        return instancedMesh;
    }
    
    /**
     * 内存使用统计
     */
    getMemoryUsage() {
        if (!this.renderer) return null;
        
        const info = this.renderer.info;
        return {
            geometries: info.memory.geometries,
            textures: info.memory.textures,
            drawCalls: info.render.calls,
            triangles: info.render.triangles,
        };
    }
    
    /**
     * 更新性能统计
     */
    _updateStats() {
        this.frameCount++;
        const now = performance.now();
        const delta = now - this.lastFPSTime;
        
        // 每秒更新一次FPS
        if (delta >= 1000) {
            this.currentFPS = Math.round((this.frameCount * 1000) / delta);
            this.frameCount = 0;
            this.lastFPSTime = now;
            
            // 获取渲染器统计
            if (this.renderer) {
                const info = this.renderer.info;
                this.stats.fps = this.currentFPS;
                this.stats.drawCalls = info.render.calls;
                this.stats.triangles = info.render.triangles;
                this.stats.textures = info.memory.textures;
                this.stats.geometries = info.memory.geometries;
            }
            
            // 自动优化
            if (this.autoOptimizeEnabled && this.currentFPS < this.fpsThreshold) {
                this._triggerPerformanceMode();
            }
        }
        
        // 继续监控
        requestAnimationFrame(this._updateStats);
    }
    
    /**
     * 启动渲染循环
     */
    _startRenderLoop() {
        this._updateStats();
    }
    
    /**
     * 触发性能模式
     */
    _triggerPerformanceMode() {
        console.warn(`[Performance] FPS过低(${this.currentFPS})，启用性能模式`);
        
        // 降低渲染质量
        this.renderer.setPixelRatio(0.5);
        
        // 减少阴影
        this.scene.traverse((object) => {
            if (object.isMesh && object.castShadow) {
                object.castShadow = false;
            }
            if (object.isMesh && object.receiveShadow) {
                object.receiveShadow = false;
            }
        });
        
        // 禁用后处理
        if (this.postProcessing) {
            this.postProcessing.enabled = false;
        }
    }
    
    /**
     * 设置性能模式
     */
    setPerformanceMode(mode) {
        this.performanceMode = mode;
        
        switch (mode) {
            case 'performance':
                this.fpsThreshold = 30;
                this.renderer.setPixelRatio(0.5);
                break;
                
            case 'balanced':
                this.fpsThreshold = 45;
                this.renderer.setPixelRatio(1);
                break;
                
            case 'quality':
                this.fpsThreshold = 60;
                this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
                break;
        }
        
        console.log(`[Performance] 模式切换: ${mode}`);
    }
    
    /**
     * 获取性能报告
     */
    getReport() {
        return {
            fps: this.currentFPS,
            memory: this.getMemoryUsage(),
            renderer: {
                pixelRatio: this.renderer.getPixelRatio(),
                info: this.renderer.info,
            },
            mode: this.performanceMode,
        };
    }
}

/**
 * 性能监控面板
 */
class PerformancePanel {
    constructor(container) {
        this.container = container;
        this.visible = false;
        this.fps = 60;
        this.stats = {};
        
        this._createUI();
    }
    
    _createUI() {
        this.panel = document.createElement('div');
        this.panel.className = 'performance-panel';
        this.panel.innerHTML = `
            <div class="panel-header">
                <span>性能监控</span>
                <button class="close-btn">×</button>
            </div>
            <div class="panel-content">
                <div class="stat-row">
                    <span>FPS:</span>
                    <span id="fps-value">60</span>
                </div>
                <div class="stat-row">
                    <span>Draw Calls:</span>
                    <span id="draw-calls">0</span>
                </div>
                <div class="stat-row">
                    <span>三角形:</span>
                    <span id="triangles">0</span>
                </div>
                <div class="stat-row">
                    <span>几何体:</span>
                    <span id="geometries">0</span>
                </div>
                <div class="stat-row">
                    <span>纹理:</span>
                    <span id="textures">0</span>
                </div>
            </div>
        `;
        
        // 添加样式
        const style = document.createElement('style');
        style.textContent = `
            .performance-panel {
                position: fixed;
                top: 10px;
                right: 10px;
                background: rgba(0, 0, 0, 0.8);
                color: #00ff00;
                padding: 10px;
                border-radius: 8px;
                font-family: monospace;
                font-size: 12px;
                z-index: 1000;
                min-width: 180px;
            }
            .panel-header {
                display: flex;
                justify-content: space-between;
                margin-bottom: 10px;
                padding-bottom: 5px;
                border-bottom: 1px solid #333;
            }
            .close-btn {
                background: none;
                border: none;
                color: #ff0000;
                cursor: pointer;
                font-size: 16px;
            }
            .stat-row {
                display: flex;
                justify-content: space-between;
                margin: 5px 0;
            }
            #fps-value { color: #00ff00; }
            #fps-value.warning { color: #ffff00; }
            #fps-value.danger { color: #ff0000; }
        `;
        
        document.head.appendChild(style);
        document.body.appendChild(this.panel);
        
        // 绑定关闭事件
        this.panel.querySelector('.close-btn').addEventListener('click', () => {
            this.hide();
        });
        
        // 隐藏初始状态
        this.panel.style.display = 'none';
    }
    
    update(optimizer) {
        if (!this.visible) return;
        
        const report = optimizer.getReport();
        
        this.panel.querySelector('#fps-value').textContent = report.fps;
        this.panel.querySelector('#draw-calls').textContent = report.memory.drawCalls;
        this.panel.querySelector('#triangles').textContent = report.memory.triangles;
        this.panel.querySelector('#geometries').textContent = report.memory.geometries;
        this.panel.querySelector('#textures').textContent = report.memory.textures;
        
        // FPS颜色
        const fpsEl = this.panel.querySelector('#fps-value');
        fpsEl.className = report.fps >= 50 ? '' : (report.fps >= 30 ? 'warning' : 'danger');
    }
    
    show() {
        this.visible = true;
        this.panel.style.display = 'block';
    }
    
    hide() {
        this.visible = false;
        this.panel.style.display = 'none';
    }
    
    toggle() {
        if (this.visible) {
            this.hide();
        } else {
            this.show();
        }
    }
}

// 导出
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { PerformanceOptimizer, PerformancePanel };
}
