"""
SSE routes - LLM streaming response (connected to real LLM)
优化版：连接生命周期管理、自动清理、错误处理
"""
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import json
import asyncio
from datetime import datetime
from typing import Optional

from ..llm.service import agent_service
from .manager import manager

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


@router.post("/sse/chat")
async def sse_chat(request: Request, chat_request: ChatRequest) -> StreamingResponse:
    """
    SSE streaming chat endpoint - connected to real LLM
    
    优化:
    - 连接生命周期管理
    - 自动断开检测
    - 资源清理
    """

    client_id: Optional[int] = None
    
    async def event_generator():
        nonlocal client_id
        
        # 获取客户端ID
        client_id = id(asyncio.current_task())
        
        try:
            # 注册到连接管理器
            await manager.register(client_id)
            
            # 发送连接成功事件
            yield f"event: connected\ndata: {json.dumps({'client_id': client_id, 'status': 'connected'})}\n\n"
            
            # 创建流式生成器
            stream = agent_service.chat(
                message=chat_request.message,
                conversation_id=chat_request.conversation_id,
                stream=True,
            )
            
            # 检查连接状态
            async for event in stream:
                # 定期检查连接状态
                if await request.is_disconnected():
                    print(f"[SSE] Client {client_id} disconnected")
                    break
                
                event_type = event["type"]
                event_data = event.get("data", {})
                
                # 添加时间戳
                if isinstance(event_data, dict):
                    event_data["timestamp"] = datetime.now().isoformat()
                
                yield f"event: {event_type}\ndata: {json.dumps(event_data, ensure_ascii=False)}\n\n"
            
            # 发送结束事件
            yield f"event: stream_end\ndata: {json.dumps({'status': 'completed'})}\n\n"
            
        except asyncio.CancelledError:
            # 请求被取消
            yield f"event: cancelled\ndata: {json.dumps({'message': 'Request cancelled'})}\n\n"
            
        except Exception as e:
            # 错误处理
            import traceback
            print(f"[SSE] Error: {e}")
            traceback.print_exc()
            yield f"event: error\ndata: {json.dumps({'message': str(e), 'type': type(e).__name__})}\n\n"
            
        finally:
            # 清理资源 - 关键！
            if client_id is not None:
                await manager.unregister(client_id)
                print(f"[SSE] Client {client_id} connection cleaned up")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用Nginx缓冲
        },
    )


@router.delete("/sse/conversation/{conversation_id}")
async def clear_conversation(conversation_id: str):
    """Clear conversation history"""
    from ..llm.history import history_manager
    history_manager.delete(conversation_id)
    return {"status": "ok", "message": f"对话 {conversation_id} 已清空"}


@router.get("/sse/status")
async def sse_status():
    """获取SSE连接状态"""
    return {
        "total_connections": manager.get_total_clients(),
        "rooms": list(manager._rooms.keys()),
    }
