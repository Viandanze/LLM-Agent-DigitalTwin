"""
意图识别模块测试
"""
import pytest
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..'))

from src.backend.llm.intent import (
    IntentRecognizer,
    SlotExtractor,
    MultiIntentProcessor,
    SlotValidator,
    types,
)


class TestSlotExtractor:
    """参数提取器测试"""
    
    def setup_method(self):
        self.extractor = SlotExtractor()
    
    def test_extract_room(self):
        """测试车间编号提取"""
        assert self.extractor.extract_room("3号车间") == 3
        assert self.extractor.extract_room("二号车间") == 2
        assert self.extractor.extract_room("1号车间") == 1
        assert self.extractor.extract_room("所有车间") is None
    
    def test_extract_temperature(self):
        """测试温度提取"""
        assert self.extractor.extract_temperature("25度") == 25.0
        assert self.extractor.extract_temperature("28.5度") == 28.5
        # 注意：相对值返回的是数字，不是具体温度
        assert self.extractor.extract_temperature("调高一点") == 1
    
    def test_extract_action(self):
        """测试操作提取"""
        action, value = self.extractor.extract_action("打开空调")
        assert action == "on"
        
        action, value = self.extractor.extract_action("关闭空调")
        assert action == "off"
        
        action, value = self.extractor.extract_action("调到25度")
        assert action == "set_temp"
        assert value == 25
    
    def test_extract_brightness(self):
        """测试亮度提取"""
        assert self.extractor.extract_brightness("80%") == 80
        assert self.extractor.extract_brightness("50%") == 50
        assert self.extractor.extract_brightness("最亮") == 100
        assert self.extractor.extract_brightness("最暗") == 0


class TestMultiIntentProcessor:
    """多意图处理器测试"""
    
    def setup_method(self):
        self.processor = MultiIntentProcessor()
    
    def test_split_intent(self):
        """测试意图拆分"""
        sub_intents = self.processor.split_intent("打开空调和灯")
        assert len(sub_intents) == 2
        
        sub_intents = self.processor.split_intent("打开空调，打开灯")
        assert len(sub_intents) == 2
        
        sub_intents = self.processor.split_intent("打开空调和灯以及窗帘")
        assert len(sub_intents) == 3
    
    def test_detect_multi_intent(self):
        """测试多意图检测"""
        is_multi, _ = self.processor.detect_multi_intent("打开空调")
        assert is_multi is False
        
        is_multi, _ = self.processor.detect_multi_intent("打开空调和灯")
        assert is_multi is True
        
        is_multi, _ = self.processor.detect_multi_intent("打开空调以及灯和窗帘")
        assert is_multi is True
    
    def test_should_execute_parallel(self):
        """测试并行/串行判断"""
        is_parallel, ordered = self.processor.should_execute_parallel(
            ["打开空调", "打开灯"]
        )
        assert is_parallel is True
        
        is_parallel, ordered = self.processor.should_execute_parallel(
            ["先关灯", "然后开空调"]
        )
        assert is_parallel is False
        assert len(ordered) == 2


class TestSlotValidator:
    """参数校验器测试"""
    
    def setup_method(self):
        self.validator = SlotValidator()
    
    def test_required_field(self):
        """测试必填字段"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={"action": types.Slot("action", "on", "打开")},
            confidence=0.9,
        )
        
        is_valid, errors = self.validator.validate(intent)
        assert is_valid is False
        assert any("room" in e for e in errors)
    
    def test_range_validation(self):
        """测试范围校验"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={
                "room": types.Slot("room", 1, "1号车间"),
                "action": types.Slot("action", "set_temp", "设置温度"),
                "temperature": types.Slot("temperature", 35, "35度"),  # 超出范围
            },
            confidence=0.9,
        )
        
        is_valid, errors = self.validator.validate(intent)
        assert is_valid is False
        assert any("超出范围" in e for e in errors)
    
    def test_enum_validation(self):
        """测试枚举校验"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={
                "room": types.Slot("room", 1, "1号车间"),
                "action": types.Slot("action", "toggle", "切换"),  # 不在枚举中
                "temperature": types.Slot("temperature", 25, "25度"),
            },
            confidence=0.9,
        )
        
        is_valid, errors = self.validator.validate(intent)
        assert is_valid is False
        assert any("值非法" in e for e in errors)
    
    def test_valid_intent(self):
        """测试有效意图"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={
                "room": types.Slot("room", 1, "1号车间"),
                "action": types.Slot("action", "set_temp", "设置温度"),
                "temperature": types.Slot("temperature", 25, "25度"),
            },
            confidence=0.9,
        )
        
        is_valid, errors = self.validator.validate(intent)
        assert is_valid is True
        assert len(errors) == 0


class TestStructuredIntent:
    """结构化意图测试"""
    
    def test_get_slot_value(self):
        """测试槽位值获取"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={
                "room": types.Slot("room", 3, "3号车间"),
            },
            confidence=0.9,
        )
        
        assert intent.get_slot_value("room") == 3
        assert intent.get_slot_value("nonexistent") is None
        assert intent.get_slot_value("nonexistent", "default") == "default"
    
    def test_is_valid(self):
        """测试有效性判断"""
        valid_intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            confidence=0.9,
        )
        assert valid_intent.is_valid() is True
        
        invalid_intent = types.StructuredIntent(
            intent_type=types.IntentType.UNKNOWN,
            tool_name="",
            confidence=0.5,
        )
        assert invalid_intent.is_valid() is False
        
        disambig_intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            confidence=0.9,
            disambiguation_needed=True,
        )
        assert disambig_intent.is_valid() is False
    
    def test_to_dict(self):
        """测试字典转换"""
        intent = types.StructuredIntent(
            intent_type=types.IntentType.CONTROL_DEVICE,
            tool_name="control_ac",
            slots={
                "room": types.Slot("room", 1, "1号车间"),
            },
            confidence=0.95,
            raw_text="打开1号车间空调",
        )
        
        result = intent.to_dict()
        assert result["intent_type"] == "control_device"
        assert result["tool_name"] == "control_ac"
        assert result["slots"]["room"]["value"] == 1
        assert result["confidence"] == 0.95


# 运行测试
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
