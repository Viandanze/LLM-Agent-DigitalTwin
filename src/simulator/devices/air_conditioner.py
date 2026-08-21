"""
空调设备模拟器
"""
import random
import time
import logging
from dataclasses import dataclass, asdict, field
from ..common.base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class ACState:
    """空调状态模型"""
    power: bool = False
    mode: str = "cool"           # cool, heat, fan, auto
    target_temp: float = 25.0   # 目标温度
    current_temp: float = 25.0  # 当前温度
    fan_speed: str = "auto"     # low, medium, high, auto
    swing: bool = False         # 摆风
    energy_level: int = 2      # 能耗等级 1-5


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
        self._heat_rate = 0.04    # 制热速率
        self._fan_rate = 0.01     # 送风几乎不变温
    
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
        
        # 更新能耗等级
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
                self._simulate_temperature_change()
                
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
