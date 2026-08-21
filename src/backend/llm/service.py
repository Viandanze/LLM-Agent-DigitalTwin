"""
LLM Agent service layer

Core responsibilities:
1. Receive user message, build conversation context
2. Call LLM (with Function Calling)
3. If LLM returns tool_calls -> execute tools -> send result back to LLM -> loop
4. If LLM returns pure text -> return to user
5. Support streaming output (SSE event stream)
"""
import json
import logging
import uuid
from typing import AsyncIterator

from .client import get_llm_client
from .tools import registry
from .history import history_manager
from ..core.config import get_settings

logger = logging.getLogger(__name__)


class LLMAgentService:
    """LLM Agent service"""

    def __init__(self):
        self.settings = get_settings()

    async def chat(
        self,
        message: str,
        conversation_id: str | None = None,
        stream: bool = False,
    ) -> dict | AsyncIterator:
        """
        Process user message

        Args:
            message: user input
            conversation_id: conversation ID (None for new)
            stream: whether to stream output

        Returns:
            Non-stream: {"content": "...", "conversation_id": "..."}
            Stream: AsyncIterator of SSE event dict
        """
        # 1. Get or create conversation
        if conversation_id is None:
            conversation_id = str(uuid.uuid4())

        conv = history_manager.get_or_create(
            conversation_id,
            system_prompt=self.settings.agent_system_prompt,
        )
        conv.add_user_message(message)

        # 2. Get tool definitions
        tools = registry.get_tool_definitions()

        # 3. Execute Agent loop
        if stream:
            return self._chat_stream(conv, tools, conversation_id)
        else:
            return await self._chat_sync(conv, tools, conversation_id)

    async def _chat_sync(
        self,
        conv,
        tools: list[dict],
        conversation_id: str,
    ) -> dict:
        """Non-stream Agent loop"""
        client = get_llm_client()
        max_iterations = self.settings.agent_max_iterations

        for i in range(max_iterations):
            logger.info(f"Agent iteration {i+1}/{max_iterations}")

            # Call LLM
            response = await client.chat(
                messages=conv.get_messages(),
                tools=tools,
                stream=False,
            )

            # If no tool_calls, return directly
            if not response["tool_calls"]:
                conv.add_assistant_message(content=response["content"])
                return {
                    "content": response["content"],
                    "conversation_id": conversation_id,
                    "iterations": i + 1,
                }

            # Has tool_calls, execute tools
            # First add assistant's tool_calls message to history
            tool_calls_for_history = []
            for tc in response["tool_calls"]:
                tool_calls_for_history.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    },
                })

            conv.add_assistant_message(tool_calls=tool_calls_for_history)

            # Execute each tool call
            for tc in response["tool_calls"]:
                logger.info(f"Executing tool: {tc['name']}({tc['arguments']})")
                result = await registry.execute(tc["name"], **tc["arguments"])
                # Add tool result to conversation
                conv.add_tool_result(
                    tool_call_id=tc["id"],
                    content=json.dumps(result, ensure_ascii=False),
                )

        # Exceeded max iterations
        return {
            "content": "抱歉，处理您的请求时超过了最大迭代次数，请简化您的需求后重试。",
            "conversation_id": conversation_id,
            "iterations": max_iterations,
        }

    async def _chat_stream(
        self,
        conv,
        tools: list[dict],
        conversation_id: str,
    ) -> AsyncIterator:
        """Stream Agent loop - generates SSE events"""
        client = get_llm_client()
        max_iterations = self.settings.agent_max_iterations

        yield {
            "type": "agent_start",
            "data": {"conversation_id": conversation_id},
        }

        for i in range(max_iterations):
            yield {
                "type": "iteration",
                "data": {"current": i + 1, "max": max_iterations},
            }

            # Call LLM (streaming)
            content_buffer = ""
            tool_calls_buffer: list[dict] = []

            async for event in client.chat_stream(
                messages=conv.get_messages(),
                tools=tools,
            ):
                if event["type"] == "content":
                    content_buffer += event["data"]
                    yield {"type": "token", "data": event["data"]}

                elif event["type"] == "tool_call":
                    tool_calls_buffer.append(event["data"])
                    yield {"type": "tool_call", "data": event["data"]}

                elif event["type"] == "done":
                    pass  # continue processing

            # No tool calls -> return result
            if not tool_calls_buffer:
                conv.add_assistant_message(content=content_buffer)
                yield {
                    "type": "agent_end",
                    "data": {
                        "content": content_buffer,
                        "conversation_id": conversation_id,
                        "iterations": i + 1,
                    },
                }
                return

            # Has tool calls -> execute and continue loop
            tool_calls_for_history = []
            for tc in tool_calls_buffer:
                tool_calls_for_history.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    },
                })

            conv.add_assistant_message(tool_calls=tool_calls_for_history)

            # Execute each tool
            for tc in tool_calls_buffer:
                yield {
                    "type": "tool_executing",
                    "data": {"name": tc["name"], "arguments": tc["arguments"]},
                }

                result = await registry.execute(tc["name"], **tc["arguments"])

                yield {"type": "tool_result", "data": result}

                conv.add_tool_result(
                    tool_call_id=tc["id"],
                    content=json.dumps(result, ensure_ascii=False),
                )

        # Exceeded max iterations
        yield {
            "type": "agent_end",
            "data": {
                "content": "抱歉，处理超过了最大迭代次数。",
                "conversation_id": conversation_id,
                "iterations": max_iterations,
            },
        }


# Global singleton
agent_service = LLMAgentService()
