"""L2 集成 · IT-10：真实 RAG 检索（chroma 索引 + 本地 ONNX embedding）

验证研究阶段的核心数据通路：真实 test_framework 源码索引可检索出相关框架上下文。
口径说明：索引按 chunk 分块，返回块不一定含查询词本身（实测 "CRUDBaseTest" 类名
被切到相邻块），因此断言落在"检索通路可用 + 命中源相关"，不做字符串包含断言。
前置：chroma volume 已建索引（容器内 EMBEDDING_PROVIDER=local）。
"""
from __future__ import annotations

import pytest

from app.core import rag


@pytest.fixture(scope="module")
def rag_available():
    try:
        docs = rag.search("CRUDBaseTest", k=1)
    except Exception as e:
        pytest.skip(f"RAG 索引不可用（需预建 chroma 索引）：{type(e).__name__}: {e}")
    return True


def test_it10_search_returns_hits_with_metadata(rag_available):
    docs = rag.search("CRUDBaseTest 基类 用法", k=4)
    assert docs, "helper 类查询必须有命中"
    for d in docs:
        assert d.metadata.get("source"), "命中必须带 source 元数据"
        assert d.metadata.get("kind"), "命中必须带 kind 元数据"


def test_it10_helper_query_hits_framework_source(rag_available):
    """helper/基类查询必须命中框架源码或 helper 文件（而非只有文档）。"""
    docs = rag.search("CRUDBaseTest 基类 用法", k=6)
    sources = [d.metadata.get("source", "") for d in docs]
    relevant = [s for s in sources if s.startswith(("tests/api/bin/", "src/firewall/resources/"))]
    assert relevant, f"应命中框架源码/helper，实际={sources}"


def test_it10_yaml_example_query_hits_yaml_cases(rag_available):
    docs = rag.search("load_cases YAML 用例 示例", k=4)
    sources = [d.metadata.get("source", "") for d in docs]
    assert any("yaml" in s for s in sources), f"YAML 样例查询应命中 YAML 用例：{sources}"


def test_it10_k_and_filters_respected(rag_available):
    """k 上限与 module/layer 过滤参数必须被接受且不报错。"""
    docs = rag.search("fixture conftest", k=2, layer="fixture")
    assert len(docs) <= 2
