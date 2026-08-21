"""
DeepSeek API client - OpenAI-compatible interface wrapper

Key points:
- DeepSeek API is compatible with OpenAI SDK, just change base_url
- deepseek-chat (V3.2) supports Function Calling
- deepseek-reasoner does NOT support Function Calling (falls back to chat)
- strict mode requires base_url switch to https://api.deepseek.com/beta
"""
import json
import logging
from typing import AsyncIterator

from openai import AsyncOpenAI

from ..core.config import get_settings

logger = logging.getLogger(__name__)


class DeepSeekClient:
    """DeepSeek API async client"""

    def __init__(self):
        settings = get_settings()

        # strict mode requires base_url switch
        base_url = settings.deepseek_base_url
        if settings.deepseek_strict_mode:
            base_url = base_url.rstrip("/") + "/beta"

        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=base_url,
        )
        self.model = settings.deepseek_model
        self.max_tokens = settings.deepseek_max_tokens
        self.temperature = settings.deepseek_temperature

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        stream: bool = False,
    ) -> dict | AsyncIterator:
        """
        Call DeepSeek Chat API

        Args:
            messages: conversation message list
            tools: Function Calling tool definitions
            stream: whether to stream output

        Returns:
            Non-stream: complete response dict
            Stream: AsyncIterator
        """
        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": stream,
        }

        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await self.client.chat.completions.create(**kwargs)

            if stream:
                return response  # return AsyncStream object
            else:
                return self._parse_response(response)

        except Exception as e:
            logger.error(f"DeepSeek API call failed: {e}")
            raise

    async def chat_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> AsyncIterator[dict]:
        """
        Stream call, parse each chunk

        Yields:
            {"type": "content", "data": "..."}  - text content
            {"type": "tool_call", "data": {...}} - tool call
            {"type": "done"} - finished
        """
        stream = await self.chat(messages=messages, tools=tools, stream=True)

        # buffer for accumulating tool_calls (streamed in multiple chunks)
        tool_calls_buffer: dict[int, dict] = {}

        async for chunk in stream:
            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta

            # handle text content
            if delta.content:
                yield {"type": "content", "data": delta.content}

            # handle tool calls (streaming requires accumulation)
            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_buffer:
                        tool_calls_buffer[idx] = {
                            "id": tc.id or "",
                            "name": "",
                            "arguments": "",
                        }
                    if tc.id:
                        tool_calls_buffer[idx]["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            tool_calls_buffer[idx]["name"] = tc.function.name
                        if tc.function.arguments:
                            tool_calls_buffer[idx]["arguments"] += tc.function.arguments

            # stream end
            finish_reason = chunk.choices[0].finish_reason

            if finish_reason in ("stop", "tool_calls"):
                # output accumulated tool_calls first
                for idx in sorted(tool_calls_buffer.keys()):
                    tc_data = tool_calls_buffer[idx]
                    try:
                        args = json.loads(tc_data["arguments"])
                    except json.JSONDecodeError:
                        args = {}
                    yield {
                        "type": "tool_call",
                        "data": {
                            "id": tc_data["id"],
                            "name": tc_data["name"],
                            "arguments": args,
                        },
                    }
                yield {"type": "done"}
                return

    @staticmethod
    def _parse_response(response) -> dict:
        """Parse non-stream response"""
        message = response.choices[0].message
        result = {
            "content": message.content or "",
            "tool_calls": [],
        }

        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                result["tool_calls"].append({
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": args,
                })

        return result


# Global singleton
_client: DeepSeekClient | None = None


def get_llm_client() -> DeepSeekClient:
    global _client
    if _client is None:
        _client = DeepSeekClient()
    return _client
