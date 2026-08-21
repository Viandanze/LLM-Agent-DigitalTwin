"""
pytest配置和共享fixtures
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from typing import AsyncGenerator
from fastapi.testclient import TestClient
import httpx


# 配置asyncio事件循环
@pytest.fixture(scope="session")
def event_loop():
    """创建会话级事件循环"""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_mqtt_client():
    """Mock MQTT客户端"""
    with patch('backend.mqtt.client.MqttClient') as mock:
        client = MagicMock()
        client.publish = AsyncMock(return_value=True)
        client.subscribe = AsyncMock()
        client.start = AsyncMock()
        client.stop = AsyncMock()
        mock.return_value = client
        yield client


@pytest.fixture
def mock_llm_response():
    """Mock LLM响应"""
    def _mock_response(content: str):
        return {
            "choices": [{
                "message": {
                    "content": content
                }
            }]
        }
    return _mock_response


@pytest.fixture
def mock_deepseek_client():
    """Mock DeepSeek客户端"""
    with patch('backend.llm.client.DeepSeekClient') as mock:
        client = MagicMock()
        client.chat = AsyncMock(return_value={
            "choices": [{
                "message": {"content": "测试响应"}
            }]
        })
        client.chat_stream = MagicMock()  # 返回生成器
        mock.return_value = client
        yield client


@pytest.fixture
def mock_chroma_collection():
    """Mock ChromaDB集合"""
    with patch('backend.rag.retriever.Collection') as mock:
        collection = MagicMock()
        collection.query = MagicMock(return_value={
            "documents": [["设备手册: 长按模式键3秒切换冷热模式"]],
            "distances": [[0.08]]
        })
        mock.return_value = collection
        yield collection


@pytest.fixture
def test_client() -> TestClient:
    """FastAPI TestClient"""
    from backend.main import app
    return TestClient(app)


@pytest.fixture
async def async_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """httpx AsyncClient for SSE/WebSocket测试"""
    async with httpx.AsyncClient(
        base_url="http://test",
        timeout=30.0
    ) as client:
        yield client


@pytest.fixture
def sample_device_status():
    """示例设备状态"""
    return {
        "ac_1": {
            "power": "on",
            "temperature": 24,
            "mode": "cool",
            "fan_speed": "medium"
        },
        "light_1": {
            "power": "on",
            "brightness": 80
        },
        "valve_1": {
            "status": "open",
            "flow_rate": 50
        }
    }


@pytest.fixture
def sample_intent_result():
    """示例意图识别结果"""
    from backend.llm.intent.types import Intent, IntentType
    
    return Intent(
        intent_type=IntentType.DEVICE_CONTROL,
        target_device="ac",
        parameters={"room": 1, "temperature": 25, "action": "on"},
        confidence=0.92
    )
