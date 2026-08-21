"""
参数提取器 - 将自然语言参数转换为结构化参数

支持：
1. 类型转换（"二十五度" → 25）
2. 默认值填充
3. 相对值处理（"调高" → 当前值+N）
4. 口语化转标准化
"""
import re
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


# 数字中文转阿拉伯数字
CHINESE_DIGIT_MAP = {
    "零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "百": 100, "千": 1000,
    "半": 0.5, "两": 2,
}


class SlotExtractor:
    """参数提取器"""
    
    def __init__(self, device_state: Optional[dict] = None):
        """
        Args:
            device_state: 当前设备状态（用于相对值转换）
        """
        self.device_state = device_state or {}
    
    def extract_room(self, text: str) -> Optional[int]:
        """
        提取车间编号
        
        Examples:
            "3号车间" → 3
            "二号车间" → 2
            "1车间" → 1
            "所有车间" → None (需要批量处理)
        """
        # 数字+号+车间
        patterns = [
            r"([1-3])号?车间",
            r"车间([1-3])",
            r"第([1-3])车间",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                num_str = match.group(1)
                return self._chinese_to_number(num_str)
        
        # 检查"所有"
        if "所有" in text or "全部" in text:
            return None  # 表示批量操作
        
        return None
    
    def extract_temperature(self, text: str) -> Optional[float]:
        """
        提取温度值
        
        Examples:
            "25度" → 25.0
            "二十八度" → 28.0
            "室温" → None (需要查询)
        """
        # 先检查是否有明确的温度数字
        patterns = [
            r"(\d+(?:\.\d+)?)\s*(?:度|°|℃)",
            r"温度\s*(?:调[节到为]?\s*)?(\d+(?:\.\d+)?)",
            r"调[节到为]?\s*(\d+(?:\.\d+)?)\s*度",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return float(match.group(1))
        
        # 中文数字
        chinese_patterns = [
            r"([零一二两三四五六七八九十百千]+)\s*度",
            r"温度\s*(?:调[节到为]?\s*)?([零一二两三四五六七八九十百千]+)",
        ]
        
        for pattern in chinese_patterns:
            match = re.search(pattern, text)
            if match:
                num_str = match.group(1)
                result = self._chinese_to_number(num_str)
                if result is not None:
                    return float(result)
        
        # 相对值（需要结合当前状态）
        relative_patterns = {
            r"高(\d+)度": 1,    # "高2度" → 当前+N
            r"低(\d+)度": -1,   # "低3度" → 当前-N
            r"高一点": 1,       # "高一点" → 当前+1
            r"低一点": -1,
            r"高一些": 2,
            r"低一些": -2,
        }
        
        for pattern, delta in relative_patterns.items():
            if re.search(pattern, text):
                return delta  # 返回相对值标记
        
        return None
    
    def extract_action(self, text: str) -> tuple[Optional[str], Optional[str]]:
        """
        提取操作类型
        
        Returns:
            (action, value) - 如 ("set_temp", 25) 或 ("on", None)
        """
        text_lower = text.lower()
        
        # 开关操作
        if any(word in text for word in ["打开", "开启", "启动", "开"]):
            if any(word in text for word in ["温度", "度"]):
                return "set_temp", None
            return "on", None
        
        if any(word in text for word in ["关闭", "关掉", "停止"]):
            return "off", None
        
        # 亮度
        if "亮" in text:
            if "调" in text or "设" in text:
                brightness = self.extract_brightness(text)
                if brightness is not None:
                    return "set_brightness", brightness
            return "on", None
        
        # 温度调节
        if any(word in text for word in ["调高", "升高", "调升", "调冷"]):
            return "set_temp", "increase"
        if any(word in text for word in ["调低", "降低", "调降", "调暖"]):
            return "set_temp", "decrease"
        
        # 直接设置温度
        if "调" in text or "设" in text or "到" in text:
            temp = self.extract_temperature(text)
            if temp is not None and isinstance(temp, (int, float)):
                return "set_temp", temp
        
        return None, None
    
    def extract_brightness(self, text: str) -> Optional[int]:
        """提取亮度百分比"""
        # 数字+%
        match = re.search(r"(\d+)\s*%", text)
        if match:
            return int(match.group(1))
        
        # 数字+百分之
        match = re.search(r"(\d+)\s*百分之", text)
        if match:
            return int(match.group(1))
        
        # 中文描述
        brightness_map = {
            "最亮": 100, "全亮": 100, "最暗": 0, "全暗": 0,
            "半亮": 50, "一半": 50,
            "亮一点": 80, "暗一点": 20,
        }
        
        for word, value in brightness_map.items():
            if word in text:
                return value
        
        return None
    
    def _chinese_to_number(self, text: str) -> Optional[float]:
        """中文数字转阿拉伯数字"""
        if text in CHINESE_DIGIT_MAP:
            return float(CHINESE_DIGIT_MAP[text])
        
        try:
            return float(text)
        except ValueError:
            pass
        
        # 处理复合中文数字
        result = 0
        temp = 0
        
        for char in text:
            if char in CHINESE_DIGIT_MAP:
                val = CHINESE_DIGIT_MAP[char]
                if val >= 10:
                    if val >= 100:
                        result += val
                    else:  # 十到九十
                        temp = temp * 10 + val if temp else val
                else:
                    temp = temp * 10 + val if temp else val
        
        return float(result + temp)
    
    def resolve_relative_value(
        self, 
        slot_name: str, 
        relative_value: Any,
        current_value: Optional[float] = None
    ) -> Any:
        """
        将相对值解析为绝对值
        
        Args:
            slot_name: 槽位名称
            relative_value: 相对值（如 "increase", -2）
            current_value: 当前值
        """
        if current_value is None:
            # 从设备状态获取当前值
            current_value = self.device_state.get(slot_name)
        
        if current_value is None:
            # 使用默认值
            defaults = {"temperature": 25, "brightness": 80}
            current_value = defaults.get(slot_name, 0)
        
        if isinstance(relative_value, (int, float)):
            return current_value + relative_value
        
        if relative_value == "increase":
            return current_value + 2
        if relative_value == "decrease":
            return current_value - 2
        
        return relative_value
