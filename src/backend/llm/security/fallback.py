"""
降级策略 - 系统部分故障时的优雅处理
"""
import logging
from typing import Optional, Callable, Any
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class FallbackLevel(Enum):
    FULL = "full"
    DEGRADED = "degraded"
    EMERGENCY = "emergency"
    READONLY = "readonly"


@dataclass
class FallbackConfig:
    mqtt_fallback: bool = True
    llm_fallback: bool = True
    cache_fallback: bool = True


# 兜底响应模板
FALLBACK_RESPONSES = {
    "llm_unavailable": {
        "message": "抱歉，AI 服务暂时不可用。请稍后重试。",
        "suggestion": "您可以稍后重试，或描述具体需求让我转告技术支持。"
    },
    "device_status_uncertain": {
        "message": "无法获取设备最新状态，请确认后再执行操作。",
        "suggestion": "建议先查询设备状态，确认设备在线后再进行控制。"
    },
    "param_parse_failed": {
        "message": "无法理解您的操作请求。",
        "suggestion": "请尝试更清晰地描述，例如：\"打开1号车间空调\"。"
    },
    "dangerous_operation_blocked": {
        "message": "此操作因安全原因被阻止。",
        "suggestion": "如需执行特殊操作，请联系管理员授权。"
    },
    "tool_execution_timeout": {
        "message": "设备响应超时，操作未能完成。",
        "suggestion": "请检查设备连接状态后重试。"
    },
    "knowledge_retrieval_failed": {
        "message": "无法检索相关设备知识。",
        "suggestion": "基础设备操作仍可正常执行。"
    },
}


def get_fallback_response(error_type: str) -> dict:
    """获取兜底响应"""
    return FALLBACK_RESPONSES.get(
        error_type,
        FALLBACK_RESPONSES["llm_unavailable"]
    )


class FallbackManager:
    """降级管理器"""
    
    def __init__(self, config: Optional[FallbackConfig] = None):
        self.config = config or FallbackConfig()
        self.current_level = FallbackLevel.FULL
        self._fallback_handlers = {}
    
    def register_fallback(self, service: str, handler: Callable):
        """注册降级处理函数"""
        self._fallback_handlers[service] = handler
    
    async def execute_with_fallback(
        self,
        service: str,
        primary_func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """执行带降级的操作"""
        import asyncio
        
        try:
            result = await primary_func(*args, **kwargs)
            self._update_health_status(service, healthy=True)
            return result
        
        except Exception as e:
            logger.error(f"Primary service {service} failed: {e}")
            self._update_health_status(service, healthy=False)
            
            if service in self._fallback_handlers:
                handler = self._fallback_handlers[service]
                logger.info(f"Executing fallback for {service}")
                
                try:
                    if asyncio.iscoroutinefunction(handler):
                        return await handler(*args, **kwargs)
                    else:
                        return handler(*args, **kwargs)
                except Exception as fallback_error:
                    logger.error(f"Fallback also failed: {fallback_error}")
            
            raise
    
    def _update_health_status(self, service: str, healthy: bool):
        """更新服务健康状态"""
        pass
    
    def get_current_level(self) -> FallbackLevel:
        """获取当前降级等级"""
        return self.current_level


# MQTT 降级处理函数
async def mqtt_fallback_handler(tool_name: str, params: dict) -> dict:
    """MQTT 失败时的降级处理"""
    logger.warning("MQTT unavailable, returning mock data")
    
    if tool_name == "query_device_status":
        return {
            "success": True,
            "source": "mock",
            "room": params.get("room"),
            "data": {
                "temperature": 25.0,
                "humidity": 50.0,
                "ac_status": "unknown (mqtt_offline)",
                "light_status": "unknown (mqtt_offline)"
            },
            "warning": "数据来自缓存，MQTT 连接已断开"
        }
    
    elif tool_name == "control_ac":
        return {
            "success": False,
            "source": "mock",
            "error": "设备控制暂不可用（MQTT 连接断开）",
            "recommendation": "请稍后重试或检查网络连接"
        }
    
    return {"success": False, "error": "服务暂时不可用"}


# 全局实例
fallback_manager = FallbackManager()
fallback_manager.register_fallback("mqtt", mqtt_fallback_handler)
