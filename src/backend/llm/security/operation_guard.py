"""
操作安全守卫
- 高风险操作标记
- 二次确认机制
- 操作日志审计
"""
import logging
from typing import Optional, List, Callable
from dataclasses import dataclass
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class OperationRisk(Enum):
    """操作风险等级"""
    NORMAL = 1
    SENSITIVE = 2
    DANGEROUS = 3


@dataclass
class OperationContext:
    tool_name: str
    tool_args: dict
    risk_level: OperationRisk
    requires_confirmation: bool = False
    confirmed: bool = False
    confirmed_by: Optional[str] = None
    confirmed_at: Optional[datetime] = None


@dataclass
class RiskRule:
    tool_name: str
    risk_level: OperationRisk
    condition: Optional[Callable[[dict], bool]] = None
    
    def matches(self, tool_name: str, tool_args: dict) -> bool:
        if self.tool_name != tool_name:
            return False
        if self.condition is None:
            return True
        return self.condition(tool_args)


RISK_RULES: List[RiskRule] = [
    RiskRule(
        tool_name="control_ac",
        risk_level=OperationRisk.DANGEROUS,
        condition=lambda args: (
            args.get("action") == "set_temp" and
            args.get("temperature", 25) not in range(18, 28)
        )
    ),
    RiskRule(
        tool_name="control_all_rooms",
        risk_level=OperationRisk.SENSITIVE,
    ),
    RiskRule(
        tool_name="control_all_devices",
        risk_level=OperationRisk.SENSITIVE,
        condition=lambda args: args.get("action") == "all_off"
    ),
]


class OperationGuard:
    """操作安全守卫"""
    
    def __init__(self):
        self.rules = RISK_RULES
        self.pending_confirmations: dict = {}
    
    def assess_operation(self, tool_name: str, tool_args: dict) -> OperationContext:
        """评估操作风险"""
        risk_level = OperationRisk.NORMAL
        
        for rule in self.rules:
            if rule.matches(tool_name, tool_args):
                risk_level = rule.risk_level
                break
        
        return OperationContext(
            tool_name=tool_name,
            tool_args=tool_args,
            risk_level=risk_level,
            requires_confirmation=risk_level.value >= OperationRisk.SENSITIVE.value
        )
    
    def requires_confirmation(self, tool_name: str, tool_args: dict) -> bool:
        """检查是否需要二次确认"""
        context = self.assess_operation(tool_name, tool_args)
        return context.requires_confirmation
    
    def store_pending(self, session_id: str, context: OperationContext):
        """存储待确认操作"""
        self.pending_confirmations[session_id] = context
    
    def get_pending(self, session_id: str) -> Optional[OperationContext]:
        """获取待确认操作"""
        return self.pending_confirmations.get(session_id)
    
    def confirm_operation(self, session_id: str, confirmed: bool, user_id: str = "anonymous") -> bool:
        """确认或取消待定操作"""
        if session_id not in self.pending_confirmations:
            return False
        
        context = self.pending_confirmations[session_id]
        context.confirmed = confirmed
        context.confirmed_by = user_id
        context.confirmed_at = datetime.now()
        
        if confirmed:
            logger.info(f"Operation confirmed: {context.tool_name} by {user_id}")
        else:
            logger.info(f"Operation cancelled: {context.tool_name} by {user_id}")
        
        return confirmed
    
    def generate_confirmation_message(self, context: OperationContext) -> str:
        """生成确认提示消息"""
        import json
        args_str = json.dumps(context.tool_args, ensure_ascii=False)
        
        if context.risk_level == OperationRisk.DANGEROUS:
            return (
                f"⚠️ **危险操作警告**\n\n"
                f"即将执行: `{context.tool_name}`\n"
                f"参数: `{args_str}`\n\n"
                f"此操作可能影响生产安全，请确认是否继续。"
            )
        else:
            return (
                f"📋 **操作确认**\n\n"
                f"即将执行: `{context.tool_name}`\n"
                f"参数: `{args_str}`\n\n"
                f"确认执行吗？"
            )


# 全局实例
operation_guard = OperationGuard()
