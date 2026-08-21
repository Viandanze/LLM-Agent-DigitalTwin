"""
ChromaDB向量库管理
"""
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any, Optional
import os

class VectorStore:
    """ChromaDB向量库封装"""
    
    def __init__(
        self,
        persist_directory: str = "./data/chroma_db",
        collection_name: str = "industrial_knowledge"
    ):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        
        os.makedirs(persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )
        
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"description": "工业数字孪生设备知识库"}
        )
        print(f"✅ 向量库已连接: {collection_name}, 现有chunks: {self.collection.count()}")
    
    def add_chunks(
        self,
        chunks: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> bool:
        """批量添加chunks"""
        if not chunks:
            return False
        
        if ids is None:
            ids = [f"chunk_{i}" for i in range(len(chunks))]
        
        documents = [c["content"] for c in chunks]
        metadatas = [c["metadata"] for c in chunks]
        
        try:
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            return True
        except Exception as e:
            print(f"❌ 添加chunks失败: {e}")
            return False
    
    def query(
        self,
        query_text: str,
        n_results: int = 3,
        filter_metadata: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """相似度检索"""
        return self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=filter_metadata,
            include=["documents", "metadatas", "distances"]
        )
    
    def get_context_string(
        self,
        query_text: str,
        n_results: int = 3,
        max_total_chars: int = 2000
    ) -> str:
        """获取格式化上下文字符串"""
        results = self.query(query_text, n_results)
        
        contexts = []
        total_chars = 0
        
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i]
            
            chunk_size = len(doc) + 100
            if total_chars + chunk_size > max_total_chars:
                break
            
            chunk_text = f"[来源: {meta['source']} | 类型: {meta['type']}]\n{doc}"
            contexts.append(chunk_text)
            total_chars += chunk_size
        
        return "\n\n---\n\n".join(contexts)
    
    def delete_collection(self):
        """删除集合"""
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(name=self.collection_name)
    
    def get_stats(self) -> Dict[str, int]:
        """获取统计信息"""
        return {
            "total_chunks": self.collection.count(),
            "collection_name": self.collection_name
        }
