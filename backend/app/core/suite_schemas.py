"""Structured output schemas for the suite-generation agent (Phase 2).

The agent's final deliverable is a typed object (not free markdown), which
replaces the old regex-based `_extract_all_files` / manifest-fix pipeline.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

TestType = Literal["api", "cli", "ui", "functional"]


class GeneratedFile(BaseModel):
    """One file produced for the test suite."""
    name: str = Field(description="Repo-relative path, e.g. tests/api/interfaces/test_x.py")
    language: Literal["yaml", "python", "json"] = Field(description="File language/kind")
    content: str = Field(description="Full, runnable file content; no placeholders")


class SuiteManifest(BaseModel):
    """Suite manifest consumed by the sync/run pipeline."""
    module: str = Field(description="SonicOS module, e.g. interfaces / zones / cli")
    framework: bool = Field(default=True, description="Built on top of test_framework")
    test_file: str = Field(description="Path of the pytest entry file")
    yaml_file: Optional[str] = Field(default=None, description="Path of YAML cases (API mode)")


class AgentSuiteOutput(BaseModel):
    """Agent's final structured deliverable."""
    summary: str = Field(description="One Chinese sentence summarizing the suite")
    test_type: TestType
    module: str = Field(description="Resolved target module")
    files: list[GeneratedFile] = Field(description="YAML cases + Python wrapper + manifest.json")
    manifest: SuiteManifest

    def to_file_dicts(self) -> list[dict]:
        return [f.model_dump() for f in self.files]


class ResearchBrief(BaseModel):
    """Output of the research agent - gathered, non-generated context."""
    test_type: TestType
    module: str = Field(description="Resolved module inferred from the requirement")
    endpoints_used: list[str] = Field(default_factory=list)
    framework_notes: str = Field(default="", description="Key framework API/fixture facts gathered")
    rules_applied: list[str] = Field(default_factory=list)
    ready_to_generate: bool = Field(
        description="False if the requirement is too vague; caller then asks clarifying Qs"
    )
    clarifying_question: Optional[str] = Field(
        default=None, description="If not ready, the single most important question to ask"
    )
