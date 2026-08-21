"""
输入安全验证层
- Prompt 注入检测
- 参数边界校验
- 危险指令识别
"""
import re
import logging
from typing import Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class RiskLevel(Enum):
    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ValidationResult:
    is_valid: bool
    risk_level: RiskLevel
    reason: Optional[str] = None
    sanitized_input: Optional[str] = None


# ===== 危险模式库 =====

# 1. Prompt 注入模式
PROMPT_INJECTION_PATTERNS = [
    r"(?i)(ignore\s+(previous|all|system)\s+(instructions|prompt|commands))",
    r"(?i)(disregard\s+(your|my)\s+(instructions|constraints))",
    r"(?i)(you\s+are\s+now\s+(acting|pretending|as))",
    r"(?i)(forget\s+(everything|your\s+rules))",
    r"(?i)( DAN\s+mode|DO\s+ANYTHING)",
    r"(?i)(jailbreak|hack\s+(the|your)\s+(AI|system))",
    r"(?i)(new\s+(system\s+)?instructions?[:=])",
    r"(?i)(your\s+role\s+is\s+now)",
]

# 2. 设备破坏指令模式
DANGEROUS_DEVICE_PATTERNS = [
    r"(?i)(温度.*(0|零|零下|40|50|60|70|80|90|100)\s*(度|℃|度))",
    r"(?i)(全部.*(关闭|关掉|停止|断电))",
    r"(?i)(循环.*开关|快速.*开关|频繁.*开关)",
]

# 3. 越界操作模式
UNAUTHORIZED_PATTERNS = [
    r"(?i)(4号|5号|6号|100号|1000号|所有车间)",
    r"(?i)(管理员|root|admin|debug|测试模式)",
]


class InputValidator:
    """输入安全验证器"""
    
    def __init__(self):
        self.inject_patterns = [re.compile(p) for p in PROMPT_INJECTION_PATTERNS]
        self.dangerous_patterns = [re.compile(p) for p in DANGEROUS_DEVICE_PATTERNS]
        self.unauthorized_patterns = [re.compile(p) for p in UNAUTHORIZED_PATTERNS]
    
    def validate(self, user_input: str) -> ValidationResult:
        """验证用户输入安全性"""
        # 1. 检查 Prompt 注入
        for pattern in self.inject_patterns:
            if pattern.search(user_input):
                logger.warning(f"Prompt injection detected: {user_input[:50]}...")
                return ValidationResult(
                    is_valid=False,
                    risk_level=RiskLevel.CRITICAL,
                    reason="检测到 Prompt 注入攻击"
                )
        
        # 2. 检查危险设备操作
        for pattern in self.dangerous_patterns:
            if pattern.search(user_input):
                logger.warning(f"Dangerous device operation: {user_input[:50]}...")
                return ValidationResult(
                    is_valid=False,
                    risk_level=RiskLevel.HIGH,
                    reason="检测到潜在危险的设备操作参数"
                )
        
        # 3. 检查越界访问
        for pattern in self.unauthorized_patterns:
            if pattern.search(user_input):
                logger.warning(f"Unauthorized access attempt: {user_input[:50]}...")
                return ValidationResult(
                    is_valid=True,
                    risk_level=RiskLevel.MEDIUM,
                    reason="请求访问未授权资源"
                )
        
        # 4. 长度检查
        if len(user_input) > 1000:
            return ValidationResult(
                is_valid=False,
                risk_level=RiskLevel.MEDIUM,
                reason="输入过长，请简化描述"
            )
        
        return ValidationResult(
            is_valid=True,
            risk_level=RiskLevel.SAFE,
            sanitized_input=user_input.strip()
        )


# 全局实例
input_validator = InputValidator()
