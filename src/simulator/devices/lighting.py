"""
照明设备模拟器
"""
import time
import logging
from dataclasses import dataclass
from ..common.base_device import BaseDevice, DeviceCommand, DeviceState

logger = logging.getLogger(__name__)


@dataclass
class LightState:
    """照明状态模型"""
    power: bool = False
    brightness: int = 100        # 0-100%
    color_temp: int = 4000      # 2700K-6500K
    scene: str = "normal"       # normal, sleep, work, away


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
                self._simulate_light_adjustment()
                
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
