"""
文档分块 - 工业知识库专用策略
"""
from typing import List, Dict, Any

class IndustrialChunker:
    """
    工业设备文档分块器
    
    设计原则：
    1. 保留完整语义单元(段落/步骤)
    2. 重叠保证边界上下文不断裂
    3. 元数据保留来源信息
    """
    
    def __init__(
        self,
        chunk_size: int = 400,
        overlap: int = 80,
        min_chunk_size: int = 100
    ):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.min_chunk_size = min_chunk_size
    
    def chunk_text(
        self,
        text: str,
        source: str,
        doc_type: str = "manual"
    ) -> List[Dict[str, Any]]:
        """分块并保留元数据"""
        chunks = []
        
        # 按段落分割
        paragraphs = self._split_paragraphs(text)
        
        # 累积合并
        current_chunk = ""
        current_start = 0
        
        for para in paragraphs:
            para_len = len(para)
            
            # 超长段落特殊处理
            if para_len > self.chunk_size:
                if current_chunk:
                    chunks.append(self._make_chunk(current_chunk, current_start, source, doc_type))
                    current_chunk = ""
                chunks.extend(self._split_long_paragraph(para, source, doc_type))
                current_start += para_len + 1
                continue
            
            # 累积
            if len(current_chunk) + para_len + 1 <= self.chunk_size:
                current_chunk += para + "\n"
            else:
                if len(current_chunk) >= self.min_chunk_size:
                    chunks.append(self._make_chunk(current_chunk, current_start, source, doc_type))
                
                # 滑动窗口
                overlap_start = max(0, len(current_chunk) - self.overlap)
                current_chunk = current_chunk[overlap_start:] + para + "\n"
                current_start += para_len + 1 - overlap_start
        
        # 处理最后一块
        if current_chunk and len(current_chunk) >= self.min_chunk_size:
            chunks.append(self._make_chunk(current_chunk, current_start, source, doc_type))
        
        return chunks
    
    def _split_paragraphs(self, text: str) -> List[str]:
        """按段落分割"""
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        return [p.strip() for p in text.split('\n\n') if p.strip()]
    
    def _split_long_paragraph(self, para: str, source: str, doc_type: str) -> List[Dict]:
        """切分超长段落"""
        chunks = []
        start = 0
        while start < len(para):
            end = start + self.chunk_size
            chunk_text = para[start:end]
            chunks.append(self._make_chunk(chunk_text, start, source, doc_type))
            start += self.chunk_size - self.overlap
        return chunks
    
    def _make_chunk(
        self,
        text: str,
        position: int,
        source: str,
        doc_type: str
    ) -> Dict[str, Any]:
        """构建chunk对象"""
        return {
            "content": text.strip(),
            "metadata": {
                "source": source,
                "type": doc_type,
                "position": position,
                "char_count": len(text)
            }
        }
