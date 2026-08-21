"""
LLM响应缓存模块
用于减少重复的LLM调用，提升响应速度
"""
import hashlib
import json
import time
from typing import Optional, Any
from cachetools import TTLCache
import logging

logger = logging.getLogger(__name__)


class LLMResponseCache:
    """LLM响应缓存"""
    
    def __init__(self, max_size: int = 1000, ttl: int = 3600):
        """
        初始化缓存
        
        Args:
            max_size: 最大缓存条目数
            ttl: 缓存过期时间(秒)
        """
        self.cache = TTLCache(max_size=max_size, ttl=ttl)
        self.hits = 0
        self.misses = 0
    
    def _make_key(self, messages: list, tools: list) -> str:
        """
        生成缓存键
        
        使用消息内容和工具定义的SHA256哈希作为键
        """
        content = json.dumps({
            "messages": self._normalize_messages(messages),
            "tools": self._normalize_tools(tools),
        }, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content.encode()).hexdigest()
    
    def _normalize_messages(self, messages: list) -> list:
        """标准化消息列表，移除无关字段"""
        normalized = []
        for msg in messages:
            if isinstance(msg, dict):
                normalized_msg = {
                    "role": msg.get("role", ""),
                    "content": msg.get("content", ""),
                }
                # 如果有tool_calls，保留
                if "tool_calls" in msg:
                    normalized_msg["tool_calls"] = msg["tool_calls"]
                normalized.append(normalized_msg)
            else:
                normalized.append(str(msg))
        return normalized
    
    def _normalize_tools(self, tools: list) -> list:
        """标准化工具定义"""
        if not tools:
            return []
        
        normalized = []
        for tool in tools:
            if isinstance(tool, dict):
                func = tool.get("function", {})
                normalized.append({
                    "name": func.get("name", ""),
                    "description": func.get("description", ""),
                    "parameters": func.get("parameters", {}),
                })
        return normalized
    
    def get(self, messages: list, tools: list) -> Optional[dict]:
        """
        获取缓存的响应
        
        Args:
            messages: 消息列表
            tools: 工具定义列表
            
        Returns:
            缓存的响应，如果没有缓存则返回None
        """
        key = self._make_key(messages, tools)
        result = self.cache.get(key)
        
        if result is not None:
            self.hits += 1
            logger.debug(f"缓存命中: {key[:8]}...")
        else:
            self.misses += 1
            logger.debug(f"缓存未命中: {key[:8]}...")
        
        return result
    
    def set(self, messages: list, tools: list, response: dict):
        """
        存入缓存
        
        Args:
            messages: 消息列表
            tools: 工具定义列表
            response: LLM响应
        """
        key = self._make_key(messages, tools)
        self.cache[key] = response
        logger.debug(f"缓存存入: {key[:8]}...")
    
    def invalidate(self, messages: list, tools: list):
        """使指定缓存失效"""
        key = self._make_key(messages, tools)
        if key in self.cache:
            del self.cache[key]
            logger.debug(f"缓存失效: {key[:8]}...")
    
    def clear(self):
        """清空所有缓存"""
        self.cache.clear()
        self.hits = 0
        self.misses = 0
        logger.info("缓存已清空")
    
    def get_stats(self) -> dict:
        """获取缓存统计"""
        total = self.hits + self.misses
        hit_rate = (self.hits / total * 100) if total > 0 else 0
        
        return {
            "size": len(self.cache),
            "max_size": self.cache.maxsize,
            "ttl": self.cache.ttl,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(hit_rate, 2),
        }


# 全局缓存实例
llm_response_cache = LLMResponseCache()
