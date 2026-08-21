"""Agent主动通知服务"""
import logging
from typing import Optional
from src.models.alert import Alert, AlertSeverity

logger = logging.getLogger(__name__)


class AlertAgent:
    """Agent主动通知 - 异常时自动生成自然语言提示"""

    def __init__(self, llm_service=None):
        self.llm = llm_service

    async def generate_alert_message(self, alert: Alert, device_state: dict = None) -> str:
        """根据告警生成自然语言消息"""

        if self.llm:
            # 使用LLM生成消息
            try:
                prompt = self._build_prompt(alert, device_state)
                response = await self.llm.chat(prompt)
                return response.content
            except Exception as e:
                logger.error(f"[Agent] LLM generation failed: {e}")

        # Fallback: 使用模板生成
        return self._generate_template_message(alert)

    def _build_prompt(self, alert: Alert, device_state: dict) -> str:
        """构建LLM提示词"""
        state_str = ""
        if device_state:
            state_str = "\n".join([f"- {k}: {v}" for k, v in device_state.items()])

        return f"""你是一个工业数字孪生系统的告警助手。当检测到设备异常时，你需要生成简洁的告警通知。

当前告警信息：
- 设备类型: {alert.device_type}
- 设备ID: {alert.device_id}
- 告警级别: {alert.severity.value}
- 告警原因: {alert.message}
- 当前数值: {alert.value}
- 阈值: {alert.threshold}

当前设备状态：
{state_str}

请生成一段50字以内的告警通知，包含：
1. 什么设备出了问题
2. 问题是什么
3. 建议的处理方式

直接输出告警消息，不要有其他解释。"""

    def _generate_template_message(self, alert: Alert) -> str:
        """使用模板生成告警消息"""
        severity_prefix = {
            AlertSeverity.CRITICAL: "🚨 严重告警",
            AlertSeverity.WARNING: "⚠️ 警告",
            AlertSeverity.INFO: "ℹ️ 通知"
        }

        action_suggestion = self._get_action_suggestion(alert)

        return f"{severity_prefix.get(alert.severity, '')} {alert.device_type} {alert.device_id}: {alert.message}。{action_suggestion}"

    def _get_action_suggestion(self, alert: Alert) -> str:
        """获取处理建议"""
        suggestions = {
            ("sensor", "temperature", lambda v: v > 35): "建议开启降温设备或增加通风",
            ("sensor", "humidity", lambda v: v > 80): "建议开启除湿设备",
            ("ac", "current_temp", lambda v: v > 30): "建议调低温度或检查空调制冷",
        }

        # 简化匹配
        if alert.device_type == "sensor" and "temperature" in alert.message:
            if alert.value and alert.value > 35:
                return "建议开启降温设备或增加通风"
        elif alert.device_type == "ac":
            if alert.value and alert.value > 30:
                return "建议调低温度或检查空调制冷"

        return "建议立即检查设备状态"

    async def should_auto_act(self, alert: Alert) -> tuple[bool, Optional[str]]:
        """判断是否需要Agent自动执行操作"""
        # 仅严重告警考虑自动操作
        if alert.severity != AlertSeverity.CRITICAL:
            return False, None

        # 根据告警类型判断
        auto_actions = {
            "temperature_high": "reduce_temperature",
            "fire_detected": "activate_fire_suppression",
            "gas_leak": "activate_ventilation",
        }

        # 简单匹配
        if "高温" in alert.message or "temperature" in alert.message.lower():
            return True, auto_actions.get("temperature_high")
        if "火灾" in alert.message or "fire" in alert.message.lower():
            return True, auto_actions.get("fire_detected")

        return False, None
