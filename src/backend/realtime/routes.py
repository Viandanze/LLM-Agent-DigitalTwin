"""
WebSocket路由 - 设备状态同步 + Agent对话
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional
import uuid
import json
from .manager import manager
from ..mqtt.subscriber import mqtt_bridge

router = APIRouter()


@router.websocket("/ws/digital-twin")
async def websocket_digital_twin(
    websocket: WebSocket,
    room: Optional[str] = Query(None, description="房间ID，如 'factory_1'")
):
    """
    设备状态同步WebSocket
    
    连接后自动订阅该房间的设备状态更新
    支持双向通信：
    - 服务器 -> 客户端：设备状态变更
    - 客户端 -> 服务器：控制命令
    """
    connection_id = str(uuid.uuid4())
    room = room or "default"
    
    await manager.connect(websocket, connection_id, room=room)
    
    try:
        # 订阅MQTT设备状态
        def on_device_message(msg: dict):
            # 将MQTT消息转发到WebSocket客户端
            asyncio.create_task(_forward_device_message(connection_id, msg))
        
        mqtt_bridge.subscribe_room(room, on_device_message)
        
        while True:
            # 接收客户端消息
            data = await websocket.receive_json()
            
            # 处理控制命令
            if data.get("type") == "control":
                await _handle_control_command(connection_id, room, data)
            
            # 处理状态查询
            elif data.get("type") == "query":
                await _handle_status_query(connection_id, data)
            
            # 处理ping
            elif data.get("type") == "ping":
                await manager.send_personal(connection_id, {"type": "pong"})
            
    except WebSocketDisconnect:
        manager.disconnect(connection_id)
    except Exception as e:
        print(f"[WS] Error: {e}")
        manager.disconnect(connection_id)


@router.websocket("/ws/chat")
async def websocket_chat(
    websocket: WebSocket,
    conversation_id: Optional[str] = Query(None)
):
    """
    Agent对话WebSocket
    
    支持流式对话，双向实时通信
    """
    connection_id = str(uuid.uuid4())
    conversation_id = conversation_id or str(uuid.uuid4())
    
    await manager.connect(websocket, connection_id, room=f"chat_{conversation_id}")
    
    try:
        while True:
            data = await websocket.receive_json()
            
            if data.get("type") == "message":
                # 处理对话消息，触发Agent
                await _handle_chat_message(connection_id, conversation_id, data)
            elif data.get("type") == "ping":
                await manager.send_personal(connection_id, {"type": "pong"})
                
    except WebSocketDisconnect:
        manager.disconnect(connection_id)
    except Exception as e:
        print(f"[WS] Chat Error: {e}")
        manager.disconnect(connection_id)


async def _forward_device_message(connection_id: str, message: dict):
    """转发设备状态消息"""
    await manager.send_personal(connection_id, {
        "type": "device_update",
        "data": message
    })


async def _handle_control_command(connection_id: str, room: str, data: dict):
    """处理设备控制命令"""
    device_id = data.get("device_id")
    command = data.get("command")
    params = data.get("params", {})
    
    # 转发到MQTT
    await mqtt_bridge.publish_control(device_id, command, params)
    
    # 确认发送
    await manager.send_personal(connection_id, {
        "type": "control_ack",
        "device_id": device_id,
        "command": command,
        "status": "sent"
    })


async def _handle_status_query(connection_id: str, data: dict):
    """处理状态查询"""
    device_id = data.get("device_id")
    
    # 从MQTT桥接获取设备状态
    status = await mqtt_bridge.get_device_status(device_id)
    
    await manager.send_personal(connection_id, {
        "type": "query_result",
        "device_id": device_id,
        "data": status
    })


async def _handle_chat_message(connection_id: str, conversation_id: str, data: dict):
    """处理聊天消息，触发Agent推理"""
    message = data.get("content", "")
    
    # 发送开始信号
    await manager.send_personal(connection_id, {
        "type": "agent_start",
        "conversation_id": conversation_id,
        "message": message
    })
    
    # 模拟流式响应（实际替换为真实LLM调用，Day9实现）
    import asyncio
    
    # 思考过程
    thinking_steps = [
        "分析用户请求：控制车间设备",
        "识别意图：调节空调温度",
        "提取参数：设备ID=3号车间空调，目标温度=25度",
        "验证设备存在性和参数有效性",
        "执行控制命令"
    ]
    
    for step in thinking_steps:
        await manager.send_personal(connection_id, {
            "type": "thinking",
            "conversation_id": conversation_id,
            "content": step
        })
        await asyncio.sleep(0.5)
    
    # 模拟LLM输出
    response = f"已为您将{message}的空调温度调节到25度，当前车间温度为26.5度。"
    for i, char in enumerate(response):
        await manager.send_personal(connection_id, {
            "type": "token",
            "conversation_id": conversation_id,
            "content": char,
            "done": False
        })
        await asyncio.sleep(0.03)
    
    # 发送完成信号
    await manager.send_personal(connection_id, {
        "type": "agent_end",
        "conversation_id": conversation_id,
        "done": True
    })


# 导入asyncio（顶层导入避免循环引用问题）
import asyncio
