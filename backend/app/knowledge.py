from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import jieba  # type: ignore[import-untyped]
from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi  # type: ignore[import-untyped]


class KnowledgeError(RuntimeError):
    pass


class KnowledgeDocument(BaseModel):
    document_id: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=40)
    topics: list[str] = Field(min_length=1, max_length=12)
    source_url: str
    updated_at: date
    educational: bool
    content: str = Field(min_length=1, max_length=50_000)


class KnowledgeHit(BaseModel):
    document_id: str
    title: str
    excerpt: str
    source_url: str
    updated_at: date
    educational: bool = True
    score: float


class KnowledgeCitation(BaseModel):
    citation_id: str = Field(pattern=r"^K[1-9][0-9]*$")
    document_id: str
    title: str
    excerpt: str
    source_url: str
    updated_at: date
    educational: bool = True


class KnowledgeBase:
    def __init__(self, directory: Path, top_k: int, max_document_bytes: int) -> None:
        self._directory = directory
        self._top_k = top_k
        self._max_document_bytes = max_document_bytes
        self._documents: list[KnowledgeDocument] = []
        self._tokenized: list[list[str]] = []
        self._index: BM25Okapi | None = None

    @property
    def document_count(self) -> int:
        return len(self._documents)

    def initialize(self) -> None:
        if not self._directory.is_dir():
            raise KnowledgeError("knowledge directory does not exist")
        documents: list[KnowledgeDocument] = []
        seen_ids: set[str] = set()
        for path in sorted(self._directory.glob("*.md")):
            if path.stat().st_size > self._max_document_bytes:
                raise KnowledgeError(f"knowledge document is too large: {path.name}")
            document = _parse_document(path)
            if document.document_id in seen_ids:
                raise KnowledgeError(f"duplicate knowledge document ID: {document.document_id}")
            seen_ids.add(document.document_id)
            documents.append(document)
        if not documents:
            raise KnowledgeError("knowledge corpus is empty")
        self._documents = documents
        self._tokenized = [_tokenize(_searchable_text(document)) for document in documents]
        self._index = BM25Okapi(self._tokenized)

    def search(self, query: str) -> list[KnowledgeHit]:
        normalized_query = query.strip()
        if not normalized_query or len(normalized_query) > 200:
            raise ValueError("knowledge query must contain 1 to 200 characters")
        if self._index is None:
            raise KnowledgeError("knowledge index is not initialized")
        query_tokens = _tokenize(normalized_query)
        if not query_tokens:
            return []
        scores = list(self._index.get_scores(query_tokens))
        lowered_query = normalized_query.casefold()
        for index, document in enumerate(self._documents):
            metadata_terms = [document.title, document.city, *document.topics]
            scores[index] += sum(1.0 for term in metadata_terms if term.casefold() in lowered_query)
        ranked = sorted(
            enumerate(scores),
            key=lambda item: (-float(item[1]), self._documents[item[0]].document_id),
        )
        hits: list[KnowledgeHit] = []
        for index, score in ranked:
            if float(score) <= 0:
                continue
            document = self._documents[index]
            hits.append(
                KnowledgeHit(
                    document_id=document.document_id,
                    title=document.title,
                    excerpt=_excerpt(document.content),
                    source_url=document.source_url,
                    updated_at=document.updated_at,
                    educational=document.educational,
                    score=round(float(score), 4),
                )
            )
            if len(hits) >= self._top_k:
                break
        return hits


class KnowledgeSearchTool:
    name = "search_travel_knowledge"
    description = "Search bundled educational travel guidance and return source metadata."
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
        },
        "required": ["query"],
        "additionalProperties": False,
    }

    def __init__(self, knowledge: KnowledgeBase) -> None:
        self._knowledge = knowledge

    async def invoke(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = arguments.get("query")
        if not isinstance(query, str):
            raise ValueError("knowledge query must be a string")
        hits = self._knowledge.search(query)
        return {
            "query": query.strip(),
            "hits": [hit.model_dump(mode="json") for hit in hits],
            "educational_notice": "教学示例资料，请以来源网站的最新公告为准。",
        }


def _parse_document(path: Path) -> KnowledgeDocument:
    text = path.read_text(encoding="utf-8")
    match = re.fullmatch(r"---\s*\n(.*?)\n---\s*\n(.*)", text, re.DOTALL)
    if not match:
        raise KnowledgeError(f"invalid knowledge document header: {path.name}")
    metadata: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, separator, value = line.partition(":")
        if not separator or not key.strip() or not value.strip():
            raise KnowledgeError(f"invalid knowledge metadata: {path.name}")
        metadata[key.strip()] = value.strip()
    required = {
        "id",
        "title",
        "city",
        "topics",
        "source_url",
        "updated_at",
        "educational",
    }
    if missing := required - metadata.keys():
        raise KnowledgeError(f"missing knowledge metadata in {path.name}: {sorted(missing)}")
    source = urlparse(metadata["source_url"])
    if source.scheme not in {"http", "https"} or not source.netloc:
        raise KnowledgeError(f"invalid source URL in {path.name}")
    if metadata["educational"].casefold() != "true":
        raise KnowledgeError(f"knowledge document must be educational: {path.name}")
    try:
        return KnowledgeDocument(
            document_id=metadata["id"],
            title=metadata["title"],
            city=metadata["city"],
            topics=[item.strip() for item in metadata["topics"].split(",") if item.strip()],
            source_url=metadata["source_url"],
            updated_at=date.fromisoformat(metadata["updated_at"]),
            educational=True,
            content=match.group(2).strip(),
        )
    except ValueError as exc:
        raise KnowledgeError(f"invalid knowledge document: {path.name}") from exc


def _tokenize(text: str) -> list[str]:
    return [
        token.casefold()
        for token in jieba.lcut(text)
        if token.strip() and not re.fullmatch(r"\W+", token)
    ]


def _searchable_text(document: KnowledgeDocument) -> str:
    return " ".join([document.title, document.city, *document.topics, document.content])


def _excerpt(content: str, limit: int = 240) -> str:
    normalized = re.sub(r"\s+", " ", content).strip()
    return normalized if len(normalized) <= limit else f"{normalized[:limit]}…"
