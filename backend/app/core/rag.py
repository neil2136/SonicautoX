"""RAG index over the test_framework source tree.

Builds a Chroma vector store from indexable framework files, tagged with
metadata (module, layer, kind). The retriever filters by metadata so an
"interfaces API" request only pulls relevant resource/helper/fixture code.

The index is bound to a framework commit fingerprint; rebuild is cheap-ish
because embeddings are remote (Zhipu embedding-3), so we only rebuild when
the fingerprint changes (or on explicit /automation/framework/rebuild).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader, PythonLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.llm import get_embeddings
from app.core.framework_source import (
    FRAMEWORK_ROOT,
    INDEX_INCLUDE_SUFFIXES,
    INDEX_EXCLUDE_DIRS,
    INDEX_EXCLUDE_FILES,
    INDEX_EXCLUDE_SUFFIXES,
)

CHROMA_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", "/data/chroma"))
COLLECTION = "test_framework"

# module detection from path: tests/api/<module>/... or src/firewall/resources/<module>.py
_MODULE_HINTS = {
    "interfaces", "access_rules", "address_objects", "address_groups",
    "zones", "nat_policies", "services", "dhcp", "routing", "vpn",
    "dns", "system", "users",
}


# ── public API ────────────────────────────────────────────────────────

def build_index(framework_path: str | Path = FRAMEWORK_ROOT,
                force: bool = False) -> dict:
    """(Re)build the Chroma index. Returns summary stats.

    force=True drops and rebuilds regardless of prior index.
    """
    root = Path(framework_path)
    docs = list(_load_documents(root))
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
    chunks = splitter.split_documents(docs)

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    if force:
        import shutil
        if (CHROMA_DIR / "chroma.sqlite3").exists():
            shutil.rmtree(CHROMA_DIR, ignore_errors=True)
            CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    Chroma.from_documents(
        documents=chunks,
        embedding=get_embeddings(),
        persist_directory=str(CHROMA_DIR),
        collection_name=COLLECTION,
    )
    return {"documents": len(docs), "chunks": len(chunks), "path": str(root)}


def get_retriever(k: int = 4):
    """Return a Chroma retriever over the test_framework index."""
    store = Chroma(
        persist_directory=str(CHROMA_DIR),
        embedding_function=get_embeddings(),
        collection_name=COLLECTION,
    )
    return store.as_retriever(search_kwargs={"k": k})


def search(query: str, k: int = 4, module: str | None = None,
           layer: str | None = None) -> list[Document]:
    """Retrieve framework snippets with optional metadata filters."""
    kwargs: dict = {"k": k}
    where = {}
    if module:
        where["module"] = module
    if layer:
        where["layer"] = layer
    if where:
        kwargs["filter"] = where
    store = Chroma(
        persist_directory=str(CHROMA_DIR),
        embedding_function=get_embeddings(),
        collection_name=COLLECTION,
    )
    return store.similarity_search(query, **kwargs)


# ── internals ──────────────────────────────────────────────────────────

def _iter_indexable_files(root: Path) -> Iterable[Path]:
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in INDEX_EXCLUDE_DIRS for part in rel.parts):
            continue
        if p.name in INDEX_EXCLUDE_FILES:
            continue
        if p.suffix.lower() in INDEX_EXCLUDE_SUFFIXES:
            continue
        if p.suffix.lower() not in INDEX_INCLUDE_SUFFIXES:
            continue
        yield p


def _load_documents(root: Path) -> Iterable[Document]:
    for f in _iter_indexable_files(root):
        try:
            loader = PythonLoader(str(f)) if f.suffix == ".py" else TextLoader(str(f), encoding="utf-8")
            docs = loader.load()
        except Exception:
            continue
        rel = f.relative_to(root)
        meta = _infer_metadata(rel)
        for d in docs:
            d.metadata.update(meta)
            d.metadata["source"] = str(rel)
            yield d


def _infer_metadata(rel: Path) -> dict:
    parts = rel.parts
    layer = "unknown"
    if parts and parts[0] == "src":
        layer = "source"
    elif parts and parts[0] == "tests" and len(parts) > 1:
        layer = parts[1]  # api / cli / functional / ui
    elif rel.name == "conftest.py":
        layer = "fixture"

    module = None
    for hint in _MODULE_HINTS:
        if hint in str(rel):
            module = hint
            break

    kind = "code"
    if rel.suffix in (".yaml", ".yml"):
        kind = "yaml_case" if "data" in parts else "config"
    elif rel.suffix == ".md":
        kind = "doc"
    elif "bin" in parts:
        kind = "helper"
    elif "conftest" in rel.name:
        kind = "fixture"

    return {"layer": layer, "module": module or "", "kind": kind}
