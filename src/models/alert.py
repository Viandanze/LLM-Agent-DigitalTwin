"""告警数据模型"""
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime
import uuid
from typing import Optional


class AlertSeverity(str, Enum):
    CRITICAL = "critical"  # 需立即处理
    WARNING = "warning"    # 需关注
    INFO = "info"          # 一般信息


class AlertType(str, Enum):
    THRESHOLD_EXCEEDED = "threshold_exceeded"  # 阈值超限
    DEVICE_OFFLINE = "device_offline"            # 设备离线
    ABNORMAL_TREND = "abnormal_trend"           # 异常趋势
    SAFETY_VIOLATION = "safety_violation"        # 安全违规


class Alert(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    severity: AlertSeverity
    type: AlertType
    device_id: str
    device_type: str
    message: str
    value: Optional[float] = None          # 触发告警的数值
    threshold: Optional[float] = None      # 阈值
    timestamp: datetime = Field(default_factory=datetime.now)
    acknowledged: bool = False
    resolved: bool = False

    def to_mqtt_payload(self) -> dict:
        return {
            "id": self.id,
            "severity": self.severity.value,
            "type": self.type.value,
            "device_id": self.device_id,
            "device_type": self.device_type,
            "message": self.message,
            "value": self.value,
            "threshold": self.threshold,
            "timestamp": self.timestamp.isoformat(),
            "ack": self.acknowledged,
            "resolved": self.resolved
        }

    @classmethod
    def from_mqtt_payload(cls, payload: dict) -> "Alert":
        """从MQTT消息创建告警"""
        return cls(
            id=payload.get("id", uuid.uuid4().hex),
            severity=AlertSeverity(payload.get("severity", "info")),
            type=AlertType(payload.get("type", "threshold_exceeded")),
            device_id=payload.get("device_id", ""),
            device_type=payload.get("device_type", ""),
            message=payload.get("message", ""),
            value=payload.get("value"),
            threshold=payload.get("threshold"),
            timestamp=datetime.fromisoformat(payload.get("timestamp", datetime.now().isoformat())),
            acknowledged=payload.get("ack", False),
            resolved=payload.get("resolved", False),
        )
