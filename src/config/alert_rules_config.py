"""告警配置 - 预定义告警规则"""
from src.services.alert_rules import AlertRule, AlertRuleEngine, AlertSeverity


def get_default_rules() -> list[AlertRule]:
    """获取默认告警规则"""
    return [
        # ========== 温度告警 ==========
        AlertRule(
            name="高温告警",
            device_type="sensor",
            metric="temperature",
            condition=lambda v: v > 35.0,
            severity=AlertSeverity.WARNING,
            threshold=35.0,
            cooldown_seconds=120
        ),
        AlertRule(
            name="危险高温",
            device_type="sensor",
            metric="temperature",
            condition=lambda v: v > 40.0,
            severity=AlertSeverity.CRITICAL,
            threshold=40.0,
            cooldown_seconds=60
        ),
        AlertRule(
            name="低温告警",
            device_type="sensor",
            metric="temperature",
            condition=lambda v: v < 5.0,
            severity=AlertSeverity.WARNING,
            threshold=5.0,
            cooldown_seconds=120
        ),

        # ========== 湿度告警 ==========
        AlertRule(
            name="高湿度",
            device_type="sensor",
            metric="humidity",
            condition=lambda v: v > 80.0,
            severity=AlertSeverity.WARNING,
            threshold=80.0,
            cooldown_seconds=180
        ),
        AlertRule(
            name="低湿度",
            device_type="sensor",
            metric="humidity",
            condition=lambda v: v < 20.0,
            severity=AlertSeverity.INFO,
            threshold=20.0,
            cooldown_seconds=300
        ),

        # ========== 空调告警 ==========
        AlertRule(
            name="空调温度过高",
            device_type="ac",
            metric="current_temp",
            condition=lambda v: v > 30.0,
            severity=AlertSeverity.CRITICAL,
            threshold=30.0,
            cooldown_seconds=60
        ),
        AlertRule(
            name="空调温度偏低",
            device_type="ac",
            metric="current_temp",
            condition=lambda v: v < 16.0,
            severity=AlertSeverity.WARNING,
            threshold=16.0,
            cooldown_seconds=120
        ),

        # ========== 照明告警 ==========
        AlertRule(
            name="照明异常",
            device_type="light",
            metric="brightness",
            condition=lambda v: v < 100,  # 亮度低于100 lux
            severity=AlertSeverity.INFO,
            threshold=100,
            cooldown_seconds=300
        ),

        # ========== 设备离线检测 ==========
        AlertRule(
            name="设备离线",
            device_type="sensor",
            metric="_heartbeat",
            condition=lambda v: v == 0,
            severity=AlertSeverity.WARNING,
            threshold=0,
            cooldown_seconds=300
        ),
        AlertRule(
            name="设备离线",
            device_type="ac",
            metric="_heartbeat",
            condition=lambda v: v == 0,
            severity=AlertSeverity.WARNING,
            threshold=0,
            cooldown_seconds=300
        ),
    ]


def create_rule_engine() -> AlertRuleEngine:
    """创建配置好的规则引擎"""
    engine = AlertRuleEngine()
    for rule in get_default_rules():
        engine.add_rule(rule)
    return engine
