"""
Function Calling tool definitions + registry

Design principles:
- Each tool = JSON Schema definition + Python execution function
- Tools managed by registry, LLM selects tool name, registry dispatches execution
- Device control tools publish commands via MQTT
"""
import json
import logging
from typing import Any, Callable

import paho.mqtt.publish as mqtt_publish

from ..core.config import get_settings

logger = logging.getLogger(__name__)


# ============================================================
# Tool JSON Schema definitions (passed to DeepSeek API tools param)
# ============================================================

DEVICE_CONTROL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "control_ac",
            "description": "控制车间空调。可以设置开关状态和目标温度。",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": {
                        "type": "integer",
                        "description": "车间编号，如 1 表示1号车间",
                        "minimum": 1,
                        "maximum": 3,
                    },
                    "action": {
                        "type": "string",
                        "description": "操作类型",
                        "enum": ["on", "off", "set_temp"],
                    },
                    "temperature": {
                        "type": "number",
                        "description": "目标温度（摄氏度），仅 action=set_temp 时需要",
                        "minimum": 16,
                        "maximum": 30,
                    },
                },
                "required": ["room", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "control_light",
            "description": "控制车间照明。可以设置开关状态和亮度。",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": {
                        "type": "integer",
                        "description": "车间编号，1=1号车间, 2=2号车间, 3=3号车间",
                        "minimum": 1,
                        "maximum": 3,
                    },
                    "action": {
                        "type": "string",
                        "description": "操作类型",
                        "enum": ["on", "off", "set_brightness"],
                    },
                    "brightness": {
                        "type": "integer",
                        "description": "亮度百分比（0-100），仅 action=set_brightness 时需要",
                        "minimum": 0,
                        "maximum": 100,
                    },
                },
                "required": ["room", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_device_status",
            "description": "查询指定车间所有设备的当前状态，包括空调、照明、温湿度传感器数据。",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": {
                        "type": "integer",
                        "description": "车间编号",
                        "minimum": 1,
                        "maximum": 3,
                    },
                },
                "required": ["room"],
            },
        },
    },
]


# ============================================================
# RAG Knowledge Retrieval Tool (Day15: RAG集成Agent)
# ============================================================

RAG_RETRIEVAL_TOOL = {
    "type": "function",
    "function": {
        "name": "query_device_knowledge",
        "description": """当用户询问设备操作方法、参数设置、故障诊断、维护规程、安全规范时使用。
输入问题描述，系统会检索相关设备手册和技术文档。

适用场景：
- "如何操作3号空调？"
- "空调参数怎么设置？"
- "设备报错了怎么办？"
- "这个设备的最大功率是多少？"
- "安全操作规程是什么？"
- "怎么调节温度/湿度/亮度？"

不适用场景：
- 简单设备控制命令（如"打开灯"）
- 状态查询（如"现在温度是多少"）
""",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "要检索的问题或主题，例如：'空调温度设置范围'、'故障代码E01处理方法'"
                },
                "doc_type": {
                    "type": "string",
                    "description": "文档类型筛选（可选）：manual=设备手册, procedure=操作规程, safety=安全规范, general=通用文档",
                    "enum": ["manual", "procedure", "safety", "general"]
                },
                "n_results": {
                    "type": "integer",
                    "description": "返回结果数量，默认3条",
                    "default": 3
                }
            },
            "required": ["query"]
        },
    },
}


async def execute_query_device_knowledge(
    query: str,
    doc_type: str | None = None,
    n_results: int = 3
) -> dict:
    """Execute RAG knowledge base retrieval"""
    try:
        # 延迟导入避免循环依赖
        from ...rag.agent_integration import execute, format_retrieval_context
        
        result = await execute(
            query=query,
            doc_type=doc_type,
            n_results=n_results
        )
        
        # 格式化返回给Agent
        formatted_context = format_retrieval_context(result)
        
        return {
            "success": result.get("success", False),
            "query": query,
            "results_count": result.get("results_count", 0),
            "context": formatted_context,
            "error": result.get("error")
        }
    except Exception as e:
        logger.error(f"RAG retrieval failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "query": query,
            "results_count": 0,
            "context": "⚠️ 知识库检索失败"
        }


# ============================================================
# Tool execution functions
# ============================================================

# In-memory device status cache (later updated from MQTT subscription)
_device_status_cache: dict[str, dict] = {
    "room_1": {
        "ac": {"power": "off", "temperature": 26.0, "target_temp": 25},
        "light": {"power": "on", "brightness": 80},
        "sensor": {"temperature": 28.5, "humidity": 65.0},
    },
    "room_2": {
        "ac": {"power": "on", "temperature": 24.0, "target_temp": 24},
        "light": {"power": "on", "brightness": 60},
        "sensor": {"temperature": 25.2, "humidity": 58.0},
    },
    "room_3": {
        "ac": {"power": "off", "temperature": 27.5, "target_temp": 25},
        "light": {"power": "off", "brightness": 0},
        "sensor": {"temperature": 29.0, "humidity": 70.0},
    },
}


def _publish_mqtt_command(topic: str, payload: dict) -> bool:
    """Publish device control command via MQTT"""
    settings = get_settings()
    try:
        mqtt_publish.single(
            topic,
            payload=json.dumps(payload),
            hostname=settings.mqtt_host,
            port=settings.mqtt_port,
        )
        logger.info(f"MQTT command sent: {topic} -> {payload}")
        return True
    except Exception as e:
        logger.error(f"MQTT publish failed: {e}")
        return False


def execute_control_ac(room: int, action: str, temperature: float | None = None) -> dict:
    """Execute AC control"""
    key = f"room_{room}"
    if key not in _device_status_cache:
        return {"success": False, "error": f"车间 {room} 不存在"}

    ac = _device_status_cache[key]["ac"]
    mqtt_topic = f"factory/room_{room}/ac/control"
    mqtt_payload = {"action": action}

    if action == "on":
        ac["power"] = "on"
    elif action == "off":
        ac["power"] = "off"
    elif action == "set_temp":
        if temperature is None:
            return {"success": False, "error": "set_temp action requires temperature parameter"}
        ac["target_temp"] = temperature
        ac["power"] = "on"  # setting temp auto-turns on
        mqtt_payload["temperature"] = temperature

    _publish_mqtt_command(mqtt_topic, mqtt_payload)

    return {
        "success": True,
        "room": room,
        "device": "空调",
        "current_state": ac,
    }


def execute_control_light(room: int, action: str, brightness: int | None = None) -> dict:
    """Execute lighting control"""
    key = f"room_{room}"
    if key not in _device_status_cache:
        return {"success": False, "error": f"车间 {room} 不存在"}

    light = _device_status_cache[key]["light"]
    mqtt_topic = f"factory/room_{room}/light/control"
    mqtt_payload = {"action": action}

    if action == "on":
        light["power"] = "on"
        if light["brightness"] == 0:
            light["brightness"] = 100
    elif action == "off":
        light["power"] = "off"
        light["brightness"] = 0
    elif action == "set_brightness":
        if brightness is None:
            return {"success": False, "error": "set_brightness action requires brightness parameter"}
        light["brightness"] = brightness
        light["power"] = "on" if brightness > 0 else "off"
        mqtt_payload["brightness"] = brightness

    _publish_mqtt_command(mqtt_topic, mqtt_payload)

    return {
        "success": True,
        "room": room,
        "device": "照明",
        "current_state": light,
    }


def execute_query_device_status(room: int) -> dict:
    """Query device status"""
    key = f"room_{room}"
    if key not in _device_status_cache:
        return {"success": False, "error": f"车间 {room} 不存在"}

    return {
        "success": True,
        "room": room,
        "devices": _device_status_cache[key],
    }


# ============================================================
# Tool Registry
# ============================================================

class ToolRegistry:
    """Tool registry - unified management of tool definitions and execution function mapping"""

    def __init__(self):
        self._tools: list[dict] = []           # JSON Schema definition list
        self._handlers: dict[str, Callable] = {}  # name -> execution function

    def register(self, schema: dict, handler: Callable):
        """Register a tool"""
        name = schema["function"]["name"]
        self._tools.append(schema)
        self._handlers[name] = handler
        logger.info(f"Tool registered: {name}")

    def get_tool_definitions(self) -> list[dict]:
        """Get all tool JSON Schema definitions (for LLM API)"""
        return self._tools

    def get_handler(self, name: str) -> Callable | None:
        """Get execution function by tool name"""
        return self._handlers.get(name)

    async def execute(self, name: str, **kwargs) -> dict:
        """Execute specified tool"""
        handler = self.get_handler(name)
        if handler is None:
            return {"success": False, "error": f"Unknown tool: {name}"}
        try:
            result = handler(**kwargs)
            logger.info(f"Tool executed: {name}({kwargs}) -> {result}")
            return result
        except Exception as e:
            logger.error(f"Tool execution failed: {name} - {e}")
            return {"success": False, "error": str(e)}

    def list_tools(self) -> list[str]:
        """List all registered tool names"""
        return list(self._handlers.keys())


# Global registry instance
registry = ToolRegistry()

# Register device control tools
for schema, handler in [
    (DEVICE_CONTROL_TOOLS[0], execute_control_ac),
    (DEVICE_CONTROL_TOOLS[1], execute_control_light),
    (DEVICE_CONTROL_TOOLS[2], execute_query_device_status),
]:
    registry.register(schema, handler)

# Register RAG knowledge retrieval tool (Day15)
registry.register(RAG_RETRIEVAL_TOOL, execute_query_device_knowledge)


def update_device_cache(room: str, device_type: str, data: dict):
    """Update device status cache from MQTT subscription (for mqtt/subscriber.py)"""
    if room in _device_status_cache and device_type in _device_status_cache[room]:
        _device_status_cache[room][device_type].update(data)
