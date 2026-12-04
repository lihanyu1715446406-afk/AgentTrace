"""PostgreSQL 中的活动版本是知识索引的可见性依据。"""

import hashlib
import json
import uuid


def index_version(
    content: str,
    title: str,
    source: str,
    document_type: str,
    chunk_size: int,
    chunk_overlap: int,
    embedding_identity: str = "",
) -> str:
    raw = json.dumps(
        [content, title, source, document_type, chunk_size, chunk_overlap, embedding_identity],
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def chunk_id(document_id: str, version: str, index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([document_id, version, index])))
