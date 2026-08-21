"""
设备选择器 - 解析选择器表达式
支持: all_ac, @temperature>28, floor_1_*, ac_1,ac_2,ac_3
"""
import re
import fnmatch
from typing import List, Callable, Dict, Any, Optional


class DeviceRegistry:
    """设备注册表（实际项目中从数据库/MQTT获取）"""
    
    def __init__(self):
        self._devices: Dict[str, Dict[str, Any]] = {}
    
    def register(self, device_id: str, device_type: str, metrics: Optional[Dict] = None):
        self._devices[device_id] = {
            "device_id": device_id,
            "device_type": device_type,
            "metrics": metrics or {},
            "online": True
        }
    
    def get_device(self, device_id: str) -> Optional[Dict]:
        return self._devices.get(device_id)
    
    def get_all_devices(self) -> Dict[str, Dict]:
        return self._devices.copy()
    
    def get_devices_by_type(self, device_type: str) -> List[str]:
        return [
            d["device_id"] for d in self._devices.values()
            if d["device_type"] == device_type
        ]
    
    def update_metric(self, device_id: str, metric: str, value: Any):
        if device_id in self._devices:
            self._devices[device_id]["metrics"][metric] = value


class DeviceSelector:
    """设备选择器"""
    
    def __init__(self, registry: DeviceRegistry):
        self.registry = registry
    
    def parse(self, selector: str) -> List[str]:
        """
        解析选择器表达式，返回匹配的设备ID列表
        
        支持的选择器:
        - "all_ac" / "all_lights" / "all_sensors"
        - "floor_1_*" / "room_*"
        - "@temperature>28" (动态条件)
        - "ac_1,ac_2,ac_3" (逗号分隔)
        """
        
        selector = selector.strip()
        
        # 逗号分隔列表
        if "," in selector:
            return [s.strip() for s in selector.split(",") if s.strip()]
        
        # 动态条件选择器 (@开头)
        if selector.startswith("@"):
            return self._parse_conditional_selector(selector[1:])
        
        # 通配符选择器
        if "*" in selector:
            return self._match_wildcard(selector)
        
        # 预定义快捷选择器
        shortcuts = {
            "all_ac": lambda: self.registry.get_devices_by_type("ac"),
            "all_lights": lambda: self.registry.get_devices_by_type("light"),
            "all_sensors": lambda: self.registry.get_devices_by_type("sensor"),
            "all_valves": lambda: self.registry.get_devices_by_type("valve"),
            "all": lambda: list(self.registry.get_all_devices().keys()),
        }
        
        if selector.lower() in shortcuts:
            return shortcuts[selector.lower()]()
        
        # 精确匹配
        if self.registry.get_device(selector):
            return [selector]
        
        return []
    
    def _parse_conditional_selector(self, condition: str) -> List[str]:
        """解析条件选择器，如 temperature>28"""
        
        # 支持多种格式: temperature>28, temp>28, temp >= 26
        match = re.match(r'(\w+)\s*([><=!]+)\s*(.+)', condition.strip())
        if not match:
            return []
        
        metric, operator, value = match.groups()
        try:
            threshold = float(value.strip())
        except ValueError:
            return []
        
        # 从设备注册表获取当前值
        matching_devices = []
        for device_id, device_data in self.registry.get_all_devices().items():
            current_value = device_data.get("metrics", {}).get(metric)
            if current_value is not None:
                try:
                    if self._evaluate_condition(float(current_value), operator, threshold):
                        matching_devices.append(device_id)
                except (ValueError, TypeError):
                    pass
        
        return matching_devices
    
    def _evaluate_condition(self, value: float, operator: str, threshold: float) -> bool:
        ops = {
            ">": lambda v, t: v > t,
            ">=": lambda v, t: v >= t,
            "<": lambda v, t: v < t,
            "<=": lambda v, t: v <= t,
            "==": lambda v, t: abs(v - t) < 0.001,
            "!=": lambda v, t: abs(v - t) >= 0.001,
            "=>": lambda v, t: v >= t,
            "=<": lambda v, t: v <= t,
        }
        return ops.get(operator, lambda v, t: False)(value, threshold)
    
    def _match_wildcard(self, pattern: str) -> List[str]:
        """通配符匹配"""
        all_devices = list(self.registry.get_all_devices().keys())
        return [d for d in all_devices if fnmatch.fnmatch(d, pattern)]
    
    def expand_selector(self, selector: str) -> List[Dict]:
        """展开选择器，返回完整设备信息"""
        device_ids = self.parse(selector)
        return [
            self.registry.get_device(did) 
            for did in device_ids 
            if self.registry.get_device(did)
        ]
