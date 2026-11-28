"""Framework source abstraction — the authoritative test_framework code base.

Phase 1 ships LocalFrameworkSource (points at the docker-mounted read-only
test_framework tree). GitlabFrameworkSource is provided as ready-to-enable
pseudocode for when a GitLab mirror becomes available.

All sources expose the same shape:
    checkout() -> {"path": str, "commit": str, "version": str, "files": int}
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol


FRAMEWORK_ROOT = Path(os.getenv("TEST_FRAMEWORK_PATH", "/source_code/test_framework"))

# Paths that must NOT enter the RAG index (reports, caches, secrets, binaries).
INDEX_EXCLUDE_DIRS = {"reports", "__pycache__", ".pytest_cache", ".git", "node_modules"}
INDEX_EXCLUDE_FILES = {".env", ".env.example"}
INDEX_EXCLUDE_SUFFIXES = {".pptx", ".pyc", ".pyo", ".so", ".pyd", ".zip", ".tar", ".gz"}
INDEX_INCLUDE_SUFFIXES = {".py", ".yaml", ".yml", ".json", ".md", ".txt", ".ini", ".sh"}


@dataclass
class FrameworkSnapshot:
    path: str
    commit: str          # git hash if available, else content fingerprint
    version: str         # human readable label
    file_count: int


class FrameworkSource(Protocol):
    def checkout(self) -> FrameworkSnapshot: ...


class LocalFrameworkSource:
    """Phase-1 source: the locally mounted test_framework tree.

    commit is derived from a content hash of all indexable files so the
    RAG layer can detect "the framework changed → rebuild index" even
    without a real git history.
    """

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else FRAMEWORK_ROOT

    def checkout(self) -> FrameworkSnapshot:
        if not self.root.exists():
            raise FileNotFoundError(f"test_framework not found at {self.root}")
        files = list(self._iter_indexable_files())
        commit = self._content_fingerprint(files)
        return FrameworkSnapshot(
            path=str(self.root),
            commit=commit,
            version=f"local:{commit[:10]}",
            file_count=len(files),
        )

    # ── helpers ────────────────────────────────────────────────────
    def _iter_indexable_files(self) -> Iterable[Path]:
        for p in self.root.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(self.root)
            if any(part in INDEX_EXCLUDE_DIRS for part in rel.parts):
                continue
            if p.name in INDEX_EXCLUDE_FILES:
                continue
            if p.suffix.lower() in INDEX_EXCLUDE_SUFFIXES:
                continue
            if p.suffix.lower() not in INDEX_INCLUDE_SUFFIXES:
                continue
            yield p

    @staticmethod
    def _content_fingerprint(files: list[Path]) -> str:
        h = hashlib.sha256()
        for f in sorted(files):
            h.update(str(f).encode())
            try:
                h.update(f.read_bytes())
            except OSError:
                pass
        return h.hexdigest()


class GitlabFrameworkSource:
    """FUTURE — pull test_framework from GitLab on demand.

    Pseudocode; enable when a GitLab mirror is available. Requires
    TF_REPO_URL and (optionally) TF_REPO_TOKEN env vars.
    """

    def __init__(self, repo_url: str | None = None, mirror_path: str | None = None):
        self.repo_url = repo_url or os.getenv("TF_REPO_URL", "")
        self.mirror = Path(mirror_path or os.getenv("TF_MIRROR_PATH", "/data/repos/test_framework"))

    def checkout(self) -> FrameworkSnapshot:
        # ── enable when GitLab is ready ──────────────────────────────
        # from git import Repo
        # if not (self.mirror / ".git").exists():
        #     Repo.clone_from(self.repo_url, self.mirror)
        # else:
        #     Repo(self.mirror).remote("origin").pull()
        # commit = Repo(self.mirror).head.commit.hexsha
        # files = [f for f in self.mirror.rglob("*") if ...indexable...]
        # return FrameworkSnapshot(path=str(self.mirror), commit=commit,
        #                          version=f"gitlab:{commit[:10]}", file_count=len(files))
        raise NotImplementedError(
            "GitlabFrameworkSource is not enabled. Set TF_REPO_URL and "
            "uncomment the implementation once a GitLab mirror is available."
        )


def get_default_source() -> FrameworkSource:
    """Pick the active framework source.

    Phase 1: always local. When TF_REPO_URL is set, prefer GitLab.
    """
    if os.getenv("TF_REPO_URL"):
        return GitlabFrameworkSource()
    return LocalFrameworkSource()
