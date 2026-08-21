"""
工业设备知识库 - 内容设计与初始化
"""
from .chunker import IndustrialChunker
from .vector_store import VectorStore
from .embeddings import get_embedding_manager
from typing import List, Dict, Optional
import os

class IndustrialKnowledgeBase:
    """工业数字孪生设备知识库"""
    
    def __init__(self):
        self.chunker = IndustrialChunker()
        self.vector_store = VectorStore()
        self.embedding_manager = get_embedding_manager()
    
    def _load_knowledge_file(self, file_path: str) -> str:
        """加载知识文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    
    def _generate_chunks(self, text: str, source: str, doc_type: str) -> List[Dict]:
        """生成chunks"""
        chunks = self.chunker.chunk_text(text, source, doc_type)
        
        texts = [c["content"] for c in chunks]
        embeddings = self.embedding_manager.encode(texts)
        
        for i, chunk in enumerate(chunks):
            chunk["embedding"] = embeddings[i]
        
        return chunks
    
    def build_from_directory(self, knowledge_dir: str = "./knowledge"):
        """从目录构建知识库"""
        print("🗄️ 开始构建知识库...")
        
        total_chunks = 0
        
        for root, dirs, files in os.walk(knowledge_dir):
            for file in files:
                if not file.endswith(('.txt', '.md')):
                    continue
                
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, knowledge_dir)
                
                if 'device' in root or 'manual' in file.lower():
                    doc_type = "manual"
                elif 'procedure' in root or 'sop' in file.lower():
                    doc_type = "procedure"
                elif 'safety' in root:
                    doc_type = "safety"
                else:
                    doc_type = "general"
                
                print(f"  📄 处理: {relative_path}")
                
                text = self._load_knowledge_file(file_path)
                chunks = self._generate_chunks(text, relative_path, doc_type)
                
                ids = [f"{relative_path}_{i}" for i in range(len(chunks))]
                self.vector_store.add_chunks(chunks, ids)
                
                total_chunks += len(chunks)
                print(f"    → 生成 {len(chunks)} 个chunks")
        
        print(f"✅ 知识库构建完成: 共 {total_chunks} 个chunks")
        return total_chunks
    
    def query_knowledge(
        self,
        question: str,
        n_results: int = 3,
        doc_type: Optional[str] = None
    ) -> Dict:
        """查询知识库"""
        filter_meta = {"type": doc_type} if doc_type else None
        
        results = self.vector_store.query(
            question,
            n_results=n_results,
            filter_metadata=filter_meta
        )
        
        formatted = []
        for i in range(len(results["documents"][0])):
            formatted.append({
                "content": results["documents"][0][i],
                "source": results["metadatas"][0][i]["source"],
                "type": results["metadatas"][0][i]["type"],
                "relevance_score": 1 - results["distances"][0][i]
            })
        
        return {
            "question": question,
            "results": formatted,
            "context_string": self.vector_store.get_context_string(question, n_results)
        }
    
    def get_stats(self) -> Dict:
        """获取知识库统计"""
        return self.vector_store.get_stats()


# 全局单例
_knowledge_base = None

def get_knowledge_base() -> IndustrialKnowledgeBase:
    global _knowledge_base
    if _knowledge_base is None:
        _knowledge_base = IndustrialKnowledgeBase()
    return _knowledge_base
