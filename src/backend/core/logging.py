"""
结构化日志模块
提供统一的日志格式和日志级别控制
"""
import logging
import json
import sys
from datetime import datetime
from typing import Any, Dict, Optional
from functools import wraps
import asyncio
import time


class StructuredFormatter(logging.Formatter):
    """结构化日志格式化器"""
    
    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录"""
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        
        # 添加额外字段
        if hasattr(record, "extra_data"):
            log_data.update(record.extra_data)
        
        # 添加异常信息
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # 添加源码位置(仅DEBUG模式)
        if record.levelno <= logging.DEBUG:
            log_data["location"] = {
                "file": record.filename,
                "line": record.lineno,
                "function": record.funcName,
            }
        
        return json.dumps(log_data, ensure_ascii=False, default=str)


class StructuredLogger:
    """
    结构化日志记录器
    
    提供统一的日志接口，支持额外字段和结构化输出
    """
    
    def __init__(self, name: str, level: int = logging.INFO):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)
        
        # 避免重复添加处理器
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(StructuredFormatter())
            self.logger.addHandler(handler)
    
    def _log(self, level: int, message: str, **kwargs):
        """内部日志方法"""
        extra = {"extra_data": kwargs} if kwargs else {}
        self.logger.log(level, message, extra=extra)
    
    def debug(self, message: str, **kwargs):
        self._log(logging.DEBUG, message, **kwargs)
    
    def info(self, message: str, **kwargs):
        self._log(logging.INFO, message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        self._log(logging.WARNING, message, **kwargs)
    
    def error(self, message: str, **kwargs):
        self._log(logging.ERROR, message, **kwargs)
    
    def critical(self, message: str, **kwargs):
        self._log(logging.CRITICAL, message, **kwargs)
    
    def exception(self, message: str, **kwargs):
        """记录异常信息"""
        kwargs["exc_info"] = True
        self._log(logging.ERROR, message, **kwargs)


def monitor_performance(func=None, *, log_args: bool = False, log_result: bool = False):
    """
    性能监控装饰器
    
    Args:
        func: 被装饰的函数
        log_args: 是否记录函数参数
        log_result: 是否记录函数返回值
    
    Usage:
        @monitor_performance
        async def my_function():
            pass
        
        @monitor_performance(log_args=True, log_result=True)
        async def my_function(arg1, arg2):
            pass
    """
    def decorator(fn):
        @wraps(fn)
        async def async_wrapper(*args, **kwargs):
            func_name = fn.__qualname__
            logger = StructuredLogger(f"perf.{fn.__module__}")
            
            start_time = time.perf_counter()
            start_memory = get_memory_usage()
            
            logger.debug(
                f"开始执行 {func_name}",
                args=str(args[:3]) if log_args else None,
                kwargs=str(kwargs) if log_args else None,
            )
            
            try:
                result = await fn(*args, **kwargs)
                
                duration = time.perf_counter() - start_time
                memory_delta = get_memory_usage() - start_memory
                
                logger.info(
                    f"执行完成 {func_name}",
                    duration_ms=round(duration * 1000, 2),
                    memory_delta_mb=round(memory_delta, 2),
                    success=True,
                )
                
                if log_result:
                    logger.debug(f"结果: {str(result)[:200]}")
                
                return result
                
            except Exception as e:
                duration = time.perf_counter() - start_time
                
                logger.error(
                    f"执行失败 {func_name}",
                    duration_ms=round(duration * 1000, 2),
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise
        
        @wraps(fn)
        def sync_wrapper(*args, **kwargs):
            func_name = fn.__qualname__
            logger = StructuredLogger(f"perf.{fn.__module__}")
            
            start_time = time.perf_counter()
            start_memory = get_memory_usage()
            
            logger.debug(f"开始执行 {func_name}")
            
            try:
                result = fn(*args, **kwargs)
                
                duration = time.perf_counter() - start_time
                memory_delta = get_memory_usage() - start_memory
                
                logger.info(
                    f"执行完成 {func_name}",
                    duration_ms=round(duration * 1000, 2),
                    memory_delta_mb=round(memory_delta, 2),
                    success=True,
                )
                
                return result
                
            except Exception as e:
                duration = time.perf_counter() - start_time
                
                logger.error(
                    f"执行失败 {func_name}",
                    duration_ms=round(duration * 1000, 2),
                    error=str(e),
                )
                raise
        
        if asyncio.iscoroutinefunction(fn):
            return async_wrapper
        return sync_wrapper
    
    if func is None:
        return decorator
    return decorator(func)


def get_memory_usage() -> float:
    """获取当前内存使用量(MB)"""
    try:
        import psutil
        process = psutil.Process()
        return process.memory_info().rss / 1024 / 1024
    except ImportError:
        return 0.0


class PerformanceMonitor:
    """性能监控器"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance
    
    def _init(self):
        """初始化"""
        self.metrics: Dict[str, list] = {}
        self.logger = StructuredLogger("performance")
    
    def record(self, metric_name: str, value: float, tags: Optional[dict] = None):
        """记录指标"""
        if metric_name not in self.metrics:
            self.metrics[metric_name] = []
        
        self.metrics[metric_name].append({
            "value": value,
            "timestamp": time.time(),
            "tags": tags or {},
        })
        
        # 只保留最近1000条
        if len(self.metrics[metric_name]) > 1000:
            self.metrics[metric_name] = self.metrics[metric_name][-1000:]
    
    def get_stats(self, metric_name: str) -> Optional[dict]:
        """获取指标统计"""
        if metric_name not in self.metrics:
            return None
        
        values = [m["value"] for m in self.metrics[metric_name]]
        
        if not values:
            return None
        
        sorted_values = sorted(values)
        count = len(values)
        
        return {
            "count": count,
            "min": min(values),
            "max": max(values),
            "avg": sum(values) / count,
            "p50": sorted_values[int(count * 0.5)],
            "p95": sorted_values[int(count * 0.95)],
            "p99": sorted_values[int(count * 0.99)] if count >= 100 else sorted_values[-1],
        }
    
    def get_all_stats(self) -> dict:
        """获取所有指标统计"""
        return {
            name: self.get_stats(name)
            for name in self.metrics
        }


# 全局性能监控器
performance_monitor = PerformanceMonitor()


def log_performance(metric_name: str):
    """
    性能日志装饰器
    
    Usage:
        @log_performance("llm_chat")
        async def chat():
            pass
    """
    def decorator(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                result = await fn(*args, **kwargs)
                duration = time.perf_counter() - start
                performance_monitor.record(metric_name, duration * 1000)
                return result
            except Exception:
                duration = time.perf_counter() - start
                performance_monitor.record(f"{metric_name}_error", duration * 1000)
                raise
        return wrapper
    return decorator
