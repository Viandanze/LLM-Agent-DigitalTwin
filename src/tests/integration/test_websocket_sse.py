"""
WebSocket + SSE集成测试
"""
import pytest
import asyncio
import json
from fastapi.testclient import TestClient


class TestWebSocketIntegration:
    """WebSocket实时通信测试"""

    def test_websocket_connection(self):
        """测试：WebSocket连接建立"""
        from backend.main import app
        
        with TestClient(app).websocket_connect("/realtime/ws?room=workshop") as ws:
            # 发送ping
            ws.send_json({"type": "ping"})
            
            # 接收响应
            data = ws.receive_json()
            assert data["type"] == "pong"

    def test_websocket_device_control(self):
        """测试：WebSocket设备控制"""
        from backend.main import app
        
        with TestClient(app).websocket_connect("/realtime/ws?room=workshop") as ws:
            # 发送设备控制命令
            ws.send_json({
                "type": "command",
                "action": "control_ac",
                "device": "ac_1",
                "params": {"temperature": 25}
            })
            
            # 接收执行结果
            response = ws.receive_json()
            assert response["type"] == "result"
            assert "success" in response

    def test_websocket_scene_switch(self):
        """测试：WebSocket场景切换"""
        from backend.main import app
        
        with TestClient(app).websocket_connect("/realtime/ws?room=workshop") as ws:
            ws.send_json({
                "type": "scene_switch",
                "scene": "warehouse"
            })
            
            response = ws.receive_json()
            assert response["type"] == "scene_changed"
            assert response["scene"] == "warehouse"


class TestSSEIntegration:
    """SSE流式响应测试"""

    def test_sse_stream_endpoint(self):
        """测试：SSE端点可访问"""
        from backend.main import app
        
        response = TestClient(app).get("/api/agent/chat/stream")
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]

    def test_sse_event_types(self):
        """测试：SSE事件类型覆盖"""
        from backend.main import app
        
        with TestClient(app).stream(
            "GET",
            "/api/agent/chat/stream",
            params={"query": "打开1号空调"}
        ) as response:
            events = []
            for line in response.iter_lines():
                if line.startswith("event:"):
                    events.append(line.replace("event:", "").strip())
            
            # 验证事件类型
            assert "start" in events or len(events) > 0

    def test_sse_alert_push(self):
        """测试：SSE告警推送"""
        from backend.main import app
        
        response = TestClient(app).get("/api/alerts/stream")
        assert response.status_code == 200
        
        # 验证SSE格式
        lines = list(response.iter_lines())[:5]
        assert any("data:" in line for line in lines)

    def test_sse_device_status_updates(self):
        """测试：SSE设备状态更新"""
        from backend.main import app
        
        response = TestClient(app).get(
            "/api/devices/status/stream",
            params={"room_id": 1}
        )
        assert response.status_code == 200
        
        # 验证状态更新格式
        content = b"".join(response.iter_content()).decode()
        assert "data:" in content
