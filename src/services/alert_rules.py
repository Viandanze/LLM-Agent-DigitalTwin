"""告警规则引擎"""
from dataclasses import dataclass, field
from typing import Callable
from datetime import datetime, timedelta
from src.models.alert import Alert, AlertSeverity, AlertType


@dataclass
class AlertRule:
    """告警规则定义"""
    name: str
    device_type: str
    metric: str
    condition: Callable[[float], bool]
    severity: AlertSeverity
    threshold: float
    cooldown_seconds: int = 60


class AlertRuleEngine:
    """告警规则引擎"""

    def __init__(self):
        self.rules: list[AlertRule] = []
        self._last_alert_time: dict[str, datetime] = {}

    def add_rule(self, rule: AlertRule):
        """添加告警规则"""
        self.rules.append(rule)

    def add_rules(self, rules: list[AlertRule]):
        """批量添加规则"""
        self.rules.extend(rules)

    def check(self, device_id: str, device_type: str, metrics: dict[str, float]) -> list[Alert]:
        """检查设备指标是否触发告警"""
        triggered = []

        for rule in self.rules:
            if rule.device_type != device_type:
                continue
            if rule.metric not in metrics:
                continue

            value = metrics[rule.metric]
            if rule.condition(value):
                # 检查冷却时间
                key = f"{device_id}:{rule.name}"
                if self._in_cooldown(key, rule.cooldown_seconds):
                    continue

                alert = Alert(
                    severity=rule.severity,
                    type=AlertType.THRESHOLD_EXCEEDED,
                    device_id=device_id,
                    device_type=device_type,
                    message=f"{rule.name}: {rule.metric}={value}, threshold={rule.threshold}",
                    value=value,
                    threshold=rule.threshold
                )
                triggered.append(alert)
                self._last_alert_time[key] = datetime.now()

        return triggered

    def _in_cooldown(self, key: str, cooldown: int) -> bool:
        """检查是否在冷却期"""
        if key not in self._last_alert_time:
            return False
        elapsed = (datetime.now() - self._last_alert_time[key]).total_seconds()
        return elapsed < cooldown

    def get_rules_by_device_type(self, device_type: str) -> list[AlertRule]:
        """获取指定设备类型的规则"""
        return [r for r in self.rules if r.device_type == device_type]
