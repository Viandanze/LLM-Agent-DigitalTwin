"""
统一配置中心 - 环境变量 + 默认值
"""
import os
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用全局配置"""

    # ---- 应用 ----
    app_name: str = "LLM Agent Digital Twin"
    debug: bool = True

    # ---- DeepSeek API ----
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"  # V3.2 non-thinking mode, supports Function Calling
    deepseek_max_tokens: int = 2048
    deepseek_temperature: float = 0.3  # industrial control needs deterministic output
    deepseek_strict_mode: bool = False  # strict mode requires base_url switch to /beta

    # ---- MQTT ----
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""

    # ---- Agent ----
    agent_max_iterations: int = 5  # ReAct max iterations
    agent_system_prompt: str = (
        "你是一个工业数字孪生系统的智能助手。你可以通过调用工具来控制和查询工厂设备。\n"
        "当前工厂有以下区域：1号车间、2号车间、3号车间、仓库、机房。\n"
        "每个车间配有空调、照明和温湿度传感器。\n"
        "请用中文回复，简洁明了。执行设备操作时先确认参数，操作后反馈结果。"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """获取全局配置单例"""
    return Settings()
