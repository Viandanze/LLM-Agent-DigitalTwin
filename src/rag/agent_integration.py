"""
RAG知识检索工具 - Agent集成版

将RAG知识库封装为Agent可调用的工具，实现知识增强决策。
"""
from typing import Optional, Dict, Any, List
from .knowledge_base import get_knowledge_base

# ============================================================
# 工具定义（用于注册到Agent）
# ============================================================

TOOL_NAME = "query_device_knowledge"
TOOL_DESCRIPTION = """
当用户询问设备操作方法、参数设置、故障诊断、维护规程、安全规范时使用。
输入问题描述，系统会检索相关设备手册和技术文档。

适用场景：
- "如何操作3号空调？"
- "空调参数怎么设置？"
- "设备报错了怎么办？"
- "这个设备的最大功率是多少？"
- "安全操作规程是什么？"
- "怎么调节温度/湿度/亮度？"

不适用场景：
- 简单设备控制命令（如"打开灯"）
- 状态查询（如"现在温度是多少"）
"""

TOOL_PARAMETERS = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "要检索的问题或主题，例如：'空调温度设置范围'、'故障代码E01处理方法'"
        },
        "doc_type": {
            "type": "string",
            "enum": ["manual", "procedure", "safety", "general", None],
            "description": "文档类型筛选（可选）：manual=设备手册, procedure=操作规程, safety=安全规范, general=通用文档"
        },
        "n_results": {
            "type": "integer",
            "description": "返回结果数量，默认3条",
            "default": 3
        }
    },
    "required": ["query"]
}


# ============================================================
# 检索触发关键词（辅助Agent判断何时需要检索）
# ============================================================

RETRIEVAL_TRIGGER_PATTERNS = [
    # 操作方法类
    "如何", "怎么", "操作", "调节", "设置", "使用", "使用",
    # 参数规格类
    "参数", "规格", "功率", "温度范围", "压力", "电压",
    # 故障诊断类
    "故障", "报错", "错误", "异常", "问题", "不工作",
    # 维护保养类
    "维护", "保养", "清洁", "检修", "维修",
    # 安全规范类
    "安全", "注意", "规程", "规范", "禁止", "警告",
    # 原理说明类
    "原理", "机制", "工作原理", "结构"
]


def should_retrieve(question: str) -> bool:
    """
    判断用户问题是否应该触发RAG检索
    
    Args:
        question: 用户输入的问题
        
    Returns:
        True if RAG retrieval is recommended
    """
    question_lower = question.lower()
    return any(pattern in question_lower for pattern in RETRIEVAL_TRIGGER_PATTERNS)


async def execute(
    query: str,
    doc_type: Optional[str] = None,
    n_results: int = 3
) -> Dict[str, Any]:
    """
    执行知识库检索
    
    Args:
        query: 检索问题
        doc_type: 文档类型筛选
        n_results: 返回结果数量
        
    Returns:
        检索结果字典，包含：
        - success: 是否成功
        - query: 检索的问题
        - results: 检索到的文档列表
        - context_for_llm: 格式化上下文字符串
    """
    kb = get_knowledge_base()
    
    try:
        result = kb.query_knowledge(
            question=query,
            n_results=n_results,
            doc_type=doc_type
        )
        
        # 格式化返回
        return {
            "success": True,
            "query": result["question"],
            "results_count": len(result["results"]),
            "results": result["results"],
            "context_for_llm": result["context_string"]
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "results": [],
            "context_for_llm": ""
        }


def format_retrieval_context(retrieval_result: Dict[str, Any]) -> str:
    """
    将检索结果格式化为LLM可读的上下文字符串
    
    Args:
        retrieval_result: execute() 返回的结果
        
    Returns:
        格式化的上下文字符串
    """
    if not retrieval_result.get("success"):
        return f"⚠️ 知识库检索失败: {retrieval_result.get('error', '未知错误')}"
    
    results = retrieval_result.get("results", [])
    if not results:
        return "🔍 知识库未找到相关信息"
    
    # 构建格式化输出
    context_parts = []
    
    for i, r in enumerate(results, 1):
        source = r.get("source", "未知来源")
        content = r.get("content", "")
        score = r.get("relevance_score", 0)
        doc_type = r.get("type", "general")
        
        # 截断过长内容，保留关键信息
        if len(content) > 800:
            content = content[:800] + "..."
        
        context_parts.append(
            f"【参考{i}】📄 {source} | 类型: {doc_type} | 相关度: {score:.0%}\n"
            f"{content}"
        )
    
    header = f"📚 已从知识库检索到 {len(results)} 条相关信息：\n"
    footer = "\n请基于以上设备手册内容，结合当前设备状态，回答用户问题。"
    
    return header + "\n\n".join(context_parts) + footer


# ============================================================
# 工具元数据（用于Agent注册）
# ============================================================

TOOL_METADATA = {
    "name": TOOL_NAME,
    "description": TOOL_DESCRIPTION,
    "parameters": TOOL_PARAMETERS
}


# ============================================================
# 导出
# ============================================================

__all__ = [
    "TOOL_NAME",
    "TOOL_DESCRIPTION", 
    "TOOL_PARAMETERS",
    "TOOL_METADATA",
    "RETRIEVAL_TRIGGER_PATTERNS",
    "should_retrieve",
    "execute",
    "format_retrieval_context"
]
