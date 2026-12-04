"""知识文档仓库（入库写入 + 查询）。"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import or_, select

from ..models import KnowledgeDocument
from .base import BaseRepository


class KnowledgeDocumentRepository(BaseRepository):
    """知识文档的数据访问：支持写入（入库）与查询。"""

    async def add(self, document: KnowledgeDocument) -> KnowledgeDocument:
        self.session.add(document)
        await self.session.flush()
        return document

    async def get_by_document_id(self, document_id: str) -> KnowledgeDocument | None:
        result = await self.session.execute(
            select(KnowledgeDocument).where(KnowledgeDocument.document_id == document_id)
        )
        return result.scalar_one_or_none()

    async def list(self, limit: int = 50, offset: int = 0) -> list[KnowledgeDocument]:
        result = await self.session.execute(
            select(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def candidates(
        self, tokens: set[str], *, document_type: str | None = None, source: str | None = None
    ) -> AsyncIterator[KnowledgeDocument]:
        if not tokens:
            return
        stmt = select(KnowledgeDocument).where(
            or_(
                *[
                    KnowledgeDocument.content.icontains(token, autoescape=True)
                    | KnowledgeDocument.title.icontains(token, autoescape=True)
                    for token in sorted(tokens)[:64]
                ]
            )
        )
        if document_type:
            stmt = stmt.where(KnowledgeDocument.document_type == document_type)
        if source:
            stmt = stmt.where(KnowledgeDocument.source == source)
        stream = await self.session.stream_scalars(stmt.execution_options(yield_per=50))
        async for document in stream:
            yield document
