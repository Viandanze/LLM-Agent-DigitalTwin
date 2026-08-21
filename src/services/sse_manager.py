"""SSE告警推送管理器"""
import asyncio
import json
import logging
from typing import AsyncGenerator, Optional

logger = logging.getLogger(__name__)


class SSEAlertManager:
    """SSE告警推送管理器"""

    def __init__(self, max_queue_size: int = 100):
        self._subscribers: dict[str, asyncio.Queue] = {}
        self._max_queue_size = max_queue_size
        self._lock = asyncio.Lock()

    async def subscribe(self, user_id: str) -> AsyncGenerator:
        """用户订阅告警SSE流"""
        queue = asyncio.Queue(maxsize=self._max_queue_size)
        
        async with self._lock:
            self._subscribers[user_id] = queue

        logger.info(f"[SSE] User {user_id} subscribed to alerts")

        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30)
                    yield {
                        "event": event["type"],
                        "data": json.dumps(event["data"], ensure_ascii=False)
                    }
                except asyncio.TimeoutError:
                    # 发送心跳保持连接
                    yield {"event": "heartbeat", "data": json.dumps({"time": asyncio.get_event_loop().time()})}
        finally:
            async with self._lock:
                self._subscribers.pop(user_id, None)
            logger.info(f"[SSE] User {user_id} unsubscribed")

    async def push_alert(self, user_id: str, alert_data: dict):
        """向指定用户推送告警"""
        async with self._lock:
            if user_id in self._subscribers:
                try:
                    self._subscribers[user_id].put_nowait({
                        "type": "alert",
                        "data": alert_data
                    })
                    logger.debug(f"[SSE] Alert pushed to user {user_id}")
                except asyncio.QueueFull:
                    logger.warning(f"[SSE] Queue full for user {user_id}, alert dropped")

    async def broadcast(self, alert_data: dict):
        """广播告警给所有订阅者"""
        async with self._lock:
            subscribers = list(self._subscribers.items())

        for user_id, queue in subscribers:
            try:
                queue.put_nowait({
                    "type": "alert",
                    "data": alert_data
                })
            except asyncio.QueueFull:
                logger.warning(f"[SSE] Queue full for user {user_id}, alert dropped")

    async def get_subscriber_count(self) -> int:
        """获取当前订阅者数量"""
        async with self._lock:
            return len(self._subscribers)


# 全局SSE管理器实例
sse_manager = SSEAlertManager()
