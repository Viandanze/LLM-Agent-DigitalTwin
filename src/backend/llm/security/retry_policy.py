"""
重试策略与异常恢复
"""
import asyncio
import logging
from typing import Callable, Any, Optional, TypeVar
from functools import wraps
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

T = TypeVar('T')


class RetryStrategy(Enum):
    NO_RETRY = "no_retry"
    EXPONENTIAL_BACKOFF = "exponential_backoff"
    LINEAR_BACKOFF = "linear_backoff"
    IMMEDIATE = "immediate"


@dataclass
class RetryConfig:
    max_attempts: int = 3
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL_BACKOFF
    base_delay: float = 1.0
    max_delay: float = 10.0
    jitter: bool = True


class NonRetryableError(Exception):
    """不可重试的错误"""
    pass


def with_retry(config: Optional[RetryConfig] = None):
    """重试装饰器"""
    if config is None:
        config = RetryConfig()
    
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            import random
            last_exception = None
            
            for attempt in range(config.max_attempts):
                try:
                    return await func(*args, **kwargs)
                
                except NonRetryableError:
                    raise
                
                except Exception as e:
                    last_exception = e
                    is_retryable = _is_retryable_error(e)
                    
                    if not is_retryable or attempt == config.max_attempts - 1:
                        logger.error(f"Non-retryable error or max attempts: {e}")
                        raise
                    
                    delay = _calculate_delay(config, attempt, random)
                    logger.warning(
                        f"Attempt {attempt + 1}/{config.max_attempts} failed: {e}. "
                        f"Retrying in {delay:.2f}s..."
                    )
                    await asyncio.sleep(delay)
            
            raise last_exception
        
        return wrapper
    return decorator


def _is_retryable_error(error: Exception) -> bool:
    """判断错误是否可重试"""
    if isinstance(error, (ConnectionError, TimeoutError, OSError)):
        return True
    if "mqtt" in str(error).lower() or "timeout" in str(error).lower():
        return True
    if "rate limit" in str(error).lower() or "429" in str(error):
        return True
    if "temporarily" in str(error).lower() or "unavailable" in str(error).lower():
        return True
    return False


def _calculate_delay(config: RetryConfig, attempt: int, random_module) -> float:
    """计算重试延迟"""
    if config.strategy == RetryStrategy.EXPONENTIAL_BACKOFF:
        delay = config.base_delay * (2 ** attempt)
    elif config.strategy == RetryStrategy.LINEAR_BACKOFF:
        delay = config.base_delay * (attempt + 1)
    else:
        delay = config.base_delay
    
    if config.jitter:
        delay = delay * (0.5 + random_module.random() * 0.5)
    
    return min(delay, config.max_delay)
