"""
预定义场景配置
"""
from datetime import datetime
from src.models.scene_orchestration import (
    SceneOrchestration, SceneAction, TriggerType, ExecutionMode
)

PRESET_SCENES = [
    # ========== 节能场景 ==========
    SceneOrchestration(
        scene_id="energy_saving",
        name="节能模式",
        description="关闭非必要设备，降低能耗",
        icon="🌿",
        color="#4CAF50",
        trigger_type=TriggerType.MANUAL,
        actions=[
            SceneAction(device_selector="all_ac", action="set_mode", params={"mode": "eco"}),
            SceneAction(device_selector="all_lights", action="set_brightness", params={"brightness": 30}),
            SceneAction(device_selector="non_essential", action="turn_off", params={}),
        ]
    ),
    
    # ========== 生产场景 ==========
    SceneOrchestration(
        scene_id="production_mode",
        name="生产模式",
        description="车间进入生产状态，所有设备正常运行",
        icon="🏭",
        color="#2196F3",
        trigger_type=TriggerType.MANUAL,
        actions=[
            SceneAction(device_selector="all_ac", action="set_mode", params={"mode": "normal", "temperature": 24}),
            SceneAction(device_selector="all_lights", action="set_brightness", params={"brightness": 100}),
            SceneAction(device_selector="production_equipment", action="turn_on", params={}),
        ]
    ),
    
    # ========== 下班场景 ==========
    SceneOrchestration(
        scene_id="closing_time",
        name="下班模式",
        description="关闭生产设备，仅保留安保系统",
        icon="🌙",
        color="#9C27B0",
        trigger_type=TriggerType.SCHEDULED,
        trigger_config={
            "time": "18:00", 
            "repeat_days": ["mon", "tue", "wed", "thu", "fri"]
        },
        actions=[
            SceneAction(device_selector="production_equipment", action="turn_off", params={}),
            SceneAction(device_selector="all_ac", action="set_mode", params={"mode": "eco", "temperature": 28}),
            SceneAction(device_selector="security_system", action="arm", params={}),
        ]
    ),
    
    # ========== 紧急场景 ==========
    SceneOrchestration(
        scene_id="emergency",
        name="紧急疏散",
        description="发生紧急情况，执行疏散预案",
        icon="🚨",
        color="#F44336",
        trigger_type=TriggerType.MANUAL,
        actions=[
            SceneAction(device_selector="all_ac", action="turn_off", params={}),
            SceneAction(device_selector="all_lights", action="set_brightness", params={"brightness": 100}),
            SceneAction(device_selector="all_valves", action="close", params={}),
            SceneAction(device_selector="emergency_equipment", action="activate", params={}),
        ],
        execution_mode=ExecutionMode.SEQUENTIAL,
    ),
    
    # ========== 温控场景 ==========
    SceneOrchestration(
        scene_id="temperature_control",
        name="智能温控",
        description="根据温度自动调节空调",
        icon="🌡️",
        color="#FF9800",
        trigger_type=TriggerType.EVENT,
        trigger_config={
            "type": "threshold",
            "metric": "temperature",
            "condition": ">28",
            "evaluation_interval": 60
        },
        actions=[
            SceneAction(device_selector="@temperature>28", action="set_temperature", params={"temperature": 24}),
        ]
    ),
    
    # ========== 上班场景 ==========
    SceneOrchestration(
        scene_id="morning_start",
        name="上班模式",
        description="开启所有设备，准备生产",
        icon="☀️",
        color="#00BCD4",
        trigger_type=TriggerType.SCHEDULED,
        trigger_config={
            "time": "08:30",
            "repeat_days": ["mon", "tue", "wed", "thu", "fri"]
        },
        actions=[
            SceneAction(device_selector="all_ac", action="turn_on", params={}),
            SceneAction(device_selector="all_lights", action="turn_on", params={}),
            SceneAction(device_selector="production_equipment", action="turn_on", params={}),
            SceneAction(device_selector="security_system", action="disarm", params={}),
        ]
    ),
    
    # ========== 夜间节能 ==========
    SceneOrchestration(
        scene_id="night_eco",
        name="夜间节能",
        description="夜间仅保留基础设备运行",
        icon="🌛",
        color="#607D8B",
        trigger_type=TriggerType.SCHEDULED,
        trigger_config={
            "time": "22:00",
            "repeat_days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        },
        actions=[
            SceneAction(device_selector="production_equipment", action="turn_off", params={}),
            SceneAction(device_selector="all_lights", action="turn_off", params={}),
            SceneAction(device_selector="all_ac", action="set_mode", params={"mode": "eco", "temperature": 26}),
            SceneAction(device_selector="security_system", action="arm", params={}),
        ]
    ),
]


def get_scene_by_id(scene_id: str) -> SceneOrchestration:
    """根据ID获取场景"""
    for scene in PRESET_SCENES:
        if scene.scene_id == scene_id:
            return scene
    return None


def get_scenes_by_trigger(trigger_type: TriggerType) -> list[SceneOrchestration]:
    """根据触发类型获取场景"""
    return [s for s in PRESET_SCENES if s.trigger_type == trigger_type]
