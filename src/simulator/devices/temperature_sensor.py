"""
温度传感器模拟器
"""
import random
import time
import logging
from dataclasses import dataclass, asdict
from ..common.base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class SensorData:
    """传感器数据模型"""
    temperature: float      # 温度 (°C)
    humidity: float         # 湿度 (%)
    heat_index: float       # 体感温度
    is_alert: bool         # 是否告警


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
        self._base_humidity = 55.0  # 基础湿度
        self._temp_trend = 0         # 温度趋势
        self._humidity_trend = 0     # 湿度趋势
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
        # 温度：基础值 + 趋势 + 噪声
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
        
        # 计算体感温度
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
