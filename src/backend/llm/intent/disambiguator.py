"""
歧义消解器 - 处理各类歧义情况

支持：
1. 指代消解（"那个空调" → 具体车间）
2. 相对值解析（"调高一点" → 具体数值）
3. 上下文补全
"""
import logging
from typing import Optional

from .types import DisambiguationType, StructuredIntent, IntentType, Slot

logger = logging.getLogger(__name__)


# 指代词映射
PRONOUN_MAP = {
    "那": "上", "它": "上", "这个": "当", "那个": "上",
    "此": "当", "该": "当", "这边": "当", "那里": "上",
}


class Disambiguator:
    """歧义消解器"""
    
    def __init__(self):
        pass
    
    def resolve(
        self, 
        intent: StructuredIntent, 
        conversation_id: str,
        device_state: Optional[dict] = None
    ) -> StructuredIntent:
        """
        消解意图中的歧义
        
        Args:
            intent: 待消解的意图
            conversation_id: 对话ID
            device_state: 当前设备状态
            
        Returns:
            消解后的意图（可能标记为需要澄清）
        """
        device_state = device_state or {}
        
        # 1. 检查是否需要消解
        if not self._needs_disambiguation(intent):
            return intent
        
        # 2. 尝试自动消解
        resolved = self._try_auto_resolve(intent, device_state)
        
        if resolved and resolved.confidence >= 0.8:
            logger.info(f"Auto-resolved disambiguation: {intent.disambiguation_type}")
            return resolved
        
        # 3. 标记需要用户澄清
        resolved = resolved or intent
        resolved.disambiguation_needed = True
        resolved.disambiguation_question = self._generate_clarification_question(
            resolved
        )
        
        return resolved
    
    def _needs_disambiguation(self, intent: StructuredIntent) -> bool:
        """检查意图是否包含需要消解的歧义"""
        
        # 检查"那个"类指代词
        for slot in intent.slots.values():
            if isinstance(slot.value, str):
                text = slot.value
                if any(pronoun in text for pronoun in PRONOUN_MAP.keys()):
                    intent.disambiguation_type = DisambiguationType.PRONOUN_REF
                    return True
        
        # 检查相对值
        if intent.disambiguation_type == DisambiguationType.RELATIVE_VALUE:
            return True
        
        # 检查置信度
        if intent.confidence < 0.7:
            intent.disambiguation_type = DisambiguationType.CONTEXT_DEPENDENT
            return True
        
        return False
    
    def _try_auto_resolve(
        self, 
        intent: StructuredIntent, 
        device_state: dict
    ) -> Optional[StructuredIntent]:
        """尝试自动消解歧义"""
        
        # 如果只有一个设备在运行，可以默认选择
        active_devices = [
            (room, dev) 
            for room, devices in device_state.items()
            for dev_type, dev in devices.items()
            if dev.get("status") == "on"
        ]
        
        if len(active_devices) == 1:
            # 只有一个设备在运行，可以确定"那个"指哪个
            room, device = active_devices[0]
            intent.slots["设备位置"] = Slot(
                name="设备位置",
                value=f"{room}号车间",
                original_text="那个（自动推断）",
                confidence=0.95
            )
            intent.confidence = max(intent.confidence, 0.9)
            intent.disambiguation_needed = False
            intent.disambiguation_type = None
            logger.info(f"Auto-resolved to {room}号车间 (only active device)")
            return intent
        
        # 尝试从历史对话中获取上下文
        # TODO: 接入 history_manager 获取上一轮提到的设备
        
        return None
    
    def _generate_clarification_question(
        self, 
        intent: StructuredIntent
    ) -> str:
        """生成澄清问题"""
        
        disambig_type = intent.disambiguation_type
        
        if disambig_type == DisambiguationType.PRONOUN_REF:
            return "请问您说的是哪个车间？是1号、2号还是3号车间？"
        
        if disambig_type == DisambiguationType.RELATIVE_VALUE:
            return "请问您想调到什么温度？"
        
        if disambig_type == DisambiguationType.MULTI_INTENT:
            return "我注意到您提到了多个操作，请问您想先执行哪个？"
        
        if disambig_type == DisambiguationType.CONTEXT_DEPENDENT:
            return "我不太确定您的意思，能否说得更具体一些？"
        
        return "请您确认一下具体要操作的设备和参数？"
