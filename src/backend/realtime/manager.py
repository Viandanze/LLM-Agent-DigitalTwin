"""
连接管理器 - WebSocket连接池 + 房间管理 + SSE支持
增强版：支持SSE连接管理、自动清理、断开回调
"""
from typing import Dict, Set, Optional, Callable, Any
from fastapi import WebSocket
from collections import defaultdict
import asyncio
import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    管理所有WebSocket和SSE连接，支持房间分组广播
    """
    
    def __init__(self):
        # 所有活跃连接
        self.active_connections: Dict[str, WebSocket] = {}
        # SSE连接（不需要WebSocket）
        self.sse_connections: Dict[int, asyncio.Event] = {}
        # 房间 -> 连接集合
        self.rooms: Dict[str, Set[str]] = defaultdict(set)
        # 用户ID -> 连接ID映射
        self.user_connections: Dict[str, str] = {}
        # 心跳任务
        self._heartbeat_task: Optional[asyncio.Task] = None
        # 断开连接回调
        self._disconnect_callbacks: list = []
        # 连接元数据
        self._connection_metadata: Dict[str, dict] = {}
    
    async def connect(
        self, 
        websocket: WebSocket, 
        connection_id: str,
        room: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[dict] = None
    ):
        """接受WebSocket连接并注册"""
        await websocket.accept()
        self.active_connections[connection_id] = websocket
        
        # 加入房间
        if room:
            self.rooms[room].add(connection_id)
        
        # 绑定用户
        if user_id:
            self.user_connections[user_id] = connection_id
        
        # 保存元数据
        if metadata:
            self._connection_metadata[connection_id] = metadata
        
        # 发送连接成功消息
        await self._send_personal(
            websocket, 
            {
                "type": "connected",
                "connection_id": connection_id,
                "room": room,
                "timestamp": datetime.now().isoformat(),
                "total_connections": self.get_total_clients(),
            }
        )
        
        logger.info(f"Client connected: {connection_id}, room={room}, total={self.get_total_clients()}")
    
    async def register(self, client_id: int) -> asyncio.Event:
        """
        注册SSE连接
        
        Args:
            client_id: 客户端ID
            
        Returns:
            断开事件，用于检测连接断开
        """
        disconnect_event = asyncio.Event()
        self.sse_connections[client_id] = disconnect_event
        logger.info(f"SSE client registered: {client_id}, total={len(self.sse_connections)}")
        return disconnect_event
    
    async def unregister(self, client_id: int):
        """
        注销SSE连接
        
        Args:
            client_id: 客户端ID
        """
        if client_id in self.sse_connections:
            del self.sse_connections[client_id]
            logger.info(f"SSE client unregistered: {client_id}, remaining={len(self.sse_connections)}")
        
        # 触发断开回调
        for callback in self._disconnect_callbacks:
            try:
                callback(f"sse_{client_id}")
            except Exception as e:
                logger.error(f"Disconnect callback error: {e}")
    
    async def _send_personal(self, websocket: WebSocket, message: dict):
        """发送消息给指定连接"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Send failed: {e}")
    
    def disconnect(self, connection_id: str):
        """断开连接并清理"""
        websocket = self.active_connections.pop(connection_id, None)
        
        # 从所有房间移除
        for room_connections in self.rooms.values():
            room_connections.discard(connection_id)
        
        # 清理用户映射
        user_to_remove = None
        for user_id, conn_id in self.user_connections.items():
            if conn_id == connection_id:
                user_to_remove = user_id
                break
        if user_to_remove:
            del self.user_connections[user_to_remove]
        
        # 清理元数据
        self._connection_metadata.pop(connection_id, None)
        
        # 触发断开回调
        for callback in self._disconnect_callbacks:
            try:
                callback(connection_id)
            except Exception as e:
                logger.error(f"Disconnect callback error: {e}")
        
        logger.info(f"Client disconnected: {connection_id}, remaining={self.get_total_clients()}")
    
    async def disconnect_all(self):
        """断开所有连接"""
        # 断开WebSocket连接
        for connection_id in list(self.active_connections.keys()):
            self.disconnect(connection_id)
        
        # 关闭SSE连接
        for client_id, event in self.sse_connections.items():
            event.set()
        self.sse_connections.clear()
        
        logger.info("All connections disconnected")
    
    async def send_personal(self, connection_id: str, message: dict):
        """发送消息给指定连接"""
        websocket = self.active_connections.get(connection_id)
        if websocket:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Send failed: {e}")
                self.disconnect(connection_id)
    
    async def broadcast_room(self, room: str, message: dict, exclude: Optional[str] = None):
        """向房间内所有连接广播"""
        disconnected = []
        for connection_id in list(self.rooms.get(room, set())):
            if connection_id != exclude:
                try:
                    websocket = self.active_connections.get(connection_id)
                    if websocket:
                        await websocket.send_json(message)
                except Exception as e:
                    logger.error(f"Broadcast failed: {e}")
                    disconnected.append(connection_id)
        
        # 清理断开的连接
        for conn_id in disconnected:
            self.disconnect(conn_id)
    
    async def broadcast_all(self, message: dict):
        """广播给所有连接"""
        disconnected = []
        for connection_id, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Broadcast failed: {e}")
                disconnected.append(connection_id)
        
        # 清理断开的连接
        for conn_id in disconnected:
            self.disconnect(conn_id)
    
    def get_room_clients(self, room: str) -> int:
        """获取房间内客户端数量"""
        return len(self.rooms.get(room, set()))
    
    def get_total_clients(self) -> int:
        """获取总连接数（WebSocket + SSE）"""
        return len(self.active_connections) + len(self.sse_connections)
    
    def get_total_ws_clients(self) -> int:
        """获取WebSocket连接数"""
        return len(self.active_connections)
    
    def get_total_sse_clients(self) -> int:
        """获取SSE连接数"""
        return len(self.sse_connections)
    
    def get_rooms(self) -> Dict[str, int]:
        """获取所有房间及连接数"""
        return {room: len(connections) for room, connections in self.rooms.items()}
    
    def on_disconnect(self, callback: Callable[[str], None]):
        """注册断开连接回调"""
        self._disconnect_callbacks.append(callback)
    
    def get_connection_info(self, connection_id: str) -> Optional[dict]:
        """获取连接信息"""
        return self._connection_metadata.get(connection_id)


# 全局连接管理器实例
manager = ConnectionManager()
