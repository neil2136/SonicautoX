"""L1 单元 · UT-11 / UT-12：Agent 静态纪律常量（suite_agent.py:32-71）

这两个是“确定性约束”的守卫：Prompt 步数预算写死、各阶段 reasoning_effort 收敛为 low。
一旦有人改回 max / 去掉步数预算，用例应立刻失败。
"""
from __future__ import annotations

import pytest

from app.core import suite_agent


# ── UT-11 RESEARCH_PROMPT 已注入 MAX_RESEARCH_STEPS ─────────────────────
def test_ut11_research_prompt_contains_step_budget():
    assert suite_agent.MAX_RESEARCH_STEPS == 6
    # 模块 import 时已用 `% MAX_RESEARCH_STEPS` 插值，可直接断言最终文本
    assert f"总共不超过 {suite_agent.MAX_RESEARCH_STEPS} 次" in suite_agent.RESEARCH_PROMPT


def test_ut11_research_prompt_enumerates_required_tools():
    prompt = suite_agent.RESEARCH_PROMPT
    for tool in ("search_endpoints", "search_framework_knowledge",
                 "load_generation_rules", "get_framework_status"):
        assert tool in prompt, f"研究 Prompt 应枚举必调工具 {tool}"


# ── UT-12 各阶段 reasoning_effort 均为 low（性能与成本的守卫） ─────────────
@pytest.mark.parametrize("const", ["EFFORT_CLASSIFY", "EFFORT_RESEARCH",
                                   "EFFORT_GENERATE", "EFFORT_REPAIR"])
def test_ut12_stage_effort_is_low(const):
    assert getattr(suite_agent, const) == "low", (
        f"{const} 回退到 high/max 会让链路耗时回到 162s，必须显式审批"
    )


def test_ut12_stage_timeouts_present():
    """四层超时治理常量必须存在（防回退成“无限等”）。"""
    assert suite_agent.RESEARCH_CHUNK_TIMEOUT_S == 60
    assert suite_agent.GENERATE_TIMEOUT_S == 300
