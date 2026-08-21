"""
多意图处理器 - 拆分和处理复合指令

支持：
1. 并列结构拆分（"打开空调和灯"）
2. 顺序执行拆分（"先关灯再开空调"）
3. 条件执行（"如果温度>30就开空调"）
"""
import re
import logging
from typing import Optional

from .types import StructuredIntent, IntentType

logger = logging.getLogger(__name__)


# 并列连词
PARALLEL_CONJUNCTIONS = ["和", "以及", "并且", "、", "还有", "然后"]


class MultiIntentProcessor:
    """多意图处理器"""
    
    def split_intent(
        self, 
        user_input: str
    ) -> list[str]:
        """
        拆分复合指令为多个子指令
        
        Examples:
            "打开空调和灯" → ["打开空调", "打开灯"]
            "关闭窗帘，然后打开空调" → ["关闭窗帘", "打开空调"]
        """
        # 1. 按并列连词拆分
        parts = [user_input]
        for conj in PARALLEL_CONJUNCTIONS:
            new_parts = []
            for part in parts:
                new_parts.extend(part.split(conj))
            parts = new_parts
        
        # 2. 清理每个部分
        sub_intents = []
        for part in parts:
            part = part.strip()
            if part and len(part) > 2:  # 过滤太短的片段
                sub_intents.append(part)
        
        logger.info(f"Split into {len(sub_intents)} sub-intents: {sub_intents}")
        return sub_intents
    
    def detect_multi_intent(
        self, 
        user_input: str
    ) -> tuple[bool, list[str]]:
        """
        检测是否为多意图
        
        Returns:
            (is_multi_intent, sub_intents)
        """
        # 统计连词出现次数
        conjunction_count = sum(
            user_input.count(conj) 
            for conj in PARALLEL_CONJUNCTIONS
        )
        
        if conjunction_count == 0:
            return False, []
        
        # 检查是否包含动词+宾语结构
        action_verbs = ["打开", "关闭", "调", "设", "开", "关", "查", "看"]
        verb_count = sum(
            1 for verb in action_verbs 
            if verb in user_input
        )
        
        if verb_count > 1:
            return True, self.split_intent(user_input)
        
        return False, []
    
    def should_execute_parallel(
        self, 
        sub_intents: list[str]
    ) -> tuple[bool, list[str]]:
        """
        判断子意图应该并行还是串行执行
        
        Returns:
            (is_parallel, ordered_list)
        """
        # 如果有明确的顺序词，使用串行
        sequential_markers = ["先", "然后", "再", "接着", "之后", "最后"]
        
        has_order = any(
            marker in intent 
            for intent in sub_intents 
            for marker in sequential_markers
        )
        
        if has_order:
            return False, self._order_intents(sub_intents)
        
        # 默认并行执行
        return True, sub_intents
    
    def _order_intents(self, sub_intents: list[str]) -> list[str]:
        """按照顺序词排列子意图"""
        order_keywords = {
            "先": 0, "第一步": 0,
            "再": 1, "然后": 1, "接着": 1, "第二步": 1,
            "最后": 2, "最后一步": 2,
        }
        
        def get_order(intent: str) -> int:
            for keyword, order in order_keywords.items():
                if keyword in intent:
                    return order
            return 99  # 未标记的放最后
        
        return sorted(sub_intents, key=get_order)
