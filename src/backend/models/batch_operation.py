"""
批量操作数据模型
"""
from pydantic import BaseModel, Field
from enum import Enum
from typing import List, Optional, Any
from datetime import datetime
from uuid import uuid4


class ExecutionMode(str, Enum):
    PARALLEL = "parallel"      # 并行执行
    SEQUENTIAL = "sequential"  # 串行执行
    PRIORITY = "priority"      # 优先级执行


class OperationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"        # 部分成功
    ROLLED_BACK = "rolled_back"


class DeviceOperation(BaseModel):
    """单个设备操作"""
    operation_id: str = Field(default_factory=lambda: uuid4().hex[:8])
    device_id: str
    device_type: str
    action: str               # "turn_on", "set_temperature", "set_brightness"
    params: dict[str, Any]    # {"temperature": 25}
    depends_on: Optional[List[str]] = None  # 依赖的操作ID


class BatchOperation(BaseModel):
    """批量操作请求"""
    batch_id: str = Field(default_factory=lambda: uuid4().hex)
    name: str
    description: Optional[str] = None
    execution_mode: ExecutionMode = ExecutionMode.PARALLEL
    operations: List[DeviceOperation]
    timeout_seconds: int = 30
    rollback_on_failure: bool = True


class BatchExecutionResult(BaseModel):
    """批量操作执行结果"""
    batch_id: str
    status: OperationStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    total_operations: int
    success_count: int = 0
    failed_count: int = 0
    results: List[dict] = Field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        if self.total_operations == 0:
            return 0.0
        return self.success_count / self.total_operations
    
    def to_sse_payload(self) -> dict:
        elapsed = 0
        if self.completed_at:
            elapsed = (self.completed_at - self.started_at).total_seconds()
        elif self.status == OperationStatus.RUNNING:
            elapsed = (datetime.now() - self.started_at).total_seconds()
        
        return {
            "batch_id": self.batch_id,
            "status": self.status.value,
            "progress": f"{self.success_count + self.failed_count}/{self.total_operations}",
            "success_rate": f"{self.success_rate:.1%}",
            "elapsed": elapsed
        }
