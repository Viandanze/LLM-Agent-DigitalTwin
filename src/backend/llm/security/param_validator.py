"""
工具参数验证器
- JSON Schema 运行时校验
- 业务规则校验
"""
import jsonschema
from jsonschema import Draft7Validator
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class ParameterValidationError(Exception):
    def __init__(self, errors: list):
        self.errors = errors
        super().__init__(str(errors))


class ParameterValidator:
    """参数验证器"""
    
    def __init__(self):
        self.tool_schemas = self._load_tool_schemas()
    
    def _load_tool_schemas(self) -> dict:
        """加载工具 schema"""
        return {
            "control_ac": {
                "type": "object",
                "properties": {
                    "room": {"type": "integer", "minimum": 1, "maximum": 3},
                    "action": {"type": "string", "enum": ["on", "off", "set_temp"]},
                    "temperature": {
                        "type": "number",
                        "minimum": 16,
                        "maximum": 30,
                    }
                },
                "required": ["room", "action"]
            },
            "control_light": {
                "type": "object",
                "properties": {
                    "room": {"type": "integer", "minimum": 1, "maximum": 3},
                    "action": {"type": "string", "enum": ["on", "off", "set_brightness"]},
                    "brightness": {"type": "integer", "minimum": 0, "maximum": 100}
                },
                "required": ["room", "action"]
            },
            "query_device_status": {
                "type": "object",
                "properties": {
                    "room": {"type": "integer", "minimum": 1, "maximum": 3},
                },
                "required": ["room"]
            },
        }
    
    def validate(self, tool_name: str, params: dict) -> tuple[bool, Optional[str]]:
        """验证工具参数"""
        if tool_name not in self.tool_schemas:
            logger.warning(f"Unknown tool: {tool_name}")
            return True, None
        
        schema = self.tool_schemas[tool_name]
        validator = Draft7Validator(schema)
        
        errors = list(validator.iter_errors(params))
        
        if errors:
            error_messages = []
            for e in errors:
                path = ".".join(str(p) for p in e.path)
                error_messages.append(f"{path}: {e.message}")
            
            logger.warning(f"Parameter validation failed for {tool_name}: {error_messages}")
            return False, "; ".join(error_messages)
        
        business_error = self._validate_business_rules(tool_name, params)
        if business_error:
            return False, business_error
        
        return True, None
    
    def _validate_business_rules(self, tool_name: str, params: dict) -> Optional[str]:
        """业务规则校验"""
        if tool_name == "control_ac":
            action = params.get("action")
            temp = params.get("temperature")
            
            if action == "set_temp" and temp is None:
                return "设置温度时必须指定 temperature 参数"
            
            if temp is not None and (temp < 16 or temp > 30):
                return f"温度 {temp}°C 超出允许范围 (16-30°C)"
        
        elif tool_name == "control_light":
            action = params.get("action")
            brightness = params.get("brightness")
            
            if action == "set_brightness" and brightness is None:
                return "设置亮度时必须指定 brightness 参数"
        
        return None


# 全局实例
param_validator = ParameterValidator()
