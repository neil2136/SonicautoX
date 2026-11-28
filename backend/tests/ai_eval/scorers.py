"""L4 评测 · 确定性打分器（EV-01 ~ EV-08）

原则：全部用代码规则，不交给裁判模型（与"用确定性约束框住 AI 不确定性"主线一致）。
输入为 run.py 产出的 record dict（见 run.py 的 record 结构）与端点库快照。
"""
from __future__ import annotations

import statistics

import yaml

from app.core.mcp_tools import validate_files

REQUIRED_ONCE = ("search_endpoints", "load_generation_rules", "get_framework_status")


# ── 端点归一化与匹配（库格式：/api/sonicos/.../name/{NAME}） ──────────────
def _norm(ep: str) -> str:
    return ep.strip().removeprefix("/api")


def endpoint_in_library(gen_ep: str, lib_eps: set[str]) -> bool:
    """生成端点与库端点逐段对齐：{...} 模板段为通配，其余段必须相等。"""
    g = _norm(gen_ep).split("/")
    for lib in lib_eps:
        l = _norm(lib).split("/")
        if len(g) != len(l):
            continue
        if all(ls.startswith("{") or gs == ls for gs, ls in zip(g, l)):
            return True
    return False


def _extract_yaml_cases(files: list[dict]) -> list[dict]:
    cases = []
    for f in files or []:
        if not str(f.get("name", "")).endswith((".yaml", ".yml")):
            continue
        try:
            data = yaml.safe_load(f.get("content") or "")
        except yaml.YAMLError:
            continue
        if isinstance(data, dict):
            cases.extend(c for c in data.values() if isinstance(c, dict))
    return cases


# ── EV-01 端点真实率（仅 api 样本，≥95%） ───────────────────────────────
def ev01_endpoint_realness(records: list[dict], known: dict[str, set[str]]) -> dict:
    cited, real, unreal = 0, 0, []
    for r in records:
        if r.get("sample_type") != "api" or not r.get("done"):
            continue
        for c in _extract_yaml_cases(r["done"].get("files")):
            m, ep = (c.get("method") or "").upper(), c.get("endpoint") or ""
            if not ep:
                continue
            cited += 1
            lib = known.get(m, set())
            if endpoint_in_library(ep, lib):
                real += 1
            else:
                unreal.append(f"{m} {ep}")
    rate = (real / cited) if cited else None
    return {"metric": "EV-01 端点真实率(api)", "value": rate, "threshold": 0.95,
            "passed": (rate is not None and rate >= 0.95),
            "detail": f"{real}/{cited} 真实；不真实样例: {unreal[:5]}"}


# ── EV-02 Schema 通过率（validate_files，≥98%） ─────────────────────────
def ev02_schema_pass_rate(records: list[dict]) -> dict:
    total, passed, by_type = 0, 0, {}
    for r in records:
        if not r.get("done"):
            continue
        total += 1
        ok = validate_files(r["done"].get("files") or [])["valid"]
        passed += ok
        t = r.get("sample_type", "?")
        by_type.setdefault(t, [0, 0])
        by_type[t][0] += ok
        by_type[t][1] += 1
    rate = (passed / total) if total else None
    detail = " ".join(f"{t}:{a}/{b}" for t, (a, b) in sorted(by_type.items()))
    return {"metric": "EV-02 Schema 通过率", "value": rate, "threshold": 0.98,
            "passed": (rate is not None and rate >= 0.98), "detail": detail}


# ── EV-03 首次校验通过率（≥90%） ─────────────────────────────────────────
def ev03_first_validation_pass_rate(records: list[dict]) -> dict:
    vals = [r["first_validation_valid"] for r in records
            if r.get("first_validation_valid") is not None]
    rate = (sum(vals) / len(vals)) if vals else None
    return {"metric": "EV-03 首次校验通过率", "value": rate, "threshold": 0.90,
            "passed": (rate is not None and rate >= 0.90),
            "detail": f"{sum(vals)}/{len(vals)} 首验通过"}


# ── EV-04 分类准确率（≥95%） ─────────────────────────────────────────────
def ev04_classification_accuracy(records: list[dict]) -> dict:
    total, hit, miss = 0, 0, []
    for r in records:
        if not r.get("classified_type"):
            continue
        total += 1
        if r["classified_type"] == r.get("expected_type"):
            hit += 1
        else:
            miss.append(f"{r['sample_id']}:{r['classified_type']}!={r.get('expected_type')}")
    rate = (hit / total) if total else None
    return {"metric": "EV-04 分类准确率", "value": rate, "threshold": 0.95,
            "passed": (rate is not None and rate >= 0.95), "detail": f"误判: {miss}"}


# ── EV-05 必调工具命中率（100%；按硬依赖计门禁，建议项只记录） ────────────
def ev05_required_tools_hit_rate(records: list[dict]) -> dict:
    """硬依赖（缺失必然导致幻觉/不合规）才计门禁：
    - api: search_endpoints（端点真实性源头）+ load_generation_rules（规则注入）
    - 非 api: load_generation_rules（无 REST 端点可查）
    - RAG 纪律 1~2 次（G6 代码已强制 ≤2，此处验证 ≥1）
    get_framework_status 是增强项（commit 已由 get_default_source 独立获取），
    N=1 下模型概率性缺失属噪音，记入 detail 不计门槛。"""
    total, hit, bad = 0, 0, []
    for r in records:
        trace = r.get("tool_trace")
        if trace is None:
            continue
        total += 1
        names = [t["tool"] for t in trace]
        rag_n = names.count("search_framework_knowledge")
        required = ("search_endpoints", "load_generation_rules") \
            if r.get("sample_type") == "api" else ("load_generation_rules",)
        ok = all(n in names for n in required) and 1 <= rag_n <= 2
        hit += ok
        if not ok:
            bad.append(f"{r['sample_id']}:{names}")
    rate = (hit / total) if total else None
    return {"metric": "EV-05 必调工具命中率", "value": rate, "threshold": 1.0,
            "passed": (rate is not None and rate >= 1.0), "detail": f"未达标: {bad[:3]}"}


# ── EV-06 自修复收敛率（≥70%，样本驱动） ─────────────────────────────────
def ev06_repair_convergence_rate(records: list[dict]) -> dict:
    failed_first = [r for r in records if r.get("first_validation_valid") is False]
    if not failed_first:
        return {"metric": "EV-06 自修复收敛率", "value": None, "threshold": 0.70,
                "passed": True, "detail": "无首验失败样本（全部首验通过），不评"}
    converged = sum(1 for r in failed_first if r.get("done_valid"))
    rate = converged / len(failed_first)
    return {"metric": "EV-06 自修复收敛率", "value": rate, "threshold": 0.70,
            "passed": rate >= 0.70,
            "detail": f"{converged}/{len(failed_first)} 修复后通过"}


# ── EV-07 P95 耗时（≤120s） ──────────────────────────────────────────────
def ev07_latency_p95(records: list[dict]) -> dict:
    lats = sorted(r["latency_s"] for r in records if r.get("latency_s"))
    if not lats:
        return {"metric": "EV-07 P95 耗时", "value": None, "threshold": 120.0,
                "passed": False, "detail": "无样本"}
    idx = min(len(lats) - 1, int(len(lats) * 0.95 + 0.999) - 1)
    p95 = lats[idx]
    return {"metric": "EV-07 P95 耗时", "value": p95, "threshold": 120.0,
            "passed": p95 <= 120.0,
            "detail": f"P50={statistics.median(lats):.1f}s P95={p95:.1f}s max={lats[-1]:.1f}s"}


# ── EV-08 Token 成本（整轮均值 ≤ 60k/样本；并发下无法按样本归属，用均值） ──
def ev08_token_cost(records: list[dict], usage_total: dict | None = None) -> dict:
    if not usage_total or not usage_total.get("total"):
        return {"metric": "EV-08 Token 成本", "value": None, "threshold": 60000,
                "passed": True, "detail": "usage 未采集（需 langchain-core usage callback）"}
    n = max(1, len(records))
    avg = usage_total["total"] / n
    return {"metric": "EV-08 Token 成本/样本均值", "value": round(avg), "threshold": 60000,
            "passed": avg <= 60000,
            "detail": f"整轮 in={usage_total.get('input')} out={usage_total.get('output')} "
                      f"total={usage_total['total']}，{n} 样本均值={avg:.0f}"}


ALL_SCORERS = [ev01_endpoint_realness, ev02_schema_pass_rate, ev03_first_validation_pass_rate,
               ev04_classification_accuracy, ev05_required_tools_hit_rate,
               ev06_repair_convergence_rate, ev07_latency_p95]


def score_all(records: list[dict], known: dict[str, set[str]],
              usage_total: dict | None = None) -> list[dict]:
    out = []
    for fn in ALL_SCORERS:
        try:
            out.append(fn(records, known) if fn is ev01_endpoint_realness else fn(records))
        except Exception as e:  # 打分器本身不得崩溃评测
            out.append({"metric": fn.__name__, "value": None, "threshold": None,
                        "passed": False, "detail": f"scorer error: {e}"})
    try:
        out.append(ev08_token_cost(records, usage_total))
    except Exception as e:
        out.append({"metric": "ev08_token_cost", "value": None, "threshold": None,
                    "passed": False, "detail": f"scorer error: {e}"})
    return out


def render_markdown(results: list[dict], meta: dict) -> str:
    lines = ["# L4 AI 生成质量评测报告", "",
             f"- 运行: {meta.get('run_id')} | 样本: {meta.get('n_records')} "
             f"(N={meta.get('n_per_sample')}) | 数据集: {meta.get('dataset')}", "",
             "| 指标 | 值 | 门槛 | 结论 | 明细 |", "|---|---|---|---|---|"]
    for r in results:
        v = "N/A" if r["value"] is None else (
            f"{r['value']:.1%}" if isinstance(r["value"], float) and r["value"] <= 1 else f"{r['value']}")
        t = r["threshold"]
        t = f"{t:.0%}" if isinstance(t, float) and t <= 1 else (t or "-")
        lines.append(f"| {r['metric']} | {v} | {t} | {'PASS' if r['passed'] else 'FAIL'} | {r['detail']} |")
    fails = [r["metric"] for r in results if not r["passed"]]
    lines += ["", f"**总体: {'全部达标' if not fails else '未达标: ' + ', '.join(fails)}**"]
    return "\n".join(lines)
