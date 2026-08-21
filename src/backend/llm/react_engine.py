"""
ReAct Agent 循环引擎

核心职责：
1. 管理 ReAct 循环的完整生命周期
2. 构建思考提示词（Thought Prompt）
3. 解析 LLM 响应，区分思考和行动
4. 执行工具并收集观察结果
5. 支持流式输出中间步骤
6. 处理超时、中断、错误恢复
"""
import json
import logging
import time
from typing import AsyncIterator, Optional, Callable, Any

from .client import get_llm_client
from .tools import registry
from .history import history_manager
from .react_types import (
    ReActStep, ReActResult, StepType
)
from ..core.config import get_settings

logger = logging.getLogger(__name__)


# ============================================================
# ReAct 系统提示词模板
# ============================================================

REACT_SYSTEM_PROMPT = """你是一个工业数字孪生系统的智能助手，名字叫"智工"。

你的工作方式是 ReAct (Reason + Act) 循环：
1. 思考 (Thought): 分析当前任务，决定下一步行动
2. 行动 (Action): 调用工具执行操作
3. 观察 (Observation): 收集执行结果，继续推理

**重要规则**:
- 每一步都要先思考，再决定是否调用工具
- 复杂任务拆分成多个简单步骤
- 工具调用要提供完整的参数
- 每次只调用一个工具
- 如果任务完成，用 "FINISH" 标记结束

**判断何时检索知识库**:
当用户询问以下类型问题时，应该先调用 query_device_knowledge 工具获取设备手册信息：
1. 设备操作方法："怎么打开/关闭/调节..."、"如何操作..."
2. 设备参数规格："参数范围是多少"、"功率/温度/压力..."
3. 故障诊断："报错了"、"故障代码E01"、"不工作了..."
4. 维护规程："如何保养"、"多久维护一次"、"清洁方法..."
5. 安全规范："安全操作"、"注意事项"、"禁止..."

**可用工具**:
{tool_schemas}

**思考格式**:
当需要调用工具时，按以下格式回复：
```
Thought: [你的思考过程，为什么要调用这个工具]
Action: [工具名称]
Action_Args: [JSON格式的工具参数]
```

当任务完成时：
```
Thought: [总结你完成的工作]
FINISH: [给用户的最终回复]
```

**重要**: 当检索到设备手册内容后，将检索结果作为重要参考信息，
在回复中体现你参考了设备手册的具体内容（如"根据设备手册..."）。

现在开始！"""


class ReActEngine:
    """ReAct 循环引擎"""
    
    def __init__(self, max_iterations: Optional[int] = None):
        self.settings = get_settings()
        self.max_iterations = max_iterations or self.settings.agent_max_iterations
        self.client = get_llm_client()
        
    def _build_system_prompt(self) -> str:
        """构建 ReAct 系统提示词"""
        tools = registry.get_tool_definitions()
        
        # 将工具定义转为可读字符串
        tool_schemas = []
        for tool in tools:
            func = tool.get("function", {})
            name = func.get("name", "unknown")
            desc = func.get("description", "")
            params = func.get("parameters", {})
            props = params.get("properties", {})
            
            # 构建参数描述
            param_strs = []
            for pname, pval in props.items():
                ptype = pval.get("type", "any")
                pdesc = pval.get("description", "")
                param_strs.append(f"  - {pname} ({ptype}): {pdesc}")
            
            param_block = "\n".join(param_strs) if param_strs else "  (无参数)"
            
            tool_schemas.append(f"""
工具: {name}
  说明: {desc}
  参数:
{param_block}
""")
        
        return REACT_SYSTEM_PROMPT.format(tool_schemas="\n".join(tool_schemas))
    
    def _parse_llm_response(self, content: str) -> tuple[str, Optional[str], Optional[dict]]:
        """
        解析 LLM 响应，提取思考和行动
        
        Returns:
            (thought, action_name, action_args)
        """
        thought = None
        action_name = None
        action_args = None
        
        lines = content.split("\n")
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # 提取思考
            if line.startswith("Thought:"):
                thought = line[8:].strip()
            
            # 提取行动
            elif line.startswith("Action:"):
                action_name = line[7:].strip()
                # 检查后续行是否是 Action_Args
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if next_line.startswith("Action_Args:"):
                        args_str = next_line[12:].strip()
                        try:
                            action_args = json.loads(args_str)
                        except json.JSONDecodeError:
                            action_args = {"raw": args_str}
            
            # 提取结束标记
            elif line.startswith("FINISH:"):
                action_name = "FINISH"
                action_args = {"final": line[7:].strip()}
        
        return thought, action_name, action_args
    
    async def _execute_tool(
        self, 
        tool_name: str, 
        tool_args: dict
    ) -> tuple[bool, Any, Optional[str]]:
        """执行工具"""
        start_time = time.time()
        
        try:
            result = await registry.execute(tool_name, tool_args)
            latency = (time.time() - start_time) * 1000
            logger.info(f"Tool {tool_name} executed in {latency:.1f}ms")
            return True, result, None
        except Exception as e:
            latency = (time.time() - start_time) * 1000
            logger.error(f"Tool {tool_name} failed: {e}")
            return False, None, str(e)
    
    async def run(
        self,
        user_message: str,
        conversation_id: str,
        stream_callback: Optional[Callable] = None,
    ) -> ReActResult:
        """
        运行 ReAct 循环（同步版本，返回完整结果）
        
        Args:
            user_message: 用户输入
            conversation_id: 对话 ID
            stream_callback: 流式回调，每一步完成后调用
            
        Returns:
            ReActResult: 执行结果
        """
        start_time = time.time()
        steps = []
        tools_used = []
        
        # 1. 初始化对话历史
        conv = history_manager.get_or_create(
            conversation_id,
            system_prompt=self._build_system_prompt(),
        )
        conv.add_user_message(user_message)
        
        # 2. ReAct 循环
        for iteration in range(self.max_iterations):
            step_start = time.time()
            logger.info(f"ReAct iteration {iteration + 1}/{self.max_iterations}")
            
            # 调用 LLM
            try:
                response = await self.client.chat(
                    messages=conv.get_messages(),
                    tools=None,  # ReAct 模式不用 tools 参数
                    stream=False,
                )
            except Exception as e:
                return ReActResult(
                    success=False,
                    error=f"LLM 调用失败: {str(e)}",
                    iterations=iteration + 1,
                    total_latency_ms=(time.time() - start_time) * 1000,
                )
            
            content = response.get("content", "")
            
            # 解析响应
            thought, action_name, action_args = self._parse_llm_response(content)
            
            # 创建思考步骤
            thought_step = ReActStep(
                step_id=len(steps),
                step_type=StepType.THOUGHT,
                thought=thought or content[:200],  # 兜底取前200字
            )
            steps.append(thought_step)
            
            if stream_callback:
                await stream_callback(thought_step)
            
            # 检查是否结束
            if action_name == "FINISH":
                final_response = action_args.get("final", content) if action_args else content
                
                thought_step.step_type = StepType.FINAL
                thought_step.final_response = final_response
                
                conv.add_assistant_message(content)
                
                return ReActResult(
                    success=True,
                    steps=steps,
                    final_response=final_response,
                    iterations=iteration + 1,
                    total_latency_ms=(time.time() - start_time) * 1000,
                    tools_used=tools_used,
                )
            
            # 执行工具
            if action_name and action_name not in ["FINISH", "thought", "Thought"]:
                tool_start = time.time()
                
                success, tool_result, error = await self._execute_tool(
                    action_name, action_args or {}
                )
                
                tool_latency = (time.time() - tool_start) * 1000
                
                # 创建工具执行步骤
                action_step = ReActStep(
                    step_id=len(steps),
                    step_type=StepType.ACTION,
                    tool_name=action_name,
                    tool_args=action_args,
                    tool_result=tool_result if success else None,
                    error=error,
                    latency_ms=tool_latency,
                )
                steps.append(action_step)
                tools_used.append(action_name)
                
                if stream_callback:
                    await stream_callback(action_step)
                
                # 将结果加入对话历史
                obs_text = f"工具 {action_name} 执行结果: {tool_result}" if success else f"工具执行失败: {error}"
                observation_step = ReActStep(
                    step_id=len(steps),
                    step_type=StepType.OBSERVATION,
                    thought=obs_text,
                    tool_result=tool_result,
                )
                steps.append(observation_step)
                
                # 添加到对话历史
                conv.add_assistant_message(
                    f"Thought: {thought}\nAction: {action_name}\nAction_Args: {json.dumps(action_args or {})}"
                )
                conv.add_user_message(f"观察结果: {obs_text}")
                
                if stream_callback:
                    await stream_callback(observation_step)
            else:
                # 没有有效行动，尝试从原始内容中提取回复
                logger.warning(f"No valid action in iteration {iteration}")
                conv.add_assistant_message(content)
                
                return ReActResult(
                    success=True,
                    steps=steps,
                    final_response=content,
                    iterations=iteration + 1,
                    total_latency_ms=(time.time() - start_time) * 1000,
                    tools_used=tools_used,
                )
        
        # 达到最大迭代次数
        return ReActResult(
            success=False,
            steps=steps,
            error=f"达到最大迭代次数 ({self.max_iterations})，任务未完成",
            iterations=self.max_iterations,
            total_latency_ms=(time.time() - start_time) * 1000,
            tools_used=tools_used,
        )
    
    async def run_stream(
        self,
        user_message: str,
        conversation_id: str,
    ) -> AsyncIterator[dict]:
        """
        运行 ReAct 循环（流式版本）
        
        Yields:
            dict: 每个步骤的详细信息
        """
        async def stream_callback(step: ReActStep):
            yield step.to_stream_dict()
        
        result = await self.run(
            user_message=user_message,
            conversation_id=conversation_id,
            stream_callback=stream_callback,
        )
        
        # 最终结果
        yield {"type": "complete", "result": result.to_summary()}


# ============================================================
# 便捷函数
# ============================================================

_react_engine: Optional[ReActEngine] = None


def get_react_engine() -> ReActEngine:
    """获取 ReAct 引擎单例"""
    global _react_engine
    if _react_engine is None:
        _react_engine = ReActEngine()
    return _react_engine


async def react_chat(
    message: str,
    conversation_id: Optional[str] = None,
    stream: bool = False,
) -> ReActResult | AsyncIterator[dict]:
    """
    便捷函数：ReAct 对话
    
    Args:
        message: 用户消息
        conversation_id: 对话 ID
        stream: 是否流式输出
        
    Returns:
        ReActResult 或流式迭代器
    """
    import uuid
    
    if conversation_id is None:
        conversation_id = str(uuid.uuid4())
    
    engine = get_react_engine()
    
    if stream:
        return engine.run_stream(message, conversation_id)
    else:
        return await engine.run(message, conversation_id)
