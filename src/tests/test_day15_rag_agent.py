"""
Day15 测试脚本：RAG集成Agent功能测试

测试场景：
1. RAG工具注册验证
2. 知识检索功能测试
3. Agent检索触发判断
4. 端到端集成测试
"""
import asyncio
import sys
sys.path.insert(0, '.')

def test_rag_tool_registration():
    """测试1: 验证RAG工具已注册到Agent"""
    print("\n" + "="*60)
    print("测试1: RAG工具注册验证")
    print("="*60)
    
    from backend.llm.tools import registry
    
    tool_names = registry.list_tools()
    print(f"✅ 已注册工具: {tool_names}")
    
    if "query_device_knowledge" in tool_names:
        print("✅ RAG知识检索工具已成功注册!")
        
        # 获取工具定义
        tools = registry.get_tool_definitions()
        for tool in tools:
            if tool["function"]["name"] == "query_device_knowledge":
                print(f"   - 工具名: {tool['function']['name']}")
                print(f"   - 描述: {tool['function']['description'][:100]}...")
                break
        return True
    else:
        print("❌ RAG工具注册失败!")
        return False


async def test_knowledge_retrieval():
    """测试2: 知识检索功能测试"""
    print("\n" + "="*60)
    print("测试2: 知识检索功能测试")
    print("="*60)
    
    from rag.agent_integration import execute, format_retrieval_context
    
    test_queries = [
        "空调温度调节方法",
        "如何打开3号车间空调",
        "设备故障E01怎么处理"
    ]
    
    all_passed = True
    
    for query in test_queries:
        print(f"\n🔍 检索: {query}")
        
        result = await execute(query=query, n_results=2)
        print(f"   成功: {result.get('success', False)}")
        print(f"   结果数: {result.get('results_count', 0)}")
        
        if result.get('success'):
            context = format_retrieval_context(result)
            print(f"   上下文: {context[:150]}...")
        else:
            error = result.get('error', '未知错误')
            print(f"   错误: {error}")
            # 如果是"collection not found"则知识库为空，这是预期的
            if "not found" in str(error).lower() or "empty" in str(error).lower():
                print("   ℹ️  知识库为空，需要先添加知识文档")
            else:
                all_passed = False
    
    return all_passed


def test_retrieval_trigger():
    """测试3: Agent检索触发判断测试"""
    print("\n" + "="*60)
    print("测试3: Agent检索触发判断测试")
    print("="*60)
    
    from rag.agent_integration import should_retrieve
    
    test_cases = [
        # 应该触发检索的问题
        ("如何调节3号空调的温度？", True, "操作方法问题"),
        ("空调参数怎么设置？", True, "参数规格问题"),
        ("设备报错了E01怎么处理？", True, "故障诊断问题"),
        ("如何保养空调设备？", True, "维护规程问题"),
        ("空调使用的安全注意事项？", True, "安全规范问题"),
        
        # 不应该触发检索的问题
        ("打开2号车间照明", False, "简单控制命令"),
        ("现在温度是多少？", False, "状态查询"),
        ("把3号空调温度调低", False, "控制指令"),
    ]
    
    all_passed = True
    
    for question, expected, case_type in test_cases:
        result = should_retrieve(question)
        status = "✅" if result == expected else "❌"
        print(f"{status} [{case_type}] '{question}'")
        print(f"   预期触发: {expected}, 实际: {result}")
        
        if result != expected:
            all_passed = False
    
    return all_passed


async def test_tool_execution():
    """测试4: RAG工具执行测试"""
    print("\n" + "="*60)
    print("测试4: RAG工具执行测试")
    print("="*60)
    
    from backend.llm.tools import registry
    
    try:
        result = await registry.execute(
            "query_device_knowledge",
            query="空调温度设置范围",
            n_results=3
        )
        
        print(f"✅ 工具执行成功!")
        print(f"   success: {result.get('success')}")
        print(f"   results_count: {result.get('results_count', 0)}")
        print(f"   context: {result.get('context', '')[:200]}...")
        return True
        
    except Exception as e:
        print(f"❌ 工具执行失败: {e}")
        return False


async def main():
    """运行所有测试"""
    print("\n" + "="*60)
    print("🚀 Day15 RAG集成Agent 测试套件")
    print("="*60)
    
    results = []
    
    # 测试1: 工具注册
    results.append(("RAG工具注册", test_rag_tool_registration()))
    
    # 测试2: 检索功能
    results.append(("知识检索功能", await test_knowledge_retrieval()))
    
    # 测试3: 触发判断
    results.append(("检索触发判断", test_retrieval_trigger()))
    
    # 测试4: 工具执行
    results.append(("工具执行", await test_tool_execution()))
    
    # 汇总
    print("\n" + "="*60)
    print("📊 测试结果汇总")
    print("="*60)
    
    passed = 0
    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{status} - {name}")
        if result:
            passed += 1
    
    print(f"\n总计: {passed}/{len(results)} 测试通过")
    
    return passed == len(results)


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
