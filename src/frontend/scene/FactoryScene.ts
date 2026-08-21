import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { DeviceState, DeviceType } from '../interfaces/device'

export class FactoryScene {
  private scene: THREE.Scene
  private camera: THREE.PerspectiveCamera
  private renderer: THREE.WebGLRenderer
  private controls: OrbitControls
  private devices: Map<string, DeviceManager> = new Map()
  private animationId: number = 0

  constructor(container: HTMLElement) {
    // 1. 创建场景
    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(0x1a1a2e)
    this.scene.fog = new THREE.Fog(0x1a1a2e, 20, 50)

    // 2. 创建相机
    this.camera = new THREE.PerspectiveCamera(
      60,
      container.clientWidth / container.clientHeight,
      0.1,
      1000
    )
    this.camera.position.set(15, 12, 15)

    // 3. 创建渲染器
    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true
    })
    this.renderer.setSize(container.clientWidth, container.clientHeight)
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.2
    container.appendChild(this.renderer.domElement)

    // 4. 相机控制
    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.enableDamping = true
    this.controls.dampingFactor = 0.05
    this.controls.minDistance = 5
    this.controls.maxDistance = 50
    this.controls.maxPolarAngle = Math.PI / 2

    // 5. 初始化
    this.initLighting()
    this.buildFactory()
    this.createDevices()
    this.setupResize(container)
    this.animate()
  }

  private initLighting(): void {
    // 环境光
    const ambient = new THREE.AmbientLight(0x404060, 0.4)
    this.scene.add(ambient)

    // 主光源 - 模拟天窗阳光
    const mainLight = new THREE.DirectionalLight(0xffffff, 1.2)
    mainLight.position.set(10, 20, 10)
    mainLight.castShadow = true
    mainLight.shadow.mapSize.width = 2048
    mainLight.shadow.mapSize.height = 2048
    mainLight.shadow.camera.near = 0.5
    mainLight.shadow.camera.far = 50
    mainLight.shadow.camera.left = -20
    mainLight.shadow.camera.right = 20
    mainLight.shadow.camera.top = 20
    mainLight.shadow.camera.bottom = -20
    this.scene.add(mainLight)

    // 补光
    const fillLight = new THREE.DirectionalLight(0x8888ff, 0.3)
    fillLight.position.set(-5, 10, -5)
    this.scene.add(fillLight)

    // 半球光
    const hemiLight = new THREE.HemisphereLight(0x87ceeb, 0x444444, 0.5)
    this.scene.add(hemiLight)
  }

  private buildFactory(): void {
    // 地面
    const floorGeometry = new THREE.PlaneGeometry(30, 20)
    const floorMaterial = new THREE.MeshStandardMaterial({
      color: 0x2a2a3e,
      roughness: 0.8,
      metalness: 0.2
    })
    const floor = new THREE.Mesh(floorGeometry, floorMaterial)
    floor.rotation.x = -Math.PI / 2
    floor.receiveShadow = true
    this.scene.add(floor)

    // 网格线
    const gridHelper = new THREE.GridHelper(30, 30, 0x3a3a5e, 0x2a2a4e)
    gridHelper.position.y = 0.01
    this.scene.add(gridHelper)

    // 创建3个车间区域
    for (let i = 1; i <= 3; i++) {
      this.createWorkshop(i)
    }
  }

  private createWorkshop(roomNum: number): void {
    const xOffset = (roomNum - 2) * 8

    // 车间地面标识
    const workshopFloor = new THREE.Mesh(
      new THREE.PlaneGeometry(6, 16),
      new THREE.MeshStandardMaterial({
        color: 0x3a3a5e,
        roughness: 0.7,
        transparent: true,
        opacity: 0.5
      })
    )
    workshopFloor.rotation.x = -Math.PI / 2
    workshopFloor.position.set(xOffset, 0.02, 0)
    this.scene.add(workshopFloor)

    // 车间标签
    const canvas = document.createElement('canvas')
    canvas.width = 256
    canvas.height = 64
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = '#ffffff'
    ctx.font = 'bold 40px Arial'
    ctx.textAlign = 'center'
    ctx.fillText(`Workshop ${roomNum}`, 128, 45)

    const texture = new THREE.CanvasTexture(canvas)
    const spriteMaterial = new THREE.SpriteMaterial({
      map: texture,
      transparent: true
    })
    const sprite = new THREE.Sprite(spriteMaterial)
    sprite.position.set(xOffset, 5, -7)
    sprite.scale.set(4, 1, 1)
    this.scene.add(sprite)

    // 墙面
    const wallMaterial = new THREE.MeshStandardMaterial({
      color: 0x4a4a6e,
      transparent: true,
      opacity: 0.3,
      side: THREE.DoubleSide
    })

    // 后墙
    const backWall = new THREE.Mesh(
      new THREE.BoxGeometry(6, 6, 0.2),
      wallMaterial
    )
    backWall.position.set(xOffset, 3, -8)
    this.scene.add(backWall)

    // 侧墙（仅两侧最外侧）
    if (roomNum === 1 || roomNum === 3) {
      const sideWall = new THREE.Mesh(
        new THREE.BoxGeometry(0.2, 6, 16),
        wallMaterial
      )
      sideWall.position.set(xOffset + (roomNum === 1 ? -3 : 3), 3, 0)
      this.scene.add(sideWall)
    }
  }

  private createDevices(): void {
    // 1号车间
    this.devices.set('ac_1', new AirConditionerManager(this.scene, 'ac_1', 1, { x: -7, y: 4, z: -6 }))
    this.devices.set('sensor_1', new SensorManager(this.scene, 'sensor_1', 1, { x: -7, y: 3, z: -4 }, DeviceType.SENSOR_TEMP_HUMID))

    // 2号车间
    this.devices.set('ac_2', new AirConditionerManager(this.scene, 'ac_2', 2, { x: 0, y: 4, z: -6 }))
    this.devices.set('light_2', new LightManager(this.scene, 'light_2', 2, { x: 0, y: 5, z: 0 }))
    this.devices.set('sensor_2', new SensorManager(this.scene, 'sensor_2', 2, { x: 0, y: 3, z: -4 }, DeviceType.SENSOR_TEMP_HUMID))

    // 3号车间
    this.devices.set('ac_3', new AirConditionerManager(this.scene, 'ac_3', 3, { x: 7, y: 4, z: -6 }))
    this.devices.set('light_3', new LightManager(this.scene, 'light_3', 3, { x: 7, y: 5, z: 0 }))
    this.devices.set('ultrasonic_3', new SensorManager(this.scene, 'ultrasonic_3', 3, { x: 7, y: 2, z: 2 }, DeviceType.SENSOR_ULTRASONIC))
  }

  // 公开API
  public updateDeviceState(deviceId: string, state: Partial<DeviceState>): void {
    const device = this.devices.get(deviceId)
    if (device) {
      device.updateState(state)
    }
  }

  public getDeviceState(deviceId: string): DeviceState | undefined {
    return this.devices.get(deviceId)?.getState()
  }

  public getAllDevices(): DeviceState[] {
    return Array.from(this.devices.values()).map(d => d.getState())
  }

  public focusDevice(deviceId: string): void {
    const device = this.devices.get(deviceId)
    if (device) {
      const target = device.mesh.position.clone()
      this.controls.target.copy(target)
    }
  }

  public getScene(): THREE.Scene {
    return this.scene
  }

  private setupResize(container: HTMLElement): void {
    window.addEventListener('resize', () => {
      this.camera.aspect = container.clientWidth / container.clientHeight
      this.camera.updateProjectionMatrix()
      this.renderer.setSize(container.clientWidth, container.clientHeight)
    })
  }

  private animate(): void {
    this.animationId = requestAnimationFrame(() => this.animate())
    this.controls.update()
    this.renderer.render(this.scene, this.camera)
  }

  public dispose(): void {
    cancelAnimationFrame(this.animationId)
    this.renderer.dispose()
  }
}

// ============ 设备管理器基类 ============
abstract class DeviceManager {
  protected scene: THREE.Scene
  protected mesh: THREE.Group
  protected type: DeviceType
  protected id: string
  protected room: number
  protected state: DeviceState

  constructor(
    scene: THREE.Scene,
    id: string,
    room: number,
    position: { x: number; y: number; z: number },
    type: DeviceType
  ) {
    this.scene = scene
    this.id = id
    this.room = room
    this.type = type
    this.mesh = new THREE.Group()
    this.mesh.position.set(position.x, position.y, position.z)

    this.state = {
      deviceId: id,
      deviceType: type,
      room,
      status: 'online',
      lastUpdate: new Date().toISOString()
    }

    this.createMesh()
    this.scene.add(this.mesh)
  }

  abstract createMesh(): void
  abstract updateVisual(): void

  updateState(newState: Partial<DeviceState>): void {
    Object.assign(this.state, newState, { lastUpdate: new Date().toISOString() })
    this.updateVisual()
  }

  getState(): DeviceState {
    return { ...this.state }
  }
}

// ============ 空调管理器 ============
class AirConditionerManager extends DeviceManager {
  private indicator?: THREE.Mesh

  constructor(scene: THREE.Scene, id: string, room: number, position: { x: number; y: number; z: number }) {
    super(scene, id, room, position, DeviceType.AIR_CONDITIONER)
  }

  createMesh(): void {
    // 空调主体
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(2, 0.4, 0.8),
      new THREE.MeshStandardMaterial({ color: 0xcccccc, roughness: 0.3 })
    )
    body.castShadow = true
    this.mesh.add(body)

    // 出风口
    const vent = new THREE.Mesh(
      new THREE.BoxGeometry(1.8, 0.1, 0.6),
      new THREE.MeshStandardMaterial({ color: 0x888888 })
    )
    vent.position.z = 0.2
    this.mesh.add(vent)

    // 状态指示灯
    this.indicator = new THREE.Mesh(
      new THREE.SphereGeometry(0.05),
      new THREE.MeshStandardMaterial({ color: 0x444444 })
    )
    this.indicator.position.set(0.8, 0.2, 0.4)
    this.mesh.add(this.indicator)
  }

  updateVisual(): void {
    if (this.indicator) {
      const mat = this.indicator.material as THREE.MeshStandardMaterial
      if (this.state.power) {
        mat.color.setHex(0x00ff00)
        mat.emissive.setHex(0x00ff00)
        mat.emissiveIntensity = 0.5
      } else {
        mat.color.setHex(0x444444)
        mat.emissive.setHex(0x000000)
      }
    }
  }
}

// ============ 灯光管理器 ============
class LightManager extends DeviceManager {
  private bulb?: THREE.Mesh
  private pointLight?: THREE.PointLight

  constructor(scene: THREE.Scene, id: string, room: number, position: { x: number; y: number; z: number }) {
    super(scene, id, room, position, DeviceType.LIGHT)
  }

  createMesh(): void {
    // 灯罩
    const shade = new THREE.Mesh(
      new THREE.CylinderGeometry(0.6, 0.8, 0.3, 8),
      new THREE.MeshStandardMaterial({ color: 0x888888, roughness: 0.3 })
    )
    shade.position.y = -0.15
    this.mesh.add(shade)

    // 灯泡
    this.bulb = new THREE.Mesh(
      new THREE.SphereGeometry(0.3),
      new THREE.MeshStandardMaterial({
        color: 0x333333,
        emissive: 0x333333,
        emissiveIntensity: 0
      })
    )
    this.bulb.position.y = -0.3
    this.mesh.add(this.bulb)

    // 点光源
    this.pointLight = new THREE.PointLight(0xffffaa, 0, 10)
    this.pointLight.position.y = -0.5
    this.mesh.add(this.pointLight)
  }

  updateVisual(): void {
    const brightness = this.state.brightness || 0
    const intensity = brightness / 100

    if (this.bulb) {
      this.bulb.material = new THREE.MeshStandardMaterial({
        color: 0xffffaa,
        emissive: 0xffffaa,
        emissiveIntensity: intensity
      })
    }

    if (this.pointLight) {
      this.pointLight.intensity = intensity * 2
    }
  }
}

// ============ 传感器管理器 ============
class SensorManager extends DeviceManager {
  private screen?: THREE.Mesh

  constructor(
    scene: THREE.Scene,
    id: string,
    room: number,
    position: { x: number; y: number; z: number },
    sensorType: DeviceType
  ) {
    super(scene, id, room, position, sensorType)
  }

  createMesh(): void {
    // 传感器外壳
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(0.3, 0.5, 0.1),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.5 })
    )
    this.mesh.add(body)

    // 显示屏
    this.screen = new THREE.Mesh(
      new THREE.PlaneGeometry(0.25, 0.15),
      new THREE.MeshStandardMaterial({ color: 0x00ff00, emissive: 0x00ff00, emissiveIntensity: 0.3 })
    )
    this.screen.position.z = 0.06
    this.screen.position.y = 0.1
    this.mesh.add(this.screen)
  }

  updateVisual(): void {
    // 传感器可以更新显示数值动画效果
  }
}
