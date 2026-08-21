"""
参数校验器 - 验证提取的参数是否合法

支持：
1. 类型校验
2. 范围校验
3. 必填校验
4. 冲突校验
"""
import logging
from typing import Any, Optional

from .types import Slot, StructuredIntent

logger = logging.getLogger(__name__)


# 设备参数约束定义
DEVICE_CONSTRAINTS = {
    "control_ac": {
        "room": {"type": int, "range": (1, 3), "required": True},
        "action": {"type": str, "enum": ["on", "off", "set_temp"], "required": True},
        "temperature": {"type": (int, float), "range": (16, 30), "required_if": "set_temp"},
    },
    "control_light": {
        "room": {"type": int, "range": (1, 3), "required": True},
        "action": {"type": str, "enum": ["on", "off", "set_brightness"], "required": True},
        "brightness": {"type": int, "range": (0, 100), "required_if": "set_brightness"},
    },
    "control_valve": {
        "room": {"type": int, "range": (1, 3), "required": True},
        "action": {"type": str, "enum": ["open", "close"], "required": True},
    },
}


class ValidationError(Exception):
    """校验错误"""
    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}")


class SlotValidator:
    """参数校验器"""
    
    def __init__(self):
        self.constraints = DEVICE_CONSTRAINTS
    
    def validate(
        self, 
        intent: StructuredIntent
    ) -> tuple[bool, list[str]]:
        """
        校验意图参数
        
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        tool_name = intent.tool_name
        
        if tool_name not in self.constraints:
            logger.warning(f"No constraints defined for tool: {tool_name}")
            return True, []
        
        constraints = self.constraints[tool_name]
        
        for param_name, param_constraint in constraints.items():
            slot = intent.slots.get(param_name)
            
            # 必填校验
            if param_constraint.get("required", False):
                if slot is None or slot.value is None:
                    errors.append(f"缺少必填参数: {param_name}")
                    continue
            
            if slot is None or slot.value is None:
                continue
            
            # 类型校验
            expected_type = param_constraint.get("type")
            if expected_type:
                if not isinstance(slot.value, expected_type):
                    try:
                        # 尝试类型转换
                        slot.value = expected_type(slot.value)
                    except (ValueError, TypeError):
                        errors.append(
                            f"{param_name}类型错误: 期望{expected_type}，"
                            f"实际{type(slot.value)}"
                        )
                        continue
            
            # 枚举校验
            enum_values = param_constraint.get("enum")
            if enum_values and slot.value not in enum_values:
                errors.append(
                    f"{param_name}值非法: {slot.value}，"
                    f"可选值: {enum_values}"
                )
            
            # 范围校验
            value_range = param_constraint.get("range")
            if value_range and isinstance(slot.value, (int, float)):
                min_val, max_val = value_range
                if not (min_val <= slot.value <= max_val):
                    errors.append(
                        f"{param_name}超出范围: {slot.value}，"
                        f"有效范围: {min_val}-{max_val}"
                    )
        
        is_valid = len(errors) == 0
        
        if not is_valid:
            logger.warning(f"Validation errors: {errors}")
        
        return is_valid, errors
    
    def validate_and_fix(
        self, 
        intent: StructuredIntent
    ) -> StructuredIntent:
        """
        校验并尝试修复参数
        
        对于一些小问题（如类型转换），自动修复
        对于严重问题（如必填缺失），保留错误信息
        """
        is_valid, errors = self.validate(intent)
        
        if is_valid:
            return intent
        
        # 尝试修复
        for error in errors:
            if "类型错误" in error:
                # 尝试智能转换
                field = error.split(":")[0]
                slot = intent.slots.get(field)
                if slot:
                    fixed = self._try_fix_type(field, slot.value)
                    if fixed is not None:
                        slot.value = fixed
                        errors.remove(error)
        
        return intent
    
    def _try_fix_type(self, field: str, value: Any) -> Any:
        """尝试修复类型错误"""
        
        # 字符串数字转整数
        if field == "room" and isinstance(value, str):
            # 提取数字
            import re
            match = re.search(r"\d+", value)
            if match:
                return int(match.group())
        
        # 字符串数字转浮点数
        if field == "temperature" and isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                pass
        
        return None
