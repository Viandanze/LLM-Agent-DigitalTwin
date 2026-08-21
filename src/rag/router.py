"""
RAG系统API路由
"""
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from .knowledge_base import get_knowledge_base

router = APIRouter(prefix="/rag", tags=["RAG知识检索"])

class QueryRequest(BaseModel):
    question: str
    n_results: int = 3
    doc_type: Optional[str] = None

class QueryResponse(BaseModel):
    question: str
    results: List[dict]
    context_for_llm: str

class StatsResponse(BaseModel):
    total_chunks: int
    collection_name: str

@router.post("/query", response_model=QueryResponse)
async def query_knowledge(request: QueryRequest):
    """查询知识库"""
    kb = get_knowledge_base()
    
    try:
        result = kb.query_knowledge(
            question=request.question,
            n_results=request.n_results,
            doc_type=request.doc_type
        )
        
        return QueryResponse(
            question=result["question"],
            results=result["results"],
            context_for_llm=result["context_string"]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")

@router.get("/stats", response_model=StatsResponse)
async def get_stats():
    """获取知识库统计"""
    kb = get_knowledge_base()
    stats = kb.get_stats()
    return StatsResponse(**stats)

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = "manual"
):
    """上传文档到知识库"""
    if not file.filename.endswith(('.txt', '.md')):
        raise HTTPException(status_code=400, detail="只支持.txt和.md文件")
    
    content = await file.read()
    try:
        text = content.decode('utf-8')
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件编码错误，请使用UTF-8")
    
    kb = get_knowledge_base()
    chunks = kb._generate_chunks(text, file.filename, doc_type)
    
    ids = [f"upload_{file.filename}_{i}" for i in range(len(chunks))]
    success = kb.vector_store.add_chunks(chunks, ids)
    
    if success:
        return {"message": f"成功添加 {len(chunks)} 个chunks", "chunks": len(chunks)}
    else:
        raise HTTPException(status_code=500, detail="添加文档失败")

@router.post("/rebuild")
async def rebuild_knowledge_base(knowledge_dir: str = "./knowledge"):
    """重建整个知识库"""
    kb = get_knowledge_base()
    
    try:
        kb.vector_store.delete_collection()
        total = kb.build_from_directory(knowledge_dir)
        return {"message": "知识库重建完成", "total_chunks": total}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"重建失败: {str(e)}")
