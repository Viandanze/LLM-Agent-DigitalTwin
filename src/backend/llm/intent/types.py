"""
意图识别相关数据类型定义
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class IntentType(Enum):
    """意图类型枚举"""
    CONTROL_DEVICE = "control_device"       # 控制设备
    QUERY_STATUS = "query_status"            # 查询状态
    SCENE_SWITCH = "scene_switch"            # 切换场景
    ALARM_HANDLE = "alarm_handle"            # 告警处理
    BATCH_OPERATION = "batch_operation"      # 批量操作
    UNKNOWN = "unknown"                      # 未知


class DisambiguationType(Enum):
    """歧义类型"""
    PRONOUN_REF = "pronoun_reference"        # 指代歧义（"那个空调"）
    RELATIVE_VALUE = "relative_value"        # 相对值（"调高一点"）
    MULTI_INTENT = "multi_intent"            # 多意图复合
    AMBIGUOUS_WORD = "ambiguous_word"        # 词汇歧义（"打开"）
    CONTEXT_DEPENDENT = "context_dependent" # 上下文依赖


@dataclass
class Slot:
    """槽位定义"""
    name: str
    value: Any
    original_text: str  # 用户原始表达
    confidence: float = 1.0
    extracted: bool = True  # 是否从文本中提取


@dataclass
class StructuredIntent:
    """
    结构化意图（经过解析和校验的意图）
    
    相比直接让LLM输出，这里先做意图识别和参数提取，
    再传给ReAct执行，提高准确率
    """
    intent_type: IntentType
    tool_name: str
    
    # 槽位字典
    slots: dict[str, Slot] = field(default_factory=dict)
    
    # 置信度
    confidence: float = 1.0
    
    # 歧义信息
    disambiguation_needed: bool = False
    disambiguation_type: Optional[DisambiguationType] = None
    disambiguation_question: Optional[str] = None
    
    # 候选意图（用于多意图场景）
    alternatives: list["StructuredIntent"] = field(default_factory=list)
    
    # 原始文本
    raw_text: str = ""
    
    def get_slot_value(self, name: str, default: Any = None) -> Any:
        """获取槽位值"""
        slot = self.slots.get(name)
        return slot.value if slot else default
    
    def is_valid(self) -> bool:
        """检查意图是否有效"""
        return (
            not self.disambiguation_needed and
            self.confidence >= 0.7 and
            self.intent_type != IntentType.UNKNOWN
        )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "intent_type": self.intent_type.value,
            "tool_name": self.tool_name,
            "slots": {
                name: {
                    "value": slot.value,
                    "original_text": slot.original_text,
                    "confidence": slot.confidence,
                }
                for name, slot in self.slots.items()
            },
            "confidence": self.confidence,
            "disambiguation_needed": self.disambiguation_needed,
            "disambiguation_type": self.disambiguation_type.value if self.disambiguation_type else None,
            "disambiguation_question": self.disambiguation_question,
            "raw_text": self.raw_text,
        }
