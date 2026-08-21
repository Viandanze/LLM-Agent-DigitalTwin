"""
Embedding模型管理 - 使用BGE中文优化模型
"""
from sentence_transformers import SentenceTransformer
from typing import List
import torch

class EmbeddingManager:
    """向量化管理器"""
    
    def __init__(
        self,
        model_name: str = "BAAI/bge-small-zh-v1.5",
        device: str = "cpu"  # 开发环境用CPU，生产用cuda
    ):
        print(f"🔄 加载Embedding模型: {model_name}")
        self.model = SentenceTransformer(model_name, device=device)
        self.model.eval()
        print(f"✅ Embedding模型加载完成，向量维度: {self.get_dimension()}")
        
    def encode(self, texts: List[str], normalize: bool = True) -> List[List[float]]:
        """文本向量化"""
        embeddings = self.model.encode(
            texts,
            normalize_embeddings=normalize,
            show_progress_bar=False
        )
        return embeddings.tolist()
    
    def get_dimension(self) -> int:
        """获取向量维度"""
        return self.model.get_sentence_embedding_dimension()

# 全局单例
_embedding_manager = None

def get_embedding_manager() -> EmbeddingManager:
    global _embedding_manager
    if _embedding_manager is None:
        _embedding_manager = EmbeddingManager()
    return _embedding_manager
