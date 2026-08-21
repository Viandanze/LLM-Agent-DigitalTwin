"""
ReAct Agent 单元测试

测试覆盖：
1. LLM 响应解析
2. 工具执行
3. 完整 ReAct 循环
4. 流式输出
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import json

from backend.llm.react_types import ReActStep, ReActResult, StepType
from backend.llm.react_engine import ReActEngine, REACT_SYSTEM_PROMPT


class TestReActTypes:
    """测试 ReAct 类型定义"""
    
    def test_step_types(self):
        """测试步骤类型枚举"""
        assert StepType.THOUGHT.value == "thought"
        assert StepType.ACTION.value == "action"
        assert StepType.OBSERVATION.value == "observation"
        assert StepType.FINAL.value == "final"
        assert StepType.ERROR.value == "error"
    
    def test_react_step_creation(self):
        """测试步骤创建"""
        step = ReActStep(
            step_id=0,
            step_type=StepType.THOUGHT,
            thought="用户想要查询温度"
        )
        
        assert step.step_id == 0
        assert step.step_type == StepType.THOUGHT
        assert step.thought == "用户想要查询温度"
        assert step.tool_name is None
    
    def test_step_to_stream_dict(self):
        """测试步骤转流式字典"""
        step = ReActStep(
            step_id=1,
            step_type=StepType.ACTION,
            tool_name="get_device_status",
            tool_args={"room": 1},
            tool_result={"temperature": 25.5},
        )
        
        stream_dict = step.to_stream_dict()
        
        assert stream_dict["type"] == "action"
        assert stream_dict["step_id"] == 1
        assert stream_dict["tool_name"] == "get_device_status"
        assert stream_dict["tool_args"] == {"room": 1}
        assert stream_dict["tool_result"] == {"temperature": 25.5}
    
    def test_react_result_summary(self):
        """测试结果摘要"""
        result = ReActResult(
            success=True,
            steps=[],
            final_response="查询完成",
            iterations=2,
            total_latency_ms=1500.0,
            tools_used=["get_device_status", "control_ac"],
        )
        
        summary = result.to_summary()
        
        assert summary["success"] is True
        assert summary["iterations"] == 2
        assert summary["tools_used"] == ["get_device_status", "control_ac"]
        assert summary["final_response"] == "查询完成"


class TestLLMResponseParsing:
    """测试 LLM 响应解析"""
    
    def test_parse_complete_response(self):
        """测试解析完整的 Thought-Action-Args 响应"""
        engine = ReActEngine()
        
        content = """Thought: 用户想知道1号车间的温度，我需要调用查询工具。
Action: get_device_status
Action_Args: {"room": 1}"""
        
        thought, action_name, action_args = engine._parse_llm_response(content)
        
        assert thought == "用户想知道1号车间的温度，我需要调用查询工具。"
        assert action_name == "get_device_status"
        assert action_args == {"room": 1}
    
    def test_parse_finish_response(self):
        """测试解析 FINISH 响应"""
        engine = ReActEngine()
        
        content = """Thought: 任务已完成，1号车间温度是25.5度。
FINISH: 1号车间当前温度是 25.5°C，温度正常。"""
        
        thought, action_name, action_args = engine._parse_llm_response(content)
        
        assert thought == "任务已完成，1号车间温度是25.5度。"
        assert action_name == "FINISH"
        assert action_args["final"] == "1号车间当前温度是 25.5°C，温度正常。"
    
    def test_parse_multi_line_content(self):
        """测试解析多行内容"""
        engine = ReActEngine()
        
        content = """好的，我来帮您处理这个问题。

Thought: 首先需要查询所有车间的温度数据
Action: get_all_devices_status
Action_Args: {}

根据返回的数据，我可以分析每个车间的状况。"""
        
        thought, action_name, action_args = engine._parse_llm_response(content)
        
        assert thought == "首先需要查询所有车间的温度数据"
        assert action_name == "get_all_devices_status"
        assert action_args == {}


class TestReActEngine:
    """测试 ReAct 引擎"""
    
    @pytest.fixture
    def mock_llm_client(self):
        """模拟 LLM 客户端"""
        client = AsyncMock()
        return client
    
    @pytest.fixture
    def mock_registry(self):
        """模拟工具注册表"""
        registry = MagicMock()
        registry.get_tool_definitions.return_value = [
            {
                "type": "function",
                "function": {
                    "name": "get_device_status",
                    "description": "查询设备状态",
                    "parameters": {"type": "object", "properties": {}}
                }
            }
        ]
        return registry
    
    @pytest.mark.asyncio
    async def test_single_step_query(self, mock_llm_client, mock_registry):
        """测试单步查询场景"""
        # Mock LLM 返回查询结果
        mock_llm_client.chat.return_value = {
            "content": """Thought: 1号车间温度已查询到，是25.5度。
FINISH: 1号车间当前温度是 25.5°C，湿度 60%，一切正常。"""
        }
        
        with patch('backend.llm.react_engine.get_llm_client', return_value=mock_llm_client):
            with patch('backend.llm.react_engine.registry', mock_registry):
                engine = ReActEngine()
                result = await engine.run(
                    user_message="1号车间温度多少？",
                    conversation_id="test-001"
                )
        
        assert result.success is True
        assert result.iterations == 1
        assert "25.5" in result.final_response
    
    @pytest.mark.asyncio
    async def test_multi_step_control(self, mock_llm_client, mock_registry):
        """测试多步控制场景"""
        call_count = 0
        
        async def mock_chat(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            
            if call_count == 1:
                return {
                    "content": """Thought: 需要先查询所有车间温度
Action: get_all_devices_status
Action_Args: {}"""
                }
            elif call_count == 2:
                return {
                    "content": """Thought: 3号车间31度过热，需要打开空调
Action: control_ac
Action_Args: {"room": 3, "action": "on"}"""
                }
            else:
                return {
                    "content": """Thought: 已完成空调打开
FINISH: 3号车间空调已打开（当前31°C，目标25°C）"""
                }
        
        mock_llm_client.chat.side_effect = mock_chat
        mock_registry.execute = AsyncMock(return_value={"status": "ok", "room": 3})
        
        with patch('backend.llm.react_engine.get_llm_client', return_value=mock_llm_client):
            with patch('backend.llm.react_engine.registry', mock_registry):
                engine = ReActEngine(max_iterations=5)
                result = await engine.run(
                    user_message="把3号车间的空调打开",
                    conversation_id="test-002"
                )
        
        assert result.success is True
        assert result.iterations == 3
        assert "control_ac" in result.tools_used
        assert "3号车间" in result.final_response


class TestSystemPromptGeneration:
    """测试系统提示词生成"""
    
    def test_build_system_prompt(self):
        """测试系统提示词构建"""
        engine = ReActEngine()
        
        mock_registry = MagicMock()
        mock_registry.get_tool_definitions.return_value = [
            {
                "type": "function",
                "function": {
                    "name": "control_ac",
                    "description": "控制空调",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "room": {"type": "integer", "description": "车间编号"},
                            "temperature": {"type": "number", "description": "目标温度"}
                        }
                    }
                }
            }
        ]
        
        with patch('backend.llm.react_engine.registry', mock_registry):
            prompt = engine._build_system_prompt()
        
        assert "control_ac" in prompt
        assert "控制空调" in prompt
        assert "车间编号" in prompt
        assert "目标温度" in prompt
        assert "Thought:" in prompt
        assert "Action:" in prompt
        assert "FINISH:" in prompt


# ============================================================
# 集成测试（需要实际运行环境）
# ============================================================

@pytest.mark.skip(reason="需要实际 LLM API 和 MQTT 连接")
class TestReActIntegration:
    """集成测试"""
    
    @pytest.mark.asyncio
    async def test_full_integration(self):
        """完整集成测试"""
        engine = ReActEngine()
        
        result = await engine.run(
            user_message="检查1号车间温度",
            conversation_id="integration-test-001"
        )
        
        assert result.success is True
        assert len(result.steps) > 0
        assert result.final_response is not None
