"""
Conversation history management - in-memory storage (can migrate to Redis later)

Design points:
- Each conversation_id maintains independent message list
- Supports context window trimming (avoid token overflow)
- Message format compatible with OpenAI API
"""
import logging
from collections import defaultdict
from typing import Optional

logger = logging.getLogger(__name__)

# Max conversation rounds to keep (1 round = 1 user + 1 assistant message)
MAX_CONVERSATION_ROUNDS = 20


class ConversationHistory:
    """History for a single conversation"""

    def __init__(self, conversation_id: str, system_prompt: str = ""):
        self.conversation_id = conversation_id
        self.messages: list[dict] = []
        if system_prompt:
            self.messages.append({
                "role": "system",
                "content": system_prompt,
            })

    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str | None = None, tool_calls: list | None = None):
        msg: dict = {"role": "assistant"}
        if content:
            msg["content"] = content
        if tool_calls:
            msg["tool_calls"] = tool_calls
        self.messages.append(msg)

    def add_tool_result(self, tool_call_id: str, content: str):
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": content,
        })

    def get_messages(self, max_rounds: int = MAX_CONVERSATION_ROUNDS) -> list[dict]:
        """Get message list, trimming old messages beyond window"""
        if len(self.messages) <= max_rounds * 2 + 1:  # +1 for system
            return self.messages

        # Keep system messages + most recent N rounds
        system_msgs = [m for m in self.messages if m["role"] == "system"]
        non_system = [m for m in self.messages if m["role"] != "system"]
        kept = non_system[-(max_rounds * 2):]
        return system_msgs + kept

    def clear(self):
        """Clear conversation (keep system prompt)"""
        self.messages = [m for m in self.messages if m["role"] == "system"]


class HistoryManager:
    """Conversation history manager"""

    def __init__(self):
        self._conversations: dict[str, ConversationHistory] = {}

    def get_or_create(
        self,
        conversation_id: str,
        system_prompt: str = "",
    ) -> ConversationHistory:
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = ConversationHistory(
                conversation_id, system_prompt
            )
        return self._conversations[conversation_id]

    def delete(self, conversation_id: str):
        self._conversations.pop(conversation_id, None)

    def list_conversations(self) -> list[str]:
        return list(self._conversations.keys())


# Global singleton
history_manager = HistoryManager()
