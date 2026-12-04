"""向量与分块词面检索，RRF 融合；PG 活动版本屏蔽未发布和过期向量。"""

from __future__ import annotations

from contextvars import ContextVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.config import get_settings
from ..core.text import lexical_tokens
from ..repositories import KnowledgeDocumentRepository
from ..schemas.rag import KnowledgeChunk
from .chunking import split_text
from .embedding import EmbeddingProvider
from .vector_store import QdrantVectorStore
from .versioning import chunk_id


class KnowledgeRetriever:
    def __init__(
        self,
        embeddings: EmbeddingProvider | None,
        vector_store: QdrantVectorStore | None,
        *,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._session_factory = session_factory
        self._mode: ContextVar[str] = ContextVar(f"retrieval_mode_{id(self)}", default="vector")

    @property
    def last_mode(self) -> str:
        return self._mode.get()

    async def retrieve(
        self,
        query: str,
        top_k: int = 4,
        *,
        document_type: str | None = None,
        source: str | None = None,
    ) -> list[KnowledgeChunk]:
        if not 1 <= top_k <= 20:
            raise ValueError("top_k 必须在 1 到 20 之间")
        if not query.strip():
            self._mode.set("no_evidence")
            return []
        vectors: list[KnowledgeChunk] = []
        filters = {k: v for k, v in {"document_type": document_type, "source": source}.items() if v}
        if self._embeddings is not None and self._vector_store is not None:
            try:
                vector = await self._embeddings.aembed_query(query)
                hits = await self._vector_store.search(vector, min(top_k * 4, 80), filters=filters)
                vectors = await self._active_hits(hits)
            except Exception:
                if self._session_factory is None:
                    raise
        keywords = await self._keyword_retrieve(
            query, top_k * 4, document_type=document_type, source=source
        )
        if vectors and keywords:
            self._mode.set("hybrid_rrf")
            scores: dict[str, float] = {}
            chunks: dict[str, KnowledgeChunk] = {}
            for ranking in (vectors, keywords):
                for rank, hit in enumerate(ranking, 1):
                    scores[hit.chunk_id] = scores.get(hit.chunk_id, 0) + 1 / (60 + rank)
                    chunks.setdefault(hit.chunk_id, hit)
            return [
                chunks[key].model_copy(update={"score": scores[key]})
                for key in sorted(scores, key=lambda key: (-scores[key], key))[:top_k]
            ]
        self._mode.set("vector" if vectors else "keyword_fallback" if keywords else "no_evidence")
        return (vectors or keywords)[:top_k]

    async def _active_hits(self, hits: list[dict]) -> list[KnowledgeChunk]:
        eligible = [h for h in hits if h["score"] >= get_settings().rag_min_vector_score]
        if self._session_factory is not None:
            async with self._session_factory() as session:
                repo = KnowledgeDocumentRepository(session)
                active = {}
                for hit in eligible:
                    doc_id = hit["payload"].get("document_id", "")
                    if doc_id not in active:
                        active[doc_id] = await repo.get_by_document_id(doc_id)
                eligible = [
                    h
                    for h in eligible
                    if (doc := active[h["payload"].get("document_id", "")]) is not None
                    and h["payload"].get("index_version")
                    == (doc.metadata_ or {}).get("_index_version")
                ]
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
            for h in eligible
        ]

    async def _keyword_retrieve(
        self, query: str, top_k: int, *, document_type: str | None, source: str | None
    ) -> list[KnowledgeChunk]:
        tokens = lexical_tokens(query)
        if self._session_factory is None or not tokens:
            return []
        best: list[KnowledgeChunk] = []
        async with self._session_factory() as session:
            async for doc in KnowledgeDocumentRepository(session).candidates(
                tokens, document_type=document_type, source=source
            ):
                meta = doc.metadata_ or {}
                chunks = split_text(
                    doc.content, meta.get("_chunk_size", 500), meta.get("_chunk_overlap", 50)
                )
                for index, text in enumerate(chunks):
                    score = len(tokens & lexical_tokens(f"{doc.title} {text}")) / len(tokens)
                    if score < get_settings().rag_min_lexical_score or score == 0:
                        continue
                    best.append(
                        KnowledgeChunk(
                            chunk_id=chunk_id(
                                doc.document_id, meta.get("_index_version", "keyword"), index
                            ),
                            document_id=doc.document_id,
                            chunk_index=index,
                            text=text,
                            title=doc.title,
                            source=doc.source,
                            document_type=doc.document_type,
                            score=score,
                        )
                    )
                best.sort(key=lambda hit: (-hit.score, hit.chunk_id))
                del best[top_k:]
        return best
