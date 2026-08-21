# LLM Agent Digital Twin - Day 2
# MQTT Broker + Python Device Simulator

## 今日目标
- [x] Mosquitto MQTT Broker 部署配置
- [x] Python 设备模拟器架构
- [x] 温湿度传感器模拟器
- [x] 空调设备模拟器
- [x] 照明设备模拟器
- [x] 设备状态机设计
- [x] 完整联调测试

---

## 一、项目结构

```
src/simulator/
├── common/
│   ├── __init__.py
│   ├── base_device.py      # 设备基类 + 状态机
│   ├── mqtt_client.py      # MQTT客户端封装
│   └── config.py           # 配置管理
├── devices/
│   ├── __init__.py
│   ├── temperature_sensor.py   # 温湿度传感器
│   ├── air_conditioner.py      # 空调
│   └── lighting.py             # 照明
├── main.py                 # 启动入口
requirements.txt
config/mqtt.yaml
```

---

## 二、核心技术点

### 2.1 MQTT主题设计
```
# 设备发布（设备 -> Broker -> 所有订阅者）
factory/sensor/{device_id}/telemetry      # 传感器数据
factory/ac/{device_id}/status             # 空调状态
factory/light/{device_id}/status          # 照明状态

# 设备订阅（Broker -> 设备）
factory/cmd/{device_id}/set               # 设备控制指令
factory/cmd/all/{device_type}/set         # 批量控制
```

### 2.2 设备状态机
```
                    ┌─────────┐
         ┌─────────►│  INIT   │◄────────┐
         │          └────┬────┘          │
         │               │ on_connect   │
         │               ▼               │
    reconnect      ┌─────────┐            │ error
         │         │ CONNECTED│           │
         │         └────┬────┘            │
         │              │                │
         │       ┌──────┴──────┐         │
         │       ▼             ▼         │
    ┌─────────┐    ┌─────────┐    ┌─────────┐
    │ RUNNING │    │  IDLE   │    │ FAULT   │
    └────┬────┘    └────┬────┘    └─────────┘
         │              │              │
         └──────────────┴──────────────┘
```

### 2.3 设备数据模型

**温湿度传感器 (TemperatureSensor)**
```python
@dataclass
class SensorState:
    device_id: str           # "sensor_01"
    device_type: str = "temperature_sensor"
    temperature: float       # 摄氏温度 18-35
    humidity: float          # 相对湿度 30-90%
    status: str              # "normal", "offline"
    timestamp: float         # Unix时间戳
```

**空调 (AirConditioner)**
```python
@dataclass
class ACState:
    device_id: str           # "ac_01", "ac_02", "ac_03"
    device_type: str = "air_conditioner"
    power: bool              # 开/关
    mode: str                # "cool", "heat", "fan", "auto"
    target_temp: float       # 目标温度 16-30
    current_temp: float       # 当前温度（模拟）
    fan_speed: str           # "low", "medium", "high", "auto"
    swing: bool              # 摆风
    timestamp: float
```

**照明 (Lighting)**
```python
@dataclass
class LightState:
    device_id: str           # "light_01", "light_02"
    device_type: str = "lighting"
    power: bool              # 开/关
    brightness: int           # 亮度 0-100
    color_temp: int          # 色温 2700-6500K
    scene: str                # "normal", "sleep", "work", "away"
    timestamp: float
```

---

## 三、代码实现

### 3.1 设备基类 (base_device.py)

```python
"""
设备基类 - 状态机 + MQTT通信封装
"""
import json
import time
import logging
from enum import Enum
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Optional, Callable
import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)


class DeviceState(Enum):
    """设备状态枚举"""
    INIT = "init"
    CONNECTED = "connected"
    RUNNING = "running"
    IDLE = "idle"
    FAULT = "fault"


class DeviceCommand(Enum):
    """设备命令枚举"""
    TURN_ON = "turn_on"
    TURN_OFF = "turn_off"
    SET_PARAMS = "set_params"
    RESET = "reset"


class BaseDevice(ABC):
    """
    设备基类
    
    提供：
    - 状态机管理
    - MQTT连接/订阅/发布
    - 命令解析与处理
    - 自动重连
    """
    
    # MQTT配置
    MQTT_BROKER = "localhost"
    MQTT_PORT = 1883
    MQTT_KEEPALIVE = 60
    QOS = 1
    
    def __init__(self, device_id: str, device_type: str):
        self.device_id = device_id
        self.device_type = device_type
        self.state = DeviceState.INIT
        self.client: Optional[mqtt.Client] = None
        self._last_update = 0
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        
        # 命令处理器映射
        self._command_handlers: dict = {}
        self._register_commands()
        
    @abstractmethod
    def _register_commands(self):
        """注册支持的命令"""
        pass
    
    @abstractmethod
    def _handle_command(self, command: str, params: dict) -> dict:
        """处理命令 - 子类实现"""
        pass
    
    @abstractmethod
    def _get_telemetry_topic(self) -> str:
        """获取遥测数据主题"""
        pass
    
    @abstractmethod
    def _get_status_topic(self) -> str:
        """获取状态主题"""
        pass
    
    def _get_command_topic(self) -> str:
        """获取命令接收主题"""
        return f"factory/cmd/{self.device_id}/set"
    
    def connect(self):
        """连接MQTT Broker"""
        # 生成唯一客户端ID（避免相同ID导致踢出）
        client_id = f"{self.device_type}_{self.device_id}_{int(time.time())}"
        
        self.client = mqtt.Client(
            client_id=client_id,
            protocol=mqtt.MQTTv311,
            clean_session=True
        )
        
        # 设置回调
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.on_log = self._on_log
        
        try:
            logger.info(f"[{self.device_id}] Connecting to MQTT Broker...")
            self.client.connect(self.MQTT_BROKER, self.MQTT_PORT, self.MQTT_KEEPALIVE)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"[{self.device_id}] Connection failed: {e}")
            self._schedule_reconnect()
    
    def _on_connect(self, client, userdata, flags, rc):
        """连接成功回调"""
        if rc == 0:
            logger.info(f"[{self.device_id}] Connected to MQTT Broker ✓")
            self.state = DeviceState.CONNECTED
            self._reconnect_delay = 1  # 重置重连延迟
            
            # 订阅命令主题
            cmd_topic = self._get_command_topic()
            client.subscribe(cmd_topic, qos=self.QOS)
            logger.info(f"[{self.device_id}] Subscribed to {cmd_topic}")
            
            # 订阅批量命令主题
            batch_topic = f"factory/cmd/all/{self.device_type}/set"
            client.subscribe(batch_topic, qos=self.QOS)
            
            self.state = DeviceState.RUNNING
        else:
            logger.warning(f"[{self.device_id}] Connection failed, rc={rc}")
            self._schedule_reconnect()
    
    def _on_disconnect(self, client, userdata, rc):
        """断开连接回调"""
        if rc != 0:
            logger.warning(f"[{self.device_id}] Disconnected unexpectedly, rc={rc}")
            self.state = DeviceState.FAULT
            self._schedule_reconnect()
        else:
            logger.info(f"[{self.device_id}] Disconnected gracefully")
            self.state = DeviceState.INIT
    
    def _on_message(self, client, userdata, msg):
        """收到消息回调"""
        try:
            payload = json.loads(msg.payload.decode())
            command = payload.get("command")
            params = payload.get("params", {})
            
            logger.info(f"[{self.device_id}] Received command: {command}, params: {params}")
            
            result = self._handle_command(command, params)
            self._publish_result(result)
            
        except json.JSONDecodeError as e:
            logger.error(f"[{self.device_id}] Invalid JSON: {e}")
        except Exception as e:
            logger.error(f"[{self.device_id}] Command error: {e}")
    
    def _on_log(self, client, userdata, level, buf):
        """日志回调"""
        if level == mqtt.MQTT_LOG_ERR:
            logger.error(f"[{self.device_id}] MQTT: {buf}")
    
    def _schedule_reconnect(self):
        """计划重连（指数退避）"""
        logger.info(f"[{self.device_id}] Reconnecting in {self._reconnect_delay}s...")
        time.sleep(self._reconnect_delay)
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
        self.connect()
    
    def _publish_telemetry(self, data: dict):
        """发布遥测数据"""
        topic = self._get_telemetry_topic()
        self._publish(topic, data)
    
    def _publish_status(self, data: dict):
        """发布状态更新"""
        topic = self._get_status_topic()
        self._publish(topic, data)
    
    def _publish_result(self, result: dict):
        """发布命令执行结果"""
        topic = f"factory/result/{self.device_id}"
        self._publish(topic, result)
    
    def _publish(self, topic: str, data: dict):
        """发布消息"""
        if self.client and self.client.is_connected():
            data["timestamp"] = time.time()
            payload = json.dumps(data, ensure_ascii=False)
            self.client.publish(topic, payload, qos=self.QOS)
            logger.debug(f"[{self.device_id}] Published to {topic}: {payload[:100]}...")
    
    def start(self):
        """启动设备"""
        self.connect()
        logger.info(f"[{self.device_id}] Device started")
    
    def stop(self):
        """停止设备"""
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
        logger.info(f"[{self.device_id}] Device stopped")
```

### 3.2 温湿度传感器 (temperature_sensor.py)

```python
"""
温湿度传感器模拟器

功能：
- 定时采集温度和湿度数据
- 支持环境模拟（车间温差、湿度变化）
- 通过MQTT发布遥测数据
"""
import random
import time
import logging
from dataclasses import dataclass, asdict
from .base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class SensorData:
    """传感器数据模型"""
    temperature: float      # 温度 (°C)
    humidity: float         # 湿度 (%)
    heat_index: float       # 体感温度
    is_alert: bool          # 是否告警


class TemperatureSensor(BaseDevice):
    """
    温湿度传感器
    
    模拟真实传感器的特性：
    - 温度波动（随机噪声 ±0.5°C）
    - 湿度渐变（不会突变）
    - 异常检测（超标告警）
    """
    
    def __init__(self, device_id: str, room_id: str = "room_01"):
        super().__init__(device_id, "temperature_sensor")
        
        self.room_id = room_id
        self._base_temp = 25.0       # 基础温度
        self._base_humidity = 55.0    # 基础湿度
        self._temp_trend = 0          # 温度趋势
        self._humidity_trend = 0      # 湿度趋势
        self._update_interval = 5     # 更新间隔(秒)
        self._running = False
        
        # 告警阈值
        self._temp_high = 32.0
        self._temp_low = 18.0
        self._humidity_high = 80.0
        self._humidity_low = 30.0
    
    def _register_commands(self):
        """注册支持的命令"""
        self._command_handlers = {
            DeviceCommand.SET_PARAMS.value: self._cmd_set_params,
            DeviceCommand.RESET.value: self._cmd_reset,
        }
    
    def _handle_command(self, command: str, params: dict) -> dict:
        """处理命令"""
        handler = self._command_handlers.get(command)
        if handler:
            return handler(params)
        return {"success": False, "error": f"Unknown command: {command}"}
    
    def _cmd_set_params(self, params: dict) -> dict:
        """设置传感器参数"""
        if "base_temp" in params:
            self._base_temp = float(params["base_temp"])
        if "update_interval" in params:
            self._update_interval = int(params["update_interval"])
        return {"success": True, "message": "Parameters updated"}
    
    def _cmd_reset(self, params: dict) -> dict:
        """重置传感器"""
        self._base_temp = 25.0
        self._base_humidity = 55.0
        self._temp_trend = 0
        self._humidity_trend = 0
        return {"success": True, "message": "Sensor reset"}
    
    def _get_telemetry_topic(self) -> str:
        return f"factory/sensor/{self.device_id}/telemetry"
    
    def _get_status_topic(self) -> str:
        return f"factory/sensor/{self.device_id}/status"
    
    def _simulate_sensor_data(self) -> SensorData:
        """模拟传感器数据生成"""
        # 温度：基础值 + 趋势 + 噪声 + 随机波动
        temp_change = random.uniform(-0.3, 0.3)
        self._temp_trend = self._temp_trend * 0.9 + temp_change * 0.1
        temperature = self._base_temp + self._temp_trend + random.uniform(-0.2, 0.2)
        
        # 湿度：缓慢变化
        humidity_change = random.uniform(-0.2, 0.2)
        self._humidity_trend = self._humidity_trend * 0.95 + humidity_change * 0.05
        humidity = self._base_humidity + self._humidity_trend + random.uniform(-0.1, 0.1)
        
        # 限制范围
        temperature = max(15.0, min(40.0, temperature))
        humidity = max(20.0, min(95.0, humidity))
        
        # 计算体感温度（简化公式）
        heat_index = temperature + 0.05 * humidity
        
        # 告警判断
        is_alert = (temperature > self._temp_high or 
                   temperature < self._temp_low or
                   humidity > self._humidity_high or 
                   humidity < self._humidity_low)
        
        return SensorData(
            temperature=round(temperature, 1),
            humidity=round(humidity, 1),
            heat_index=round(heat_index, 1),
            is_alert=is_alert
        )
    
    def run(self):
        """运行传感器采集循环"""
        self._running = True
        self.start()
        
        logger.info(f"[{self.device_id}] Sensor running, interval={self._update_interval}s")
        
        while self._running:
            if self.state == DeviceState.RUNNING:
                # 生成并发布数据
                data = self._simulate_sensor_data()
                payload = {
                    "device_id": self.device_id,
                    "room_id": self.room_id,
                    "temperature": data.temperature,
                    "humidity": data.humidity,
                    "heat_index": data.heat_index,
                    "is_alert": data.is_alert,
                    "unit": {"temp": "°C", "humidity": "%"}
                }
                self._publish_telemetry(payload)
                
                # 发布状态
                self._publish_status({
                    "device_id": self.device_id,
                    "state": self.state.value,
                    "update_interval": self._update_interval
                })
            
            time.sleep(self._update_interval)
    
    def stop(self):
        """停止采集"""
        self._running = False
        super().stop()
```

### 3.3 空调 (air_conditioner.py)

```python
"""
空调设备模拟器

功能：
- 开关控制
- 温度调节（制冷/制热）
- 风速调节
- 摆风控制
- 温度模拟（接近目标温度）
"""
import random
import time
import logging
from dataclasses import dataclass, field
from .base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class ACState:
    """空调状态模型"""
    power: bool = False
    mode: str = "cool"           # cool, heat, fan, auto
    target_temp: float = 25.0     # 目标温度
    current_temp: float = 25.0   # 当前温度
    fan_speed: str = "auto"      # low, medium, high, auto
    swing: bool = False          # 摆风
    energy_level: int = 2        # 能耗等级 1-5


class AirConditioner(BaseDevice):
    """
    空调设备
    
    模拟特性：
    - 温度渐变（不会瞬间到达目标）
    - 制冷/制热不同速率
    - 能耗计算
    """
    
    def __init__(self, device_id: str, room_id: str = "room_01", 
                 initial_temp: float = 28.0):
        super().__init__(device_id, "air_conditioner")
        
        self.room_id = room_id
        self.ac_state = ACState(current_temp=initial_temp)
        self._update_interval = 3  # 状态更新间隔(秒)
        self._running = False
        
        # 温度变化速率 (°C/秒)
        self._cool_rate = 0.05     # 制冷速率
        self._heat_rate = 0.04     # 制热速率
        self._fan_rate = 0.01      # 送风几乎不变温
    
    def _register_commands(self):
        """注册支持的命令"""
        self._command_handlers = {
            DeviceCommand.TURN_ON.value: self._cmd_turn_on,
            DeviceCommand.TURN_OFF.value: self._cmd_turn_off,
            DeviceCommand.SET_PARAMS.value: self._cmd_set_params,
            DeviceCommand.RESET.value: self._cmd_reset,
        }
    
    def _handle_command(self, command: str, params: dict) -> dict:
        """处理命令"""
        handler = self._command_handlers.get(command)
        if handler:
            return handler(params)
        return {"success": False, "error": f"Unknown command: {command}"}
    
    def _cmd_turn_on(self, params: dict) -> dict:
        """开机"""
        self.ac_state.power = True
        return {"success": True, "message": "AC turned on", 
                "state": asdict(self.ac_state)}
    
    def _cmd_turn_off(self, params: dict) -> dict:
        """关机"""
        self.ac_state.power = False
        return {"success": True, "message": "AC turned off",
                "state": asdict(self.ac_state)}
    
    def _cmd_set_params(self, params: dict) -> dict:
        """设置参数"""
        updated = []
        
        if "mode" in params:
            mode = params["mode"]
            if mode in ["cool", "heat", "fan", "auto"]:
                self.ac_state.mode = mode
                updated.append(f"mode={mode}")
            else:
                return {"success": False, "error": f"Invalid mode: {mode}"}
        
        if "target_temp" in params:
            temp = float(params["target_temp"])
            if 16 <= temp <= 30:
                self.ac_state.target_temp = temp
                updated.append(f"target_temp={temp}°C")
            else:
                return {"success": False, "error": "Temperature must be 16-30°C"}
        
        if "fan_speed" in params:
            speed = params["fan_speed"]
            if speed in ["low", "medium", "high", "auto"]:
                self.ac_state.fan_speed = speed
                updated.append(f"fan_speed={speed}")
            else:
                return {"success": False, "error": f"Invalid fan speed: {speed}"}
        
        if "swing" in params:
            self.ac_state.swing = bool(params["swing"])
            updated.append(f"swing={self.ac_state.swing}")
        
        return {"success": True, "message": f"Updated: {', '.join(updated)}",
                "state": asdict(self.ac_state)}
    
    def _cmd_reset(self, params: dict) -> dict:
        """重置"""
        self.ac_state = ACState()
        return {"success": True, "message": "AC reset to defaults"}
    
    def _get_telemetry_topic(self) -> str:
        return f"factory/ac/{self.device_id}/telemetry"
    
    def _get_status_topic(self) -> str:
        return f"factory/ac/{self.device_id}/status"
    
    def _simulate_temperature_change(self):
        """模拟温度变化"""
        if not self.ac_state.power:
            return
        
        current = self.ac_state.current_temp
        target = self.ac_state.target_temp
        mode = self.ac_state.mode
        
        # 根据模式和风速计算变化
        diff = target - current
        if abs(diff) < 0.1:
            return  # 接近目标
        
        # 风速影响
        fan_multiplier = {
            "low": 0.7,
            "medium": 1.0,
            "high": 1.5,
            "auto": 1.0
        }.get(self.ac_state.fan_speed, 1.0)
        
        # 根据模式确定变化方向和速率
        if mode == "cool":
            rate = self._cool_rate * fan_multiplier
        elif mode == "heat":
            rate = self._heat_rate * fan_multiplier
        elif mode == "fan":
            rate = self._fan_rate * fan_multiplier
        else:  # auto
            rate = self._cool_rate * fan_multiplier
        
        # 调整温度
        if diff > 0:
            self.ac_state.current_temp += min(rate, diff)
        else:
            self.ac_state.current_temp -= min(rate, abs(diff))
        
        # 更新能耗等级（根据与目标温差）
        temp_diff = abs(self.ac_state.current_temp - self.ac_state.target_temp)
        if temp_diff < 2:
            self.ac_state.energy_level = 1
        elif temp_diff < 5:
            self.ac_state.energy_level = 2
        elif temp_diff < 10:
            self.ac_state.energy_level = 3
        else:
            self.ac_state.energy_level = 4
    
    def run(self):
        """运行空调控制循环"""
        self._running = True
        self.start()
        
        logger.info(f"[{self.device_id}] AC running, initial temp={self.ac_state.current_temp}°C")
        
        while self._running:
            if self.state == DeviceState.RUNNING:
                # 模拟温度变化
                self._simulate_temperature_change()
                
                # 发布状态
                payload = {
                    "device_id": self.device_id,
                    "room_id": self.room_id,
                    "power": self.ac_state.power,
                    "mode": self.ac_state.mode,
                    "target_temp": self.ac_state.target_temp,
                    "current_temp": round(self.ac_state.current_temp, 1),
                    "fan_speed": self.ac_state.fan_speed,
                    "swing": self.ac_state.swing,
                    "energy_level": self.ac_state.energy_level,
                    "temp_diff": round(self.ac_state.current_temp - self.ac_state.target_temp, 1)
                }
                self._publish_status(payload)
            
            time.sleep(self._update_interval)
    
    def stop(self):
        """停止"""
        self._running = False
        super().stop()
```

### 3.4 照明 (lighting.py)

```python
"""
照明设备模拟器

功能：
- 开关控制
- 亮度调节 (0-100%)
- 色温调节 (2700K-6500K)
- 预设场景模式
"""
import time
import logging
from dataclasses import dataclass
from .base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class LightState:
    """照明状态模型"""
    power: bool = False
    brightness: int = 100        # 0-100%
    color_temp: int = 4000       # 2700K-6500K
    scene: str = "normal"        # normal, sleep, work, away


# 预设场景配置
SCENE_PRESETS = {
    "normal": {"brightness": 80, "color_temp": 4000},
    "sleep": {"brightness": 20, "color_temp": 2700},
    "work": {"brightness": 100, "color_temp": 5500},
    "away": {"brightness": 30, "color_temp": 3000},
}


class Lighting(BaseDevice):
    """
    照明设备
    
    模拟特性：
    - 亮度渐变（平滑过渡）
    - 色温柔和变化
    - 场景一键切换
    """
    
    def __init__(self, device_id: str, room_id: str = "room_01"):
        super().__init__(device_id, "lighting")
        
        self.room_id = room_id
        self.light_state = LightState()
        self._target_brightness = 100
        self._target_color_temp = 4000
        self._update_interval = 2
        self._running = False
    
    def _register_commands(self):
        """注册支持的命令"""
        self._command_handlers = {
            DeviceCommand.TURN_ON.value: self._cmd_turn_on,
            DeviceCommand.TURN_OFF.value: self._cmd_turn_off,
            DeviceCommand.SET_PARAMS.value: self._cmd_set_params,
            DeviceCommand.RESET.value: self._cmd_reset,
        }
    
    def _handle_command(self, command: str, params: dict) -> dict:
        """处理命令"""
        handler = self._command_handlers.get(command)
        if handler:
            return handler(params)
        return {"success": False, "error": f"Unknown command: {command}"}
    
    def _cmd_turn_on(self, params: dict) -> dict:
        """开灯"""
        self.light_state.power = True
        self._target_brightness = self.light_state.brightness
        return {"success": True, "message": "Light turned on",
                "state": self._get_state_dict()}
    
    def _cmd_turn_off(self, params: dict) -> dict:
        """关灯"""
        self.light_state.power = False
        return {"success": True, "message": "Light turned off",
                "state": self._get_state_dict()}
    
    def _cmd_set_params(self, params: dict) -> dict:
        """设置参数"""
        updated = []
        
        if "brightness" in params:
            brightness = int(params["brightness"])
            if 0 <= brightness <= 100:
                self.light_state.brightness = brightness
                self._target_brightness = brightness
                self.light_state.scene = "normal"
                updated.append(f"brightness={brightness}%")
            else:
                return {"success": False, "error": "Brightness must be 0-100"}
        
        if "color_temp" in params:
            color_temp = int(params["color_temp"])
            if 2700 <= color_temp <= 6500:
                self.light_state.color_temp = color_temp
                self._target_color_temp = color_temp
                self.light_state.scene = "normal"
                updated.append(f"color_temp={color_temp}K")
            else:
                return {"success": False, "error": "Color temp must be 2700-6500K"}
        
        if "scene" in params:
            scene = params["scene"]
            if scene in SCENE_PRESETS:
                self.light_state.scene = scene
                preset = SCENE_PRESETS[scene]
                self._target_brightness = preset["brightness"]
                self._target_color_temp = preset["color_temp"]
                updated.append(f"scene={scene}")
            else:
                return {"success": False, "error": f"Invalid scene: {scene}"}
        
        return {"success": True, "message": f"Updated: {', '.join(updated)}",
                "state": self._get_state_dict()}
    
    def _cmd_reset(self, params: dict) -> dict:
        """重置"""
        self.light_state = LightState()
        self._target_brightness = 100
        self._target_color_temp = 4000
        return {"success": True, "message": "Light reset to defaults"}
    
    def _get_state_dict(self) -> dict:
        """获取状态字典"""
        return {
            "power": self.light_state.power,
            "brightness": self.light_state.brightness,
            "color_temp": self.light_state.color_temp,
            "scene": self.light_state.scene
        }
    
    def _get_telemetry_topic(self) -> str:
        return f"factory/light/{self.device_id}/telemetry"
    
    def _get_status_topic(self) -> str:
        return f"factory/light/{self.device_id}/status"
    
    def _simulate_light_adjustment(self):
        """模拟灯光渐变调整"""
        # 亮度渐变
        if self.light_state.brightness != self._target_brightness:
            diff = self._target_brightness - self.light_state.brightness
            step = max(1, min(5, abs(diff) // 10))
            if diff > 0:
                self.light_state.brightness = min(
                    self._target_brightness, 
                    self.light_state.brightness + step
                )
            else:
                self.light_state.brightness = max(
                    self._target_brightness,
                    self.light_state.brightness - step
                )
        
        # 色温柔和变化
        if self.light_state.color_temp != self._target_color_temp:
            diff = self._target_color_temp - self.light_state.color_temp
            step = max(50, min(200, abs(diff) // 5))
            if diff > 0:
                self.light_state.color_temp = min(
                    self._target_color_temp,
                    self.light_state.color_temp + step
                )
            else:
                self.light_state.color_temp = max(
                    self._target_color_temp,
                    self.light_state.color_temp - step
                )
    
    def run(self):
        """运行照明控制循环"""
        self._running = True
        self.start()
        
        logger.info(f"[{self.device_id}] Light running")
        
        while self._running:
            if self.state == DeviceState.RUNNING:
                # 模拟灯光调整
                self._simulate_light_adjustment()
                
                # 发布状态
                payload = {
                    "device_id": self.device_id,
                    "room_id": self.room_id,
                    **self._get_state_dict()
                }
                self._publish_status(payload)
            
            time.sleep(self._update_interval)
    
    def stop(self):
        """停止"""
        self._running = False
        super().stop()
```

### 3.5 主程序 (main.py)

```python
"""
设备模拟器启动入口

支持多设备并行运行：
- 温湿度传感器 (sensor_01, sensor_02)
- 空调设备 (ac_01, ac_02, ac_03)
- 照明设备 (light_01, light_02, light_03)
"""
import os
import sys
import signal
import logging
import argparse
from concurrent.futures import ThreadPoolExecutor

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simulator.devices.temperature_sensor import TemperatureSensor
from simulator.devices.air_conditioner import AirConditioner
from simulator.devices.lighting import Lighting

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger("simulator")

# 全局设备列表
devices = []


def create_devices(args):
    """创建设备实例"""
    global devices
    
    # 温湿度传感器
    if args.sensors or args.all:
        for i in range(1, 3):
            sensor = TemperatureSensor(
                device_id=f"sensor_{i:02d}",
                room_id=f"room_{i:02d}"
            )
            devices.append(("sensor", sensor))
    
    # 空调
    if args.ac or args.all:
        for i in range(1, 4):
            ac = AirConditioner(
                device_id=f"ac_{i:02d}",
                room_id=f"room_{i:02d}",
                initial_temp=26.0 + i
            )
            devices.append(("ac", ac))
    
    # 照明
    if args.lights or args.all:
        for i in range(1, 4):
            light = Lighting(
                device_id=f"light_{i:02d}",
                room_id=f"room_{i:02d}"
            )
            devices.append(("light", light))
    
    logger.info(f"Created {len(devices)} devices")


def signal_handler(signum, frame):
    """信号处理 - 优雅退出"""
    logger.info("\nReceived shutdown signal, stopping devices...")
    for device_type, device in devices:
        try:
            device.stop()
            logger.info(f"Stopped {device_type}: {device.device_id}")
        except Exception as e:
            logger.error(f"Error stopping {device.device_id}: {e}")
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="Industrial IoT Device Simulator")
    parser.add_argument("--all", action="store_true", help="Run all devices")
    parser.add_argument("--sensors", action="store_true", help="Run temperature sensors")
    parser.add_argument("--ac", action="store_true", help="Run air conditioners")
    parser.add_argument("--lights", action="store_true", help="Run lighting devices")
    parser.add_argument("--broker", default="localhost", help="MQTT broker address")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    
    args = parser.parse_args()
    
    # 设置MQTT配置
    TemperatureSensor.MQTT_BROKER = args.broker
    AirConditioner.MQTT_BROKER = args.broker
    Lighting.MQTT_BROKER = args.broker
    
    TemperatureSensor.MQTT_PORT = args.port
    AirConditioner.MQTT_PORT = args.port
    Lighting.MQTT_PORT = args.port
    
    # 注册信号处理
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # 创建设备
    if not (args.all or args.sensors or args.ac or args.lights):
        args.all = True  # 默认运行所有设备
    
    create_devices(args)
    
    logger.info(f"=" * 50)
    logger.info("Industrial IoT Device Simulator")
    logger.info(f"Broker: {args.broker}:{args.port}")
    logger.info(f"Devices: {len(devices)}")
    logger.info("=" * 50)
    
    # 启动设备
    try:
        with ThreadPoolExecutor(max_workers=len(devices)) as executor:
            futures = []
            for device_type, device in devices:
                logger.info(f"Starting {device_type}: {device.device_id}")
                future = executor.submit(device.run)
                futures.append(future)
            
            # 等待所有设备
            for future in futures:
                future.result()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception as e:
        logger.error(f"Error: {e}")
    finally:
        for device_type, device in devices:
            device.stop()


if __name__ == "__main__":
    main()
```

---

## 四、Mosquitto配置

### 4.1 Docker启动

```bash
# 创建配置目录
mkdir -p mqtt/config mqtt/data mqtt/log

# mosquitto.conf
cat > mqtt/config/mosquitto.conf << EOF
# 基本配置
listener 1883
allow_anonymous true
persistence true
persistence_location /mosquitto/data/
log_dest file /mosquitto/log/mosquitto.log

# 允许所有主题（开发环境）
acl_file /mosquitto/config/acl.conf
EOF

# 简单ACL（允许所有读写）
cat > mqtt/config/acl.conf << EOF
pattern write factory/#
pattern read factory/#
EOF

# 启动容器
docker run -d \
  --name mqtt-broker \
  -p 1883:1883 \
  -p 9001:9001 \
  -v $(pwd)/mqtt/config:/mosquitto/config \
  -v $(pwd)/mqtt/data:/mosquitto/data \
  -v $(pwd)/mqtt/log:/mosquitto/log \
  eclipse-mosquitto:latest \
  mosquitto -c /mosquitto/config/mosquitto.conf
```

### 4.2 测试命令

```bash
# 订阅所有设备遥测
mosquitto_sub -h localhost -t "factory/#" -v

# 发送空调控制命令
mosquitto_pub -h localhost -t "factory/cmd/ac_01/set" -m '{
  "command": "set_params",
  "params": {"mode": "cool", "target_temp": 24, "fan_speed": "high"}
}'

# 批量关闭所有空调
mosquitto_pub -h localhost -t "factory/cmd/all/air_conditioner/set" -m '{
  "command": "turn_off"
}'
```

---

## 五、调试建议

### 5.1 常见问题

| 问题 | 原因 | 解决方案 |
|-----|------|---------|
| 连接失败 rc=3 | Broker不可达 | 检查Docker容器状态 `docker ps` |
| 客户端频繁断开 | 网络不稳定 | 增加keepalive，降低QOS |
| 消息丢失 | QoS=0 + 网络抖动 | 改用QoS=1 |
| 相同设备ID冲突 | 重复启动 | 使用时间戳生成唯一client_id |

### 5.2 调试技巧

```python
# 开启详细日志
import logging
logging.getLogger("paho").setLevel(logging.DEBUG)

# 使用MQTT.fx或MQTTX客户端订阅观察
# 工具：https://mqttfx.org/ 或 https://mqttx.app/
```

### 5.3 验证清单

- [ ] Mosquitto容器运行正常
- [ ] 设备能成功连接（看到"Connected"日志）
- [ ] 传感器数据每5秒更新
- [ ] 发送控制命令后设备状态变化
- [ ] 断开Broker后设备自动重连

---

## 六、下一步（Day3预告）

Day3将使用今天搭建的MQTT基础设施，构建Three.js工厂车间3D场景，实现：
- 车间平面布局
- 设备3D模型放置
- MQTT数据驱动设备状态
- 实时3D可视化

---

## 附录：依赖清单

```txt
paho-mqtt>=1.6.1
# 可选：用于配置管理
pyyaml>=6.0
pydantic>=2.0
```
