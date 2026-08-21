"""
意图识别优化模块

核心组件：
- IntentRecognizer: 意图识别器
- SlotExtractor: 参数提取器
- Disambiguator: 歧义消解器
- MultiIntentProcessor: 多意图处理器
- SlotValidator: 参数校验器
"""
from .types import (
    IntentType,
    DisambiguationType,
    Slot,
    StructuredIntent,
)
from .recognizer import IntentRecognizer
from .extractor import SlotExtractor
from .disambiguator import Disambiguator
from .multi_intent import MultiIntentProcessor
from .validator import SlotValidator, ValidationError

__all__ = [
    "IntentType",
    "DisambiguationType",
    "Slot",
    "StructuredIntent",
    "IntentRecognizer",
    "SlotExtractor",
    "Disambiguator",
    "MultiIntentProcessor",
    "SlotValidator",
    "ValidationError",
]
