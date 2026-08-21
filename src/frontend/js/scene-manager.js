/**
 * Three.js场景管理器
 * 修复版：场景切换时正确释放资源，防止内存泄漏
 */
class SceneManager {
    constructor() {
        this.currentScene = null;
        this.currentCamera = null;
        this.currentRenderer = null;
        this.resourceGroups = new Map();  // 跟踪资源组
        this.mqttSubscriptions = new Set();
        this.animationId = null;
        this.isDisposed = false;
    }
    
    /**
     * 初始化Three.js场景
     */
    init(container) {
        if (this.isDisposed) {
            throw new Error('SceneManager已销毁，请重新创建');
        }
        
        // 创建场景
        this.currentScene = new THREE.Scene();
        this.currentScene.background = new THREE.Color(0x1a1a2e);
        
        // 创建相机
        this.currentCamera = new THREE.PerspectiveCamera(
            75,
            container.clientWidth / container.clientHeight,
            0.1,
            1000
        );
        this.currentCamera.position.set(0, 10, 20);
        this.currentCamera.lookAt(0, 0, 0);
        
        // 创建渲染器
        this.currentRenderer = new THREE.WebGLRenderer({
            antialias: true,
            powerPreference: 'high-performance',
            alpha: false,
        });
        this.currentRenderer.setSize(container.clientWidth, container.clientHeight);
        this.currentRenderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        this.currentRenderer.shadowMap.enabled = true;
        this.currentRenderer.shadowMap.type = THREE.PCFSoftShadowMap;
        
        container.appendChild(this.currentRenderer.domElement);
        
        // 添加光照
        this._setupLighting();
        
        // 添加坐标轴辅助
        const axesHelper = new THREE.AxesHelper(50);
        this.currentScene.add(axesHelper);
        
        // 启动渲染循环
        this._startRenderLoop();
        
        // 窗口大小调整
        window.addEventListener('resize', this._onWindowResize.bind(this));
        
        return this.currentScene;
    }
    
    /**
     * 设置基础光照
     */
    _setupLighting() {
        // 环境光
        const ambientLight = new THREE.AmbientLight(0x404040, 0.5);
        this.currentScene.add(ambientLight);
        
        // 主方向光
        const mainLight = new THREE.DirectionalLight(0xffffff, 1);
        mainLight.position.set(10, 20, 10);
        mainLight.castShadow = true;
        mainLight.shadow.mapSize.width = 2048;
        mainLight.shadow.mapSize.height = 2048;
        mainLight.shadow.camera.near = 0.5;
        mainLight.shadow.camera.far = 50;
        this.currentScene.add(mainLight);
        
        // 补光
        const fillLight = new THREE.DirectionalLight(0xffffff, 0.3);
        fillLight.position.set(-10, 10, -10);
        this.currentScene.add(fillLight);
    }
    
    /**
     * 切换场景
     */
    async switchScene(sceneName) {
        const previousScene = this.currentScene;
        const previousObjects = previousScene ? [...previousScene.children] : [];
        
        try {
            // 1. 清理旧场景资源
            await this.cleanupScene();
            
            // 2. 加载新场景
            const sceneConfig = SCENE_CONFIGS[sceneName];
            if (!sceneConfig) {
                throw new Error(`场景配置不存在: ${sceneName}`);
            }
            
            // 加载新场景对象
            await this._loadSceneObjects(sceneConfig);
            
            // 3. 更新相机
            this.updateCamera(sceneConfig.camera);
            
            // 4. 重新订阅MQTT
            this.resubscribeMQTT(sceneConfig.topics);
            
            console.log(`场景切换成功: ${sceneName}`);
            
        } catch (error) {
            // 回退到旧场景
            console.error('场景切换失败，回退到之前状态:', error);
            if (previousObjects.length > 0) {
                previousObjects.forEach(obj => this.currentScene.add(obj));
            }
            throw error;
        }
    }
    
    /**
     * 加载场景对象
     */
    async _loadSceneObjects(config) {
        const loadingManager = new THREE.LoadingManager();
        
        // 根据配置创建车间
        if (config.rooms) {
            for (const roomConfig of config.rooms) {
                await this._createRoom(roomConfig);
            }
        }
        
        // 添加地面
        this._createGround();
    }
    
    /**
     * 创建车间
     */
    async _createRoom(config) {
        const { id, name, position, size } = config;
        
        // 车间主体
        const geometry = new THREE.BoxGeometry(size.width, size.height, size.depth);
        const edges = new THREE.EdgesGeometry(geometry);
        const line = new THREE.LineSegments(
            edges,
            new THREE.LineBasicMaterial({ color: 0x00ffff })
        );
        line.position.set(position.x, position.y, position.z);
        line.userData = { roomId: id, type: 'room-frame' };
        this.currentScene.add(line);
        
        // 设备标注
        this._createDeviceMarker(id, position, name);
    }
    
    /**
     * 创建设备标注
     */
    _createDeviceMarker(roomId, position, roomName) {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        canvas.width = 256;
        canvas.height = 64;
        
        ctx.fillStyle = '#00ffff';
        ctx.font = 'bold 24px Arial';
        ctx.fillText(roomName, 10, 40);
        
        const texture = new THREE.CanvasTexture(canvas);
        const spriteMaterial = new THREE.SpriteMaterial({ 
            map: texture,
            transparent: true,
        });
        const sprite = new THREE.Sprite(spriteMaterial);
        sprite.position.set(position.x, position.y + 3, position.z);
        sprite.scale.set(4, 1, 1);
        sprite.userData = { roomId, type: 'label' };
        
        this.currentScene.add(sprite);
    }
    
    /**
     * 创建地面
     */
    _createGround() {
        const geometry = new THREE.PlaneGeometry(100, 100);
        const material = new THREE.MeshStandardMaterial({
            color: 0x222222,
            roughness: 0.8,
        });
        const ground = new THREE.Mesh(geometry, material);
        ground.rotation.x = -Math.PI / 2;
        ground.position.y = -0.1;
        ground.receiveShadow = true;
        ground.userData = { type: 'ground' };
        
        this.currentScene.add(ground);
    }
    
    /**
     * 更新相机
     */
    updateCamera(config) {
        if (!this.currentCamera || !config) return;
        
        const { position, lookAt } = config;
        
        if (position) {
            this.currentCamera.position.set(position.x, position.y, position.z);
        }
        
        if (lookAt) {
            this.currentCamera.lookAt(lookAt.x, lookAt.y, lookAt.z);
        }
    }
    
    /**
     * 重新订阅MQTT主题
     */
    resubscribeMQTT(topics) {
        // 清空旧订阅
        this.mqttSubscriptions.clear();
        
        // 订阅新主题
        if (topics && window.mqttBridge) {
            topics.forEach(topic => {
                window.mqttBridge.subscribe(topic, (data) => {
                    this.onDeviceUpdate(data);
                });
                this.mqttSubscriptions.add(topic);
            });
        }
    }
    
    /**
     * 设备状态更新回调
     */
    onDeviceUpdate(data) {
        // 找到对应的设备对象并更新
        const deviceId = data.deviceId || data.device_id;
        const obj = this.currentScene.getObjectByName(`device-${deviceId}`);
        
        if (obj && obj.userData) {
            // 根据设备类型更新外观
            if (data.power !== undefined) {
                obj.material.color.setHex(data.power ? 0x00ff00 : 0xff0000);
            }
            if (data.brightness !== undefined) {
                const brightness = data.brightness / 100;
                obj.material.opacity = 0.3 + brightness * 0.7;
            }
        }
    }
    
    /**
     * 清理场景资源
     */
    async cleanupScene() {
        if (!this.currentScene) return;
        
        console.log('开始清理场景资源...');
        
        const toDispose = [];
        
        // 1. 收集需要释放的对象
        this.currentScene.traverse((object) => {
            // 几何体
            if (object.geometry) {
                toDispose.push(object.geometry);
            }
            
            // 材质
            if (object.material) {
                if (Array.isArray(object.material)) {
                    object.material.forEach(m => {
                        if (m) toDispose.push(m);
                    });
                } else {
                    toDispose.push(object.material);
                }
            }
            
            // 纹理
            if (object.material && object.material.map) {
                toDispose.push(object.material.map);
            }
        });
        
        // 2. 释放几何体
        const geometries = new Set();
        const materials = new Set();
        const textures = new Set();
        
        toDispose.forEach(obj => {
            if (obj instanceof THREE.BufferGeometry) {
                geometries.add(obj);
            } else if (obj instanceof THREE.Material) {
                materials.add(obj);
                // 收集材质关联的纹理
                for (const key of Object.keys(obj)) {
                    if (obj[key] instanceof THREE.Texture) {
                        textures.add(obj[key]);
                    }
                }
            } else if (obj instanceof THREE.Texture) {
                textures.add(obj);
            }
        });
        
        // 3. 释放资源
        geometries.forEach(g => g.dispose());
        materials.forEach(m => m.dispose());
        textures.forEach(t => {
            t.dispose();
        });
        
        console.log(`已清理: ${geometries.size}个几何体, ${materials.size}个材质, ${textures.size}个纹理`);
        
        // 4. 清空场景
        while (this.currentScene.children.length > 0) {
            this.currentScene.remove(this.currentScene.children[0]);
        }
        
        // 5. 清理MQTT订阅
        this.mqttSubscriptions.clear();
        
        // 6. 清理缓存
        this.resourceGroups.clear();
        
        console.log('场景资源清理完成');
    }
    
    /**
     * 启动渲染循环
     */
    _startRenderLoop() {
        const animate = () => {
            if (this.isDisposed) return;
            
            this.animationId = requestAnimationFrame(animate);
            
            // 更新控制器
            if (this.controls) {
                this.controls.update();
            }
            
            // 渲染场景
            if (this.currentRenderer && this.currentScene && this.currentCamera) {
                this.currentRenderer.render(this.currentScene, this.currentCamera);
            }
        };
        
        animate();
    }
    
    /**
     * 窗口大小调整
     */
    _onWindowResize() {
        if (!this.currentCamera || !this.currentRenderer) return;
        
        const container = this.currentRenderer.domElement.parentElement;
        if (!container) return;
        
        this.currentCamera.aspect = container.clientWidth / container.clientHeight;
        this.currentCamera.updateProjectionMatrix();
        this.currentRenderer.setSize(container.clientWidth, container.clientHeight);
    }
    
    /**
     * 添加OrbitControls
     */
    addOrbitControls() {
        if (typeof THREE.OrbitControls !== 'undefined') {
            this.controls = new THREE.OrbitControls(
                this.currentCamera,
                this.currentRenderer.domElement
            );
            this.controls.enableDamping = true;
            this.controls.dampingFactor = 0.05;
            this.controls.screenSpacePanning = false;
            this.controls.minDistance = 5;
            this.controls.maxDistance = 100;
        }
    }
    
    /**
     * 获取渲染统计信息
     */
    getStats() {
        if (!this.currentRenderer) return null;
        
        const info = this.currentRenderer.info;
        return {
            drawCalls: info.render.calls,
            triangles: info.render.triangles,
            geometries: info.memory.geometries,
            textures: info.memory.textures,
            fps: this._fps || 60,
        };
    }
    
    /**
     * 销毁场景管理器
     */
    dispose() {
        this.isDisposed = true;
        
        // 停止渲染循环
        if (this.animationId) {
            cancelAnimationFrame(this.animationId);
        }
        
        // 清理场景
        this.cleanupScene();
        
        // 销毁渲染器
        if (this.currentRenderer) {
            this.currentRenderer.dispose();
            if (this.currentRenderer.domElement.parentElement) {
                this.currentRenderer.domElement.parentElement.removeChild(
                    this.currentRenderer.domElement
                );
            }
        }
        
        // 清理控制器
        if (this.controls) {
            this.controls.dispose();
        }
        
        // 移除事件监听
        window.removeEventListener('resize', this._onWindowResize);
        
        // 清空引用
        this.currentScene = null;
        this.currentCamera = null;
        this.currentRenderer = null;
        this.controls = null;
        
        console.log('SceneManager已销毁');
    }
}

// 场景配置
const SCENE_CONFIGS = {
    workshop: {
        name: '工厂车间',
        camera: {
            position: { x: 0, y: 15, z: 30 },
            lookAt: { x: 0, y: 0, z: 0 },
        },
        rooms: [
            { id: '1', name: '1号车间', position: { x: -15, y: 2, z: 0 }, size: { width: 10, height: 6, depth: 10 } },
            { id: '2', name: '2号车间', position: { x: 0, y: 2, z: 0 }, size: { width: 10, height: 6, depth: 10 } },
            { id: '3', name: '3号车间', position: { x: 15, y: 2, z: 0 }, size: { width: 10, height: 6, depth: 10 } },
        ],
        topics: ['factory/+/device/+/state'],
    },
    warehouse: {
        name: '仓库',
        camera: {
            position: { x: 0, y: 20, z: 40 },
            lookAt: { x: 0, y: 0, z: 0 },
        },
        rooms: [
            { id: 'storage', name: '主仓库', position: { x: 0, y: 3, z: 0 }, size: { width: 20, height: 6, depth: 15 } },
        ],
        topics: ['warehouse/+/device/+/state'],
    },
    server_room: {
        name: '机房',
        camera: {
            position: { x: 10, y: 15, z: 20 },
            lookAt: { x: 0, y: 0, z: 0 },
        },
        rooms: [
            { id: 'rack1', name: '机柜区1', position: { x: -8, y: 2, z: 0 }, size: { width: 8, height: 4, depth: 8 } },
            { id: 'rack2', name: '机柜区2', position: { x: 8, y: 2, z: 0 }, size: { width: 8, height: 4, depth: 8 } },
        ],
        topics: ['server_room/+/device/+/state'],
    },
};

// 导出
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { SceneManager, SCENE_CONFIGS };
}
