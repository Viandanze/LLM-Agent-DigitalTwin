"""
Day9 end-to-end test - LLM Agent Function Calling

Test flow:
1. Basic conversation (no tool call)
2. Device control (single tool call)
3. Query device status
4. Multi-step reasoning (query + control)
5. Error input handling
"""
import asyncio
import sys
import os

# Add project path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.llm.service import agent_service
from backend.llm.tools import registry
from backend.core.config import get_settings


def test_tool_registry():
    """Test tool registry"""
    print("\n" + "=" * 50)
    print("🧪 测试工具注册表")
    print("=" * 50)

    tools = registry.get_tool_definitions()
    print(f"已注册 {len(tools)} 个工具: {registry.list_tools()}")

    # Test tool execution (no API Key needed)
    result = asyncio.run(registry.execute("control_ac", room=1, action="on"))
    print(f"✅ control_ac(room=1, action=on): {result}")

    result = asyncio.run(registry.execute("control_ac", room=3, action="set_temp", temperature=25))
    print(f"✅ control_ac(room=3, action=set_temp, temperature=25): {result}")

    result = asyncio.run(registry.execute("control_light", room=2, action="set_brightness", brightness=50))
    print(f"✅ control_light(room=2, action=set_brightness, brightness=50): {result}")

    result = asyncio.run(registry.execute("query_device_status", room=1))
    print(f"✅ query_device_status(room=1): {result}")

    result = asyncio.run(registry.execute("control_ac", room=99, action="on"))
    print(f"✅ control_ac(room=99) error handling: {result}")


async def test_basic_chat():
    """Test basic conversation"""
    print("\n" + "=" * 50)
    print("🧪 测试基础对话（无工具调用）")
    print("=" * 50)

    result = await agent_service.chat("你好，你是谁？你能做什么？")
    print(f"🤖 Reply: {result['content'][:200]}...")
    print(f"   Conversation ID: {result['conversation_id']}")
    print(f"   Iterations: {result['iterations']}")


async def test_device_control():
    """Test device control"""
    print("\n" + "=" * 50)
    print("🧪 测试设备控制（Function Calling）")
    print("=" * 50)

    result = await agent_service.chat("把3号车间的空调打开，温度设到25度")
    print(f"🤖 Reply: {result['content']}")
    print(f"   Iterations: {result['iterations']}")


async def test_query_status():
    """Test device query"""
    print("\n" + "=" * 50)
    print("🧪 测试设备状态查询")
    print("=" * 50)

    result = await agent_service.chat("查看1号车间所有设备的状态")
    print(f"🤖 Reply: {result['content']}")


async def test_stream_chat():
    """Test streaming output"""
    print("\n" + "=" * 50)
    print("🧪 测试流式输出")
    print("=" * 50)

    stream = agent_service.chat("打开2号车间的灯", stream=True)
    async for event in stream:
        if event["type"] == "token":
            print(event["data"], end="", flush=True)
        elif event["type"] == "tool_call":
            print(f"\n🔧 Tool call: {event['data']['name']}({event['data']['arguments']})")
        elif event["type"] == "tool_result":
            print(f"📋 Tool result: {event['data']}")
        elif event["type"] == "agent_end":
            print(f"\n✅ Done, {event['data'].get('iterations', '?')} iterations")
    print()


async def test_multi_turn():
    """Test multi-turn conversation"""
    print("\n" + "=" * 50)
    print("🧪 测试多轮对话")
    print("=" * 50)

    conv_id = None

    # Round 1
    result1 = await agent_service.chat("3号车间现在什么情况？", conversation_id=conv_id)
    conv_id = result1["conversation_id"]
    print(f"Round 1: {result1['content'][:150]}...")

    # Round 2 (same conversation)
    result2 = await agent_service.chat("把它的空调打开，温度设到24度", conversation_id=conv_id)
    print(f"Round 2: {result2['content'][:150]}...")

    print(f"Conversation ID: {conv_id}")


def main():
    settings = get_settings()

    # Test features that don't require API Key first
    test_tool_registry()

    if not settings.deepseek_api_key:
        print("\n⚠️  DEEPSEEK_API_KEY not configured, skipping LLM tests")
        print("Please set environment variable or configure API Key in .env file")
        return

    # Test features that require API Key
    print("\n🚀 Starting LLM integration tests...")

    asyncio.run(test_basic_chat())
    asyncio.run(test_device_control())
    asyncio.run(test_query_status())
    asyncio.run(test_stream_chat())
    asyncio.run(test_multi_turn())

    print("\n✅ All tests complete!")


if __name__ == "__main__":
    main()
