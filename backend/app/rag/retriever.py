"""知识检索：查询向量化 → Qdrant 相似度检索 → 带来源的 chunk 列表。

外部 embedding 不可用时提供**关键词兜底**：从 PostgreSQL 的知识文档中按英文词 +
中文双字重叠度排序，返回真实文档片段。兜底只做词面相关，不伪造内容；调用方可从
``last_mode`` 看到本次是 ``vector`` 还是 ``keyword_fallback``。
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.text import lexical_tokens
from ..models import KnowledgeDocument
from ..repositories import KnowledgeDocumentRepository
from ..schemas.rag import KnowledgeChunk
from .embedding import EmbeddingProvider
from .vector_store import QdrantVectorStore


class KnowledgeRetriever:
    """检索知识库：优先向量检索，外部依赖不可用时回落到真实文档的关键词检索。"""

    last_mode: str = "vector"

    def __init__(
        self,
        embeddings: EmbeddingProvider,
        vector_store: QdrantVectorStore,
        *,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._session_factory = session_factory

    async def retrieve(
        self,
        query: str,
        top_k: int = 4,
        *,
        document_type: str | None = None,
        source: str | None = None,
    ) -> list[KnowledgeChunk]:
        """返回与查询最相关的知识片段；向量为空/失败时使用关键词兜底。"""
        self.last_mode = "vector"
        filters: dict[str, str] = {}
        if document_type:
            filters["document_type"] = document_type
        if source:
            filters["source"] = source
        try:
            vector = await self._embeddings.aembed_query(query)
            hits = await self._vector_store.search(vector, top_k, filters=filters)
            if hits:
                return [
                    KnowledgeChunk(
                        chunk_id=h["id"],
                        document_id=h["payload"].get("document_id", ""),
                        chunk_index=h["payload"].get("chunk_index", 0),
                        text=h["payload"].get("text", ""),
                        title=h["payload"].get("title", ""),
                        source=h["payload"].get("source", ""),
                        document_type=h["payload"].get("document_type", ""),
                        score=h["score"],
                    )
                    for h in hits
                ]
        except Exception:
            if self._session_factory is None:
                raise
        if self._session_factory is None:
            return []
        return await self._keyword_retrieve(
            query,
            top_k,
            document_type=document_type,
            source=source,
        )

    async def _keyword_retrieve(
        self,
        query: str,
        top_k: int,
        *,
        document_type: str | None,
        source: str | None,
    ) -> list[KnowledgeChunk]:
        """PostgreSQL 真实文档的字符/词重叠检索（embedding 不可用时的降级）。"""
        session_factory = self._session_factory
        if session_factory is None:
            return []
        async with session_factory() as session:
            documents = await KnowledgeDocumentRepository(session).list(limit=200)
        query_tokens = lexical_tokens(query)
        if not query_tokens:
            return []
        scored: list[tuple[float, KnowledgeDocument]] = []
        for document in documents:
            if document_type and document.document_type != document_type:
                continue
            if source and document.source != source:
                continue
            doc_tokens = lexical_tokens(f"{document.title} {document.content}")
            overlap = len(query_tokens & doc_tokens)
            if overlap:
                scored.append((overlap / len(query_tokens), document))
        scored.sort(key=lambda item: item[0], reverse=True)
        self.last_mode = "keyword_fallback"
        return [
            KnowledgeChunk(
                chunk_id=f"{document.document_id}-keyword",
                document_id=document.document_id,
                chunk_index=0,
                text=document.content[:2000],
                title=document.title,
                source=document.source,
                document_type=document.document_type,
                score=round(score, 4),
            )
            for score, document in scored[:top_k]
        ]
