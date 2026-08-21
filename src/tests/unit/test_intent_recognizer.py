"""
意图识别器单元测试
"""
import pytest
from backend.llm.intent.recognizer import IntentRecognizer
from backend.llm.intent.types import Intent, IntentType


class TestIntentRecognizer:
    """意图识别测试套件"""

    @pytest.fixture
    def recognizer(self):
        return IntentRecognizer()

    @pytest.mark.asyncio
    async def test_single_intent_control(self, recognizer):
        """测试：单意图设备控制"""
        result = await recognizer.recognize("把2号空调调到25度")
        
        assert result.primary_intent is not None
        assert result.primary_intent.intent_type == IntentType.DEVICE_CONTROL
        assert result.primary_intent.target_device == "ac"
        assert result.primary_intent.parameters.get("room") == 2
        assert result.primary_intent.parameters.get("temperature") == 25
        assert result.confidence > 0.8

    @pytest.mark.asyncio
    async def test_multi_intent_union(self, recognizer):
        """测试：多意图联合控制"""
        result = await recognizer.recognize("打开2号车间空调并把灯调亮")
        
        assert len(result.intents) >= 2
        assert any(i.target_device == "ac" for i in result.intents)
        assert any(i.target_device == "light" for i in result.intents)

    @pytest.mark.asyncio
    async def test_ambiguous_query(self, recognizer):
        """测试：模糊表述理解"""
        result = await recognizer.recognize("房间有点冷")
        
        # 应推断为调高温度或打开空调
        assert result.primary_intent.intent_type in [
            IntentType.DEVICE_CONTROL,
            IntentType.QUERY
        ]
        assert result.confidence > 0.5

    @pytest.mark.asyncio
    async def test_scene_switch_intent(self, recognizer):
        """测试：场景切换意图"""
        result = await recognizer.recognize("切换到仓库场景")
        
        assert result.primary_intent.intent_type == IntentType.SCENE_SWITCH
        assert "warehouse" in result.primary_intent.parameters.get("scene", "")

    @pytest.mark.asyncio
    async def test_batch_operation_intent(self, recognizer):
        """测试：批量操作意图"""
        result = await recognizer.recognize("关闭所有车间的空调")
        
        assert result.primary_intent.intent_type == IntentType.BATCH_OPERATION
        assert "all" in str(result.primary_intent.parameters)

    @pytest.mark.asyncio
    async def test_query_intent(self, recognizer):
        """测试：查询意图"""
        result = await recognizer.recognize("1号车间现在温度多少")
        
        assert result.primary_intent.intent_type == IntentType.QUERY
        assert "temperature" in result.primary_intent.parameters.get("query_type", "")

    @pytest.mark.asyncio
    async def test_confidence_threshold(self, recognizer):
        """测试：置信度阈值"""
        result = await recognizer.recognize("asdfghjkl")  # 无意义输入
        
        # 应返回低置信度或无法识别的意图
        assert result.confidence < 0.3 or len(result.intents) == 0
