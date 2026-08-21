"""
意图识别器 - 核心职责：
1. 上下文增强（注入对话历史）
2. 意图分类
3. 置信度评估
"""
import json
import logging
from typing import Optional

from ..client import get_llm_client
from ..history import history_manager
from .types import IntentType, StructuredIntent

logger = logging.getLogger(__name__)


# 意图识别系统提示词
INTENT_RECOGNITION_PROMPT = """你是一个工业数字孪生系统的意图识别专家。

你的任务是从用户输入中识别出真实的操作意图，并提取关键参数。

## 可识别的意图类型：
1. control_device - 控制设备（如开关空调、调节灯光）
2. query_status - 查询设备状态（如查看温度、检查设备）
3. scene_switch - 切换场景（如切换到3号车间）
4. alarm_handle - 告警处理（如查看告警、处理告警）
5. batch_operation - 批量操作（如关闭所有空调）
6. unknown - 无法识别的意图

## 意图-工具映射：
- control_device + 设备类型=空调 → control_ac
- control_device + 设备类型=照明 → control_light
- control_device + 设备类型=阀门 → control_valve
- query_status → query_device_status / get_all_devices_status
- scene_switch → switch_scene
- alarm_handle → query_alarms / get_realtime_alerts
- batch_operation → batch_control

## 输出格式要求：
你必须输出一个合法的JSON对象，包含以下字段：
{
    "intent": "意图类型（必须是上述6种之一）",
    "confidence": 置信度（0.0-1.0）,
    "slots": {
        "设备类型": "空调/照明/阀门/通用",
        "设备位置": "1号车间/2号车间/3号车间/所有车间",
        "操作": "打开/关闭/调高/调低/设置",
        "数值": 具体的数值（如果需要）,
        "单位": "温度/亮度/百分比"（如果需要）
    },
    "reasoning": "你的推理过程",
    "needs_clarification": false,
    "clarification_question": null
}

## 重要规则：
1. 设备位置必须是1/2/3号车间之一，或者是"所有车间"
2. 温度范围是16-30度
3. 如果用户没有指定设备位置但需要，设为null
4. 如果置信度<0.7，设置needs_clarification=true并生成clarification_question
5. "打开空调"和"开空调"都识别为control_device
6. "调到25度"意味着设置温度为25度
7. 只输出JSON，不要输出其他内容

{context_section}

现在识别以下用户输入：
"{user_input}"
"""


# 对话历史上下文模板
CONTEXT_TEMPLATE = """
## 对话历史（用于消歧）：
{history}

当前输入: "{user_input}"
请结合历史对话理解当前输入中的指代词（如"那个"、"它"、省略的主语）。
"""


class IntentRecognizer:
    """意图识别器"""
    
    def __init__(self, confidence_threshold: float = 0.7):
        self.client = get_llm_client()
        self.confidence_threshold = confidence_threshold
        
        # 意图-工具映射表
        self.intent_tool_map = {
            (IntentType.CONTROL_DEVICE, "空调"): "control_ac",
            (IntentType.CONTROL_DEVICE, "照明"): "control_light",
            (IntentType.CONTROL_DEVICE, "阀门"): "control_valve",
            (IntentType.CONTROL_DEVICE, "通用"): "control_device",
            (IntentType.QUERY_STATUS, None): "query_device_status",
            (IntentType.SCENE_SWITCH, None): "switch_scene",
            (IntentType.ALARM_HANDLE, None): "query_alarms",
            (IntentType.BATCH_OPERATION, None): "batch_control",
        }
    
    def _build_context(self, user_input: str, conversation_id: str) -> str:
        """构建上下文增强的提示词"""
        # 获取最近3轮对话历史
        conv = history_manager.get_or_create(conversation_id)
        messages = conv.get_messages()
        
        # 提取最近3轮（去除系统消息）
        history_lines = []
        user_msgs = [m for m in messages if m.get("role") == "user"][-3:]
        
        for i, msg in enumerate(user_msgs):
            content = msg.get("content", "")
            history_lines.append(f"轮次{i+1}: {content}")
        
        if history_lines:
            return CONTEXT_TEMPLATE.format(
                history="\n".join(history_lines),
                user_input=user_input
            )
        return ""
    
    async def recognize(
        self, 
        user_input: str, 
        conversation_id: str
    ) -> StructuredIntent:
        """
        识别用户意图
        
        Args:
            user_input: 用户输入
            conversation_id: 对话ID
            
        Returns:
            StructuredIntent: 结构化意图
        """
        # 1. 构建提示词（包含上下文）
        context = self._build_context(user_input, conversation_id)
        prompt = INTENT_RECOGNITION_PROMPT.format(
            user_input=user_input,
            context_section=context
        )
        
        # 2. 调用 LLM
        try:
            response = await self.client.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,  # 低温度保证稳定性
            )
            content = response.content
            
            # 3. 解析响应
            intent_data = json.loads(content)
            
            # 4. 转换为 StructuredIntent
            intent_type_str = intent_data.get("intent", "unknown")
            try:
                intent_type = IntentType(intent_type_str)
            except ValueError:
                intent_type = IntentType.UNKNOWN
            
            # 5. 确定工具名
            device_type = intent_data.get("slots", {}).get("设备类型")
            tool_name = self._map_intent_to_tool(intent_type, device_type)
            
            # 6. 构建结构化意图
            structured = StructuredIntent(
                intent_type=intent_type,
                tool_name=tool_name,
                confidence=intent_data.get("confidence", 0.5),
                raw_text=user_input,
                disambiguation_needed=intent_data.get("needs_clarification", False),
                disambiguation_question=intent_data.get("clarification_question"),
            )
            
            # 7. 提取槽位
            slots_data = intent_data.get("slots", {})
            for slot_name, slot_value in slots_data.items():
                if slot_value is not None:
                    structured.slots[slot_name] = Slot(
                        name=slot_name,
                        value=slot_value,
                        original_text=str(slot_value)
                    )
            
            logger.info(f"Intent recognized: {intent_type.value}, confidence={structured.confidence}")
            return structured
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response: {e}")
            return StructuredIntent(
                intent_type=IntentType.UNKNOWN,
                tool_name="",
                confidence=0.0,
                raw_text=user_input,
            )
        except Exception as e:
            logger.error(f"Intent recognition failed: {e}")
            return StructuredIntent(
                intent_type=IntentType.UNKNOWN,
                tool_name="",
                confidence=0.0,
                raw_text=user_input,
            )
    
    def _map_intent_to_tool(
        self, 
        intent_type: IntentType, 
        device_type: Optional[str]
    ) -> str:
        """将意图类型映射到具体工具"""
        key = (intent_type, device_type)
        return self.intent_tool_map.get(key, "")
