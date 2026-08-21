"""
HTTP客户端管理模块
提供全局复用的HTTP客户端，优化连接性能
"""
import asyncio
from typing import Optional, AsyncIterator
from contextlib import asynccontextmanager
from httpx import AsyncClient, Timeout, Limits
import logging

logger = logging.getLogger(__name__)


class HTTPClientManager:
    """
    HTTP客户端管理器
    
    使用单例模式管理全局HTTP客户端，优化连接复用
    """
    
    _instance: Optional["HTTPClientManager"] = None
    _client: Optional[AsyncClient] = None
    _lock: asyncio.Lock = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._lock = asyncio.Lock()
        return cls._instance
    
    @classmethod
    async def get_client(cls) -> AsyncClient:
        """
        获取HTTP客户端实例
        
        使用双检查锁定确保线程安全
        """
        if cls._client is None or not cls._client.is_closed:
            async with cls._lock:
                # 再次检查
                if cls._client is None or cls._client.is_closed:
                    cls._client = AsyncClient(
                        timeout=Timeout(
                            connect=10.0,
                            read=30.0,
                            write=30.0,
                            pool=5.0,  # 连接池超时
                        ),
                        limits=Limits(
                            max_keepalive_connections=20,
                            max_connections=100,
                            keepalive_expiry=30.0,
                        ),
                        follow_redirects=True,
                        # 压缩
                        headers={
                            "Accept-Encoding": "gzip, deflate",
                        },
                    )
                    logger.info("HTTP客户端已创建")
        return cls._client
    
    @classmethod
    async def close(cls):
        """关闭HTTP客户端"""
        if cls._client and not cls._client.is_closed:
            await cls._client.aclose()
            cls._client = None
            logger.info("HTTP客户端已关闭")
    
    @classmethod
    @asynccontextmanager
    async def session(cls) -> AsyncIterator[AsyncClient]:
        """
        异步上下文管理器
        
        Usage:
            async with HTTPClientManager.session() as client:
                response = await client.get(url)
        """
        client = await cls.get_client()
        yield client


# 便捷函数
async def get_http_client() -> AsyncClient:
    """获取HTTP客户端"""
    return await HTTPClientManager.get_client()


async def close_http_client():
    """关闭HTTP客户端"""
    await HTTPClientManager.close()


@asynccontextmanager
async def http_session():
    """HTTP会话上下文管理器"""
    async with HTTPClientManager.session() as client:
        yield client
