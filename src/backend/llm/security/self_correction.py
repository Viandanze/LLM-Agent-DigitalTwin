"""
Agent 自我纠错机制
"""
import logging
from typing import Callable, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class ErrorPattern(Enum):
    PARAM_MISMATCH = "param_mismatch"
    DEVICE_OFFLINE = "device_offline"
    COMMAND_FAILED = "command_failed"
    RESULT_ABSURD = "result_absurd"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


@dataclass
class CorrectionStrategy:
    error_pattern: ErrorPattern
    detection_rule: Callable
    correction_action: Callable


CORRECTION_STRATEGIES = [
    CorrectionStrategy(
        error_pattern=ErrorPattern.DEVICE_OFFLINE,
        detection_rule=lambda r: "offline" in str(r).lower() or "unreachable" in str(r).lower(),
        correction_action=lambda r: {"use_cache": True, "message": "使用缓存状态"}
    ),
    CorrectionStrategy(
        error_pattern=ErrorPattern.PARAM_MISMATCH,
        detection_rule=lambda r: "type" in str(r).lower() and "error" in str(r).lower(),
        correction_action=lambda r: {"convert_types": True}
    ),
    CorrectionStrategy(
        error_pattern=ErrorPattern.RESULT_ABSURD,
        detection_rule=lambda r: any(kw in str(r) for kw in ["temperature", "temp"]) and 
                                 any(c in str(r) for c in ["invalid", "range", "out of"]),
        correction_action=lambda r: {"clamp_values": True}
    ),
]


class SelfCorrectionEngine:
    """自我纠错引擎"""
    
    def __init__(self):
        self.strategies = CORRECTION_STRATEGIES
    
    def detect_error_pattern(self, error: Exception, context: dict) -> ErrorPattern:
        """检测错误模式"""
        error_str = str(error).lower()
        error_type = type(error).__name__
        
        for strategy in self.strategies:
            if strategy.error_pattern.value in error_type.lower():
                return strategy.error_pattern
            if strategy.detection_rule({"error": error, "context": context}):
                return strategy.error_pattern
        
        return ErrorPattern.UNKNOWN
    
    def get_correction(self, error_pattern: ErrorPattern, context: dict) -> Optional[dict]:
        """获取纠错方案"""
        for strategy in self.strategies:
            if strategy.error_pattern == error_pattern:
                return strategy.correction_action(context)
        return None


# 全局实例
self_correction_engine = SelfCorrectionEngine()
