"""
场景编排数据模型
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum
from datetime import datetime
from uuid import uuid4


class TriggerType(str, Enum):
    MANUAL = "manual"           # 手动触发
    SCHEDULED = "scheduled"    # 定时触发
    EVENT = "event"            # 事件触发（温度>30度）
    SCENE = "scene"            # 场景触发（从另一场景跳转）


class ExecutionMode(str, Enum):
    PARALLEL = "parallel"
    SEQUENTIAL = "sequential"
    PRIORITY = "priority"


class SceneAction(BaseModel):
    """场景中的单个动作"""
    device_selector: str        # "all_ac", "floor_1_lights", "@temperature>28"
    action: str
    params: Dict[str, Any]


class SceneOrchestration(BaseModel):
    """场景编排"""
    scene_id: str = Field(default_factory=lambda: uuid4().hex[:8])
    name: str                  # "节能模式", "上班模式", "紧急疏散"
    description: Optional[str] = None
    icon: str = "⚡"
    color: str = "#4CAF50"     # UI配色
    
    # 触发条件
    trigger_type: TriggerType = TriggerType.MANUAL
    trigger_config: Optional[Dict[str, Any]] = None
    
    # 动作列表
    actions: List[SceneAction] = Field(default_factory=list)
    
    # 执行配置
    execution_mode: ExecutionMode = ExecutionMode.PARALLEL
    delay_between_actions: float = 0.5
    
    # 状态
    enabled: bool = True
    created_at: datetime = Field(default_factory=datetime.now)
    
    def get_trigger_label(self) -> str:
        """获取触发条件的显示标签"""
        if self.trigger_type == TriggerType.MANUAL:
            return "手动触发"
        elif self.trigger_type == TriggerType.SCHEDULED:
            time = self.trigger_config.get("time", "未知") if self.trigger_config else "未知"
            return f"定时: {time}"
        elif self.trigger_type == TriggerType.EVENT:
            cond = self.trigger_config.get("condition", "") if self.trigger_config else ""
            return f"事件: {cond}"
        return "未知"
