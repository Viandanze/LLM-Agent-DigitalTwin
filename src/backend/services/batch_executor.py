"""
批量操作执行器
支持并行/串行执行，带进度回调和事务回滚
"""
import asyncio
from typing import List, Dict, Any, Callable, Optional
from datetime import datetime
import logging

from src.models.batch_operation import (
    BatchOperation, BatchExecutionResult, 
    DeviceOperation, ExecutionMode, OperationStatus
)

logger = logging.getLogger(__name__)


class BatchExecutor:
    """批量操作执行器"""
    
    def __init__(self, mqtt_client=None):
        self.mqtt = mqtt_client
        self._execution_cache: Dict[str, BatchExecutionResult] = {}
        self._original_states: Dict[str, Dict] = {}  # 用于回滚
    
    async def execute(
        self, 
        batch: BatchOperation,
        progress_callback: Optional[Callable] = None
    ) -> BatchExecutionResult:
        """执行批量操作"""
        
        logger.info(f"Executing batch {batch.batch_id}: {batch.name}")
        
        # 初始化结果
        result = BatchExecutionResult(
            batch_id=batch.batch_id,
            status=OperationStatus.RUNNING,
            started_at=datetime.now(),
            total_operations=len(batch.operations),
            results=[]
        )
        
        self._execution_cache[batch.batch_id] = result
        
        try:
            if batch.execution_mode == ExecutionMode.PARALLEL:
                await self._execute_parallel(batch, result, progress_callback)
            elif batch.execution_mode == ExecutionMode.SEQUENTIAL:
                await self._execute_sequential(batch, result, progress_callback)
            else:
                await self._execute_parallel(batch, result, progress_callback)
            
            # 判断最终状态
            if result.failed_count == 0:
                result.status = OperationStatus.SUCCESS
            elif result.success_count == 0:
                result.status = OperationStatus.FAILED
            else:
                result.status = OperationStatus.PARTIAL
        
        except Exception as e:
            logger.error(f"Batch {batch.batch_id} failed: {e}")
            result.status = OperationStatus.FAILED
            result.results.append({"error": str(e)})
        
        result.completed_at = datetime.now()
        logger.info(f"Batch {batch.batch_id} completed: {result.status.value}")
        
        return result
    
    async def _execute_parallel(
        self,
        batch: BatchOperation,
        result: BatchExecutionResult,
        callback: Optional[Callable] = None
    ):
        """并行执行所有无依赖的操作"""
        
        # 找出所有无依赖的操作
        ready_ops = [op for op in batch.operations if not op.depends_on]
        
        if not ready_ops:
            logger.warning(f"No ready operations for batch {batch.batch_id}")
            return
        
        # 并行执行
        tasks = [self._execute_single_operation(op) for op in ready_ops]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                result.results.append({
                    "operation_id": ready_ops[i].operation_id,
                    "device_id": ready_ops[i].device_id,
                    "status": "failed",
                    "error": str(r)
                })
                result.failed_count += 1
            else:
                result.results.append(r)
                if r.get("status") == "success":
                    result.success_count += 1
                else:
                    result.failed_count += 1
        
        if callback:
            await callback(result.to_sse_payload())
    
    async def _execute_sequential(
        self,
        batch: BatchOperation,
        result: BatchExecutionResult,
        callback: Optional[Callable] = None
    ):
        """串行执行所有操作"""
        
        for op in batch.operations:
            op_result = await self._execute_single_operation(op)
            result.results.append(op_result)
            
            if op_result.get("status") == "success":
                result.success_count += 1
            else:
                result.failed_count += 1
                if batch.rollback_on_failure:
                    logger.info(f"Rolling back batch {batch.batch_id}")
                    await self._rollback(result, batch)
                    result.status = OperationStatus.ROLLED_BACK
                    return
            
            if callback:
                await callback(result.to_sse_payload())
    
    async def _execute_single_operation(self, operation: DeviceOperation) -> dict:
        """执行单个设备操作"""
        
        logger.debug(f"Executing operation {operation.operation_id}: {operation.device_id} -> {operation.action}")
        
        try:
            if self.mqtt is None:
                # 模拟执行（无MQTT连接时）
                await asyncio.sleep(0.1)  # 模拟延迟
                return {
                    "operation_id": operation.operation_id,
                    "device_id": operation.device_id,
                    "status": "success",
                    "response": {"simulated": True}
                }
            
            # 构造MQTT主题
            topic = f"factory/{operation.device_type}/{operation.device_id}/command"
            
            # 构造命令载荷
            payload = {
                "action": operation.action,
                "params": operation.params,
                "timestamp": datetime.now().isoformat(),
                "request_id": operation.operation_id
            }
            
            # 发布命令并等待响应
            response = await self.mqtt.publish_and_wait(
                topic, 
                payload,
                timeout=5.0
            )
            
            return {
                "operation_id": operation.operation_id,
                "device_id": operation.device_id,
                "device_type": operation.device_type,
                "action": operation.action,
                "status": "success" if response.get("success") else "failed",
                "response": response
            }
        
        except asyncio.TimeoutError:
            return {
                "operation_id": operation.operation_id,
                "device_id": operation.device_id,
                "status": "timeout",
                "error": "Operation timed out"
            }
        except Exception as e:
            return {
                "operation_id": operation.operation_id,
                "device_id": operation.device_id,
                "status": "failed",
                "error": str(e)
            }
    
    async def _rollback(self, result: BatchExecutionResult, batch: BatchOperation):
        """回滚已成功的操作"""
        
        for op_result in result.results:
            if op_result.get("status") == "success":
                device_id = op_result.get("device_id")
                original_state = self._original_states.get(device_id)
                
                if original_state and self.mqtt:
                    # 恢复原始状态
                    topic = f"factory/{op_result.get('device_type', 'unknown')}/{device_id}/command"
                    await self.mqtt.publish(topic, original_state)
                    logger.info(f"Rolled back {device_id} to {original_state}")
    
    def get_status(self, batch_id: str) -> Optional[BatchExecutionResult]:
        """获取批量操作状态"""
        return self._execution_cache.get(batch_id)
