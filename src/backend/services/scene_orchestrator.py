"""
场景编排执行器
"""
import asyncio
import logging
from typing import Optional, Callable, List
from datetime import datetime

from src.models.scene_orchestration import SceneOrchestration
from src.models.batch_operation import BatchOperation, DeviceOperation, ExecutionMode
from src.services.batch_executor import BatchExecutor
from src.services.device_selector import DeviceSelector

logger = logging.getLogger(__name__)


class SceneOrchestrator:
    """场景编排执行器"""
    
    def __init__(
        self, 
        mqtt_client=None,
        batch_executor: Optional[BatchExecutor] = None,
        device_selector: Optional[DeviceSelector] = None
    ):
        self.mqtt = mqtt_client
        self.batch_executor = batch_executor or BatchExecutor(mqtt_client)
        self.device_selector = device_selector
    
    async def execute_scene(
        self,
        scene: SceneOrchestration,
        progress_callback: Optional[Callable] = None
    ):
        """执行场景"""
        
        logger.info(f"Executing scene: {scene.name} ({scene.scene_id})")
        
        if not scene.enabled:
            logger.warning(f"Scene {scene.scene_id} is disabled")
            return {"status": "disabled", "message": "Scene is disabled"}
        
        # 将场景动作转换为批量操作
        batch = self._scene_to_batch(scene)
        
        # 执行批量操作
        result = await self.batch_executor.execute(batch, progress_callback)
        
        return {
            "scene_id": scene.scene_id,
            "scene_name": scene.name,
            "status": result.status.value,
            "summary": {
                "total": result.total_operations,
                "success": result.success_count,
                "failed": result.failed_count,
                "success_rate": f"{result.success_rate:.1%}"
            },
            "started_at": result.started_at.isoformat(),
            "completed_at": result.completed_at.isoformat() if result.completed_at else None
        }
    
    def _scene_to_batch(self, scene: SceneOrchestration) -> BatchOperation:
        """将场景转换为批量操作"""
        
        operations: List[DeviceOperation] = []
        
        for action in scene.actions:
            # 解析设备选择器
            device_ids = []
            device_type = "unknown"
            
            if self.device_selector:
                # 使用设备选择器解析
                devices = self.device_selector.expand_selector(action.device_selector)
                device_ids = [d["device_id"] for d in devices]
                if devices:
                    device_type = devices[0].get("device_type", "unknown")
            else:
                # 简单解析
                device_ids = [action.device_selector]
            
            # 为每个设备创建操作
            for device_id in device_ids:
                op = DeviceOperation(
                    device_id=device_id,
                    device_type=device_type,
                    action=action.action,
                    params=action.params
                )
                operations.append(op)
        
        return BatchOperation(
            name=scene.name,
            description=scene.description,
            execution_mode=scene.execution_mode,
            operations=operations,
            rollback_on_failure=False  # 场景不回滚
        )
    
    async def preview_scene(self, scene: SceneOrchestration) -> dict:
        """预览场景将执行的操作（不实际执行）"""
        
        operations = []
        for action in scene.actions:
            if self.device_selector:
                devices = self.device_selector.expand_selector(action.device_selector)
                for device in devices:
                    operations.append({
                        "device_id": device["device_id"],
                        "device_type": device["device_type"],
                        "action": action.action,
                        "params": action.params
                    })
            else:
                operations.append({
                    "device_selector": action.device_selector,
                    "action": action.action,
                    "params": action.params,
                    "resolved": False
                })
        
        return {
            "scene_id": scene.scene_id,
            "name": scene.name,
            "operation_count": len(operations),
            "operations": operations
        }
