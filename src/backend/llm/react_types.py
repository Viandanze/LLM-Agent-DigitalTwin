"""
ReAct Agent 相关数据类型定义
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional
import time


class StepType(Enum):
    """ReAct 循环中步骤的类型"""
    THOUGHT = "thought"           # LLM 思考
    ACTION = "action"             # 执行工具
    OBSERVATION = "observation"    # 观察结果
    FINAL = "final"               # 最终回复
    ERROR = "error"               # 错误


class ActionType(Enum):
    """行动类型"""
    TOOL_CALL = "tool_call"       # 调用工具
    FINISH = "finish"             # 完成任务
    ASK_CLARIFICATION = "ask_clarification"  # 请求澄清


@dataclass
class ReActStep:
    """ReAct 单个步骤"""
    step_id: int
    step_type: StepType
    
    # 思考内容（所有步骤都有）
    thought: Optional[str] = None
    
    # 工具调用（ACTION 类型）
    tool_name: Optional[str] = None
    tool_args: Optional[dict] = None
    tool_result: Optional[Any] = None
    
    # 最终回复（FINAL 类型）
    final_response: Optional[str] = None
    
    # 元数据
    timestamp: float = field(default_factory=time.time)
    error: Optional[str] = None
    latency_ms: Optional[float] = None
    
    def to_stream_dict(self) -> dict:
        """转换为流式输出字典"""
        result = {
            "type": self.step_type.value,
            "step_id": self.step_id,
            "timestamp": self.timestamp,
        }
        
        if self.thought:
            result["thought"] = self.thought
        if self.tool_name:
            result["tool_name"] = self.tool_name
        if self.tool_args:
            result["tool_args"] = self.tool_args
        if self.tool_result is not None:
            result["tool_result"] = self.tool_result
        if self.final_response:
            result["final_response"] = self.final_response
        if self.error:
            result["error"] = self.error
        if self.latency_ms:
            result["latency_ms"] = self.latency_ms
            
        return result


@dataclass
class ReActResult:
    """ReAct 执行结果"""
    success: bool
    steps: list[ReActStep] = field(default_factory=list)
    final_response: Optional[str] = None
    iterations: int = 0
    total_latency_ms: float = 0.0
    error: Optional[str] = None
    
    # 执行的工具列表（用于分析）
    tools_used: list[str] = field(default_factory=list)
    
    def to_summary(self) -> dict:
        """转换为摘要字典"""
        return {
            "success": self.success,
            "iterations": self.iterations,
            "total_latency_ms": self.total_latency_ms,
            "steps_count": len(self.steps),
            "tools_used": self.tools_used,
            "final_response": self.final_response,
            "error": self.error,
        }
