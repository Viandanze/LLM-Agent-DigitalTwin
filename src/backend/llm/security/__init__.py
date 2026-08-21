"""
安全模块统一导出
"""
from .validator import InputValidator, input_validator, RiskLevel
from .operation_guard import (
    OperationGuard, operation_guard, 
    OperationRisk, OperationContext
)
from .param_validator import ParameterValidator, param_validator
from .retry_policy import RetryConfig, RetryStrategy, with_retry
from .fallback import FallbackManager, fallback_manager, FallbackLevel, get_fallback_response, FALLBACK_RESPONSES
from .hallucination_guard import HallucinationGuard, hallucination_guard
from .self_correction import (
    SelfCorrectionEngine, self_correction_engine,
    ErrorPattern, CorrectionStrategy
)

__all__ = [
    # 验证器
    "InputValidator", "input_validator", "RiskLevel",
    # 操作守卫
    "OperationGuard", "operation_guard", "OperationRisk", "OperationContext",
    # 参数验证
    "ParameterValidator", "param_validator",
    # 重试策略
    "RetryConfig", "RetryStrategy", "with_retry",
    # 降级管理
    "FallbackManager", "fallback_manager", "FallbackLevel",
    "get_fallback_response", "FALLBACK_RESPONSES",
    # 幻觉检测
    "HallucinationGuard", "hallucination_guard",
    # 自我纠错
    "SelfCorrectionEngine", "self_correction_engine",
    "ErrorPattern", "CorrectionStrategy",
]
