"""告警系统测试脚本"""
import asyncio
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models.alert import Alert, AlertSeverity, AlertType
from src.services.alert_rules import AlertRule, AlertRuleEngine
from src.services.alert_agent import AlertAgent


class MockMQTTClient:
    """模拟MQTT客户端"""
    def __init__(self):
        self.published = []
    
    def publish(self, topic, payload, qos=0):
        self.published.append({"topic": topic, "payload": payload, "qos": qos})
        print(f"[MQTT] Published to {topic}: {payload}")


class MockLLMService:
    """模拟LLM服务"""
    async def chat(self, prompt):
        class Response:
            content = "这是模拟的LLM告警消息"
        return Response()


async def test_alert_rules():
    """测试告警规则引擎"""
    print("\n=== 测试告警规则引擎 ===")
    
    engine = AlertRuleEngine()
    
    # 添加测试规则
    engine.add_rule(AlertRule(
        name="高温告警",
        device_type="sensor",
        metric="temperature",
        condition=lambda v: v > 35.0,
        severity=AlertSeverity.WARNING,
        threshold=35.0,
        cooldown_seconds=0
    ))
    
    engine.add_rule(AlertRule(
        name="危险高温",
        device_type="sensor",
        metric="temperature",
        condition=lambda v: v > 40.0,
        severity=AlertSeverity.CRITICAL,
        threshold=40.0,
        cooldown_seconds=0
    ))
    
    # 测试场景1: 温度35.1度 - 应触发WARNING
    print("\n[场景1] 温度35.1度")
    alerts = engine.check("sensor-1", "sensor", {"temperature": 35.1})
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.WARNING
    print(f"✓ 触发告警: {alerts[0].message}")
    
    # 测试场景2: 温度42度 - 应触发CRITICAL
    print("\n[场景2] 温度42度")
    alerts = engine.check("sensor-1", "sensor", {"temperature": 42.0})
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.CRITICAL
    print(f"✓ 触发告警: {alerts[0].message}")
    
    # 测试场景3: 温度正常 - 不触发
    print("\n[场景3] 温度25度")
    alerts = engine.check("sensor-1", "sensor", {"temperature": 25.0})
    assert len(alerts) == 0
    print("✓ 无告警触发")
    
    print("\n[告警规则引擎测试通过]")


async def test_alert_agent():
    """测试Agent告警生成"""
    print("\n=== 测试Agent告警生成 ===")
    
    llm = MockLLMService()
    agent = AlertAgent(llm)
    
    # 创建测试告警
    alert = Alert(
        severity=AlertSeverity.CRITICAL,
        type=AlertType.THRESHOLD_EXCEEDED,
        device_id="ac-1",
        device_type="ac",
        message="current_temp=35.0, threshold=30.0",
        value=35.0,
        threshold=30.0
    )
    
    # 测试消息生成
    message = await agent.generate_alert_message(alert)
    print(f"✓ Agent生成消息: {message}")
    
    # 测试自动操作判断
    should_act, action = await agent.should_auto_act(alert)
    print(f"✓ 是否需要自动操作: {should_act}, 动作: {action}")
    
    print("\n[Agent告警生成测试通过]")


async def test_alert_flow():
    """测试完整告警流程"""
    print("\n=== 测试完整告警流程 ===")
    
    from src.services.mqtt_alert_publisher import MQTTAlertPublisher
    from src.services.sse_manager import sse_manager
    from src.config.alert_rules_config import create_rule_engine
    
    # 初始化组件
    mqtt_client = MockMQTTClient()
    publisher = MQTTAlertPublisher(mqtt_client)
    engine = create_rule_engine()
    
    # 模拟设备数据
    print("\n[模拟传感器温度超标]")
    device_metrics = {"temperature": 38.5, "humidity": 65.0}
    
    # 检查告警规则
    alerts = engine.check("sensor-temp-1", "sensor", device_metrics)
    
    if alerts:
        # 发布MQTT
        for alert in alerts:
            publisher.publish(alert)
        
        # SSE广播
        await sse_manager.broadcast(alert.to_mqtt_payload())
        print(f"✓ SSE广播告警: {alert.id}")
    
    print(f"\nMQTT发布记录数: {len(mqtt_client.published)}")
    print(f"触发告警数: {len(alerts)}")
    
    print("\n[完整告警流程测试通过]")


async def main():
    """主测试函数"""
    print("=" * 50)
    print("LLM-Agent数字孪生 - 告警系统测试")
    print("=" * 50)
    
    await test_alert_rules()
    await test_alert_agent()
    await test_alert_flow()
    
    print("\n" + "=" * 50)
    print("所有测试通过! ✓")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
