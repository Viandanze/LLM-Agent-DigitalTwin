"""
FastAPI application entry point - LLM Agent Digital Twin
优化版：集成高性能JSON序列化、生命周期管理、性能监控
"""
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from .realtime import routes as ws_routes, sse_routes
from .realtime.manager import manager
from .core.config import get_settings
from .core.http_client import close_http_client
from .core.logging import StructuredLogger
from ..rag.router import router as rag_router

settings = get_settings()
logger = StructuredLogger("backend.main")

# 全局应用实例
app: FastAPI = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    应用生命周期管理
    
    - startup: 初始化资源
    - shutdown: 清理资源
    """
    # Startup
    logger.info("应用启动中...")
    
    print(f"🚀 {settings.app_name} starting")
    print(f"📡 WebSocket: ws://localhost:8000/api/ws/digital-twin")
    print(f"💬 SSE Chat: POST http://localhost:8000/api/sse/chat")
    print(f"🤖 LLM Model: {settings.deepseek_model}")
    
    # Validate API Key
    if not settings.deepseek_api_key:
        print("⚠️  DEEPSEEK_API_KEY not configured! LLM features unavailable")
    else:
        print("✅ DeepSeek API Key configured")
    
    # 初始化MQTT
    try:
        from ..backend.mqtt.subscriber import mqtt_bridge
        mqtt_bridge.connect()
        print("✅ MQTT Bridge initialized")
    except Exception as e:
        print(f"⚠️  MQTT Bridge initialization failed: {e}")
    
    logger.info("应用启动完成")
    
    yield  # 应用运行中
    
    # Shutdown
    logger.info("应用关闭中...")
    
    # 关闭MQTT
    try:
        from ..backend.mqtt.subscriber import mqtt_bridge
        mqtt_bridge.disconnect()
    except Exception:
        pass
    
    # 关闭HTTP客户端
    await close_http_client()
    
    # 关闭WebSocket管理器
    await manager.disconnect_all()
    
    logger.info("应用已关闭")


def create_app() -> FastAPI:
    """
    应用工厂函数
    
    便于测试时创建独立的应用实例
    """
    _app = FastAPI(
        title=settings.app_name,
        description="LLM Agent驱动的工业数字孪生平台",
        version="0.3.0",  # Phase4版本
        lifespan=lifespan,
        default_response_class=ORJSONResponse,  # 高性能JSON
    )
    
    # CORS配置
    _app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 生产环境应限制
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 路由注册
    _app.include_router(ws_routes.router, prefix="/api", tags=["WebSocket"])
    _app.include_router(sse_routes.router, prefix="/api", tags=["SSE"])
    _app.include_router(rag_router, prefix="/api", tags=["RAG知识检索"])
    
    # 健康检查
    @_app.get("/health")
    async def health_check():
        from ..backend.mqtt.subscriber import mqtt_bridge
        from .llm.cache import llm_response_cache
        
        return {
            "status": "healthy",
            "service": settings.app_name,
            "version": "0.3.0",
            "llm_model": settings.deepseek_model,
            "connections": {
                "websocket": manager.get_total_clients(),
                "mqtt": mqtt_bridge.is_connected(),
            },
            "cache": llm_response_cache.get_stats(),
        }
    
    # 性能指标
    @_app.get("/metrics")
    async def metrics():
        from .core.logging import performance_monitor
        return {
            "performance": performance_monitor.get_all_stats(),
            "cache": llm_response_cache.get_stats(),
        }
    
    return _app


# 创建应用实例
app = create_app()


# 启动事件
@app.on_event("startup")
async def startup():
    """兼容旧版API"""
    pass


@app.on_event("shutdown")
async def shutdown():
    """兼容旧版API"""
    pass
