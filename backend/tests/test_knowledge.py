from pathlib import Path

import pytest

from app.knowledge import KnowledgeBase, KnowledgeError, KnowledgeSearchTool


def project_knowledge() -> Path:
    return Path(__file__).resolve().parents[1] / "knowledge"


def test_chinese_bm25_search_ranks_destination_and_limits_results() -> None:
    knowledge = KnowledgeBase(project_knowledge(), top_k=2, max_document_bytes=65_536)
    knowledge.initialize()
    hits = knowledge.search("杭州西湖雨天步行建议")
    assert len(hits) <= 2
    assert hits[0].document_id == "hangzhou-west-lake"
    assert hits[0].source_url.startswith("https://")
    assert hits[0].educational is True
    assert len(hits[0].excerpt) <= 241


def test_knowledge_search_returns_no_irrelevant_match() -> None:
    knowledge = KnowledgeBase(project_knowledge(), top_k=3, max_document_bytes=65_536)
    knowledge.initialize()
    assert knowledge.search("量子芯片制造工艺") == []


async def test_knowledge_tool_returns_sanitized_metadata() -> None:
    knowledge = KnowledgeBase(project_knowledge(), top_k=3, max_document_bytes=65_536)
    knowledge.initialize()
    result = await KnowledgeSearchTool(knowledge).invoke({"query": "上海外滩公共交通"})
    assert result["hits"][0]["document_id"] == "shanghai-city-walk"
    serialized = str(result)
    assert str(project_knowledge()) not in serialized
    assert "完整原始文档" not in serialized


def test_knowledge_rejects_invalid_queries() -> None:
    knowledge = KnowledgeBase(project_knowledge(), top_k=3, max_document_bytes=65_536)
    knowledge.initialize()
    with pytest.raises(ValueError):
        knowledge.search("")
    with pytest.raises(ValueError):
        knowledge.search("x" * 201)


def test_knowledge_fails_closed_for_malformed_document(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_text("# missing metadata", encoding="utf-8")
    knowledge = KnowledgeBase(tmp_path, top_k=3, max_document_bytes=65_536)
    with pytest.raises(KnowledgeError, match="header"):
        knowledge.initialize()


def test_knowledge_fails_closed_for_duplicate_ids(tmp_path: Path) -> None:
    source = (project_knowledge() / "hangzhou-west-lake.md").read_text(encoding="utf-8")
    (tmp_path / "a.md").write_text(source, encoding="utf-8")
    (tmp_path / "b.md").write_text(source, encoding="utf-8")
    knowledge = KnowledgeBase(tmp_path, top_k=3, max_document_bytes=65_536)
    with pytest.raises(KnowledgeError, match="duplicate"):
        knowledge.initialize()
