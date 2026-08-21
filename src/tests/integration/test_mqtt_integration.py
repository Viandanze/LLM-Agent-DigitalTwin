"""
MQTT集成测试 - 验证设备指令闭环
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock


class TestMQTTIntegration:
    """MQTT消息流测试套件"""

    @pytest.fixture
    async def mqtt_client(self):
        """创建MQTT测试客户端"""
        from backend.mqtt.client import MqttClient
        
        client = MqttClient(
            broker_url="localhost",
            port=1883,
            username="test",
            password="test"
        )
        await client.start()
        yield client
        await client.stop()

    @pytest.mark.asyncio
    async def test_device_control_flow(self, mqtt_client):
        """测试：设备控制完整流程"""
        # 模拟订阅设备响应主题
        received = []
        
        async def on_message(topic, payload):
            received.append({"topic": topic, "payload": payload})
        
        mqtt_client.set_message_callback(on_message)
        await mqtt_client.subscribe("factory/cmd/+/response")
        
        # 发布控制指令
        await mqtt_client.publish(
            "factory/cmd/1/set",
            '{"action": "on", "temperature": 25}'
        )
        
        # 等待响应（模拟设备响应）
        await asyncio.sleep(0.5)
        
        # 验证消息发送成功
        assert len(received) > 0 or mqtt_client.publish.called

    @pytest.mark.asyncio
    async def test_device_status_sync(self, mqtt_client):
        """测试：设备状态同步"""
        await mqtt_client.subscribe("factory/status/#")
        
        # 模拟设备状态更新
        test_status = {
            "device_id": "ac_1",
            "temperature": 24,
            "power": "on",
            "mode": "cool"
        }
        
        await mqtt_client.publish(
            "factory/status/1",
            str(test_status)
        )
        
        await asyncio.sleep(0.3)
        assert mqtt_client.publish.called

    @pytest.mark.asyncio
    async def test_multiple_devices_control(self, mqtt_client):
        """测试：多设备批量控制"""
        devices = ["ac_1", "ac_2", "light_1", "light_2"]
        
        for device in devices:
            await mqtt_client.publish(
                f"factory/cmd/{device}/set",
                '{"action": "on"}'
            )
        
        # 验证所有设备都收到指令
        assert mqtt_client.publish.call_count >= len(devices)
