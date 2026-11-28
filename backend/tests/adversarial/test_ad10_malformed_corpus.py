"""L5 对抗 · AD-10 / §9.3 畸形模型输出回归语料（corpus）

把线上/评测中出现过的坏输出固化成固定夹具，要求：**任何畸形输出都只报错、不抛未处理异常。**
这是“畸形 corpus 回归”的落地点：线上每出现一个新的坏输出，就往 CORPUS 里加一条。
"""
from __future__ import annotations

import json

import pytest

from app.core.mcp_tools import validate_files

WRAPPER_OK = "import pytest\n\ndef test_x(case):\n    assert case\n"
MANIFEST_OK = json.dumps({"module": "interfaces", "framework": True,
                          "test_file": "t.py"})

# (语料 ID, 文件名, 内容, 说明)
CORPUS = [
    ("CASE-STR", "cases.yaml", "TC-01: 'just a string'\n", "case 为字符串"),
    ("CASE-LIST", "cases.yaml", "TC-01:\n  - a\n  - b\n", "case 为列表"),
    ("CASE-INT", "cases.yaml", "TC-01: 42\n", "case 为标量"),
    ("WRAPPED", "cases.yaml",
     "module: interfaces\nfeature: zone\ncases: []\n",
     "低 effort 模型的 {module,feature,cases} 包装结构"),
    ("TOPLEVEL-LIST", "cases.yaml", "- a\n- b\n", "顶层是 list"),
    ("YAML-BROKEN", "cases.yaml", "TC-01: [1, 2\n", "YAML 未闭合/缩进损坏"),
    ("MISSING-FIELD", "cases.yaml", "TC-01:\n  id: TC-01\n  method: GET\n", "缺必填字段"),
    ("ID-MISMATCH", "cases.yaml",
     "TC-01:\n  id: TC-99\n  title: t\n  steps: [s]\n  result: r\n  marks: [api]\n"
     "  method: GET\n  endpoint: /x\n  expected_status: 200\n", "key 与 id 不一致"),
    ("PY-INDENT", "t.py", "def broken():\npass\n", "Python 缺缩进"),
    ("MANIFEST-MISSING-KEY", "manifest.json", json.dumps({"framework": True}), "manifest 缺键"),
    ("MANIFEST-TRUNCATED", "manifest.json", '{"module": "interfaces"', "manifest JSON 截断"),
]


@pytest.mark.parametrize("cid,name,content,desc", CORPUS, ids=[c[0] for c in CORPUS])
def test_ad10_malformed_corpus_never_raises(cid, name, content, desc):
    """任何畸形输出都不得抛未处理异常，且必须判定为 invalid。"""
    files = [{"name": name, "language": "yaml", "content": content}]
    if name != "t.py":
        files.append({"name": "t.py", "language": "python", "content": WRAPPER_OK})
    if name != "manifest.json":
        files.append({"name": "manifest.json", "language": "json", "content": MANIFEST_OK})

    try:
        result = validate_files(files)
    except Exception as e:  # noqa: BLE001 - 正是要拦截的“崩溃”
        pytest.fail(f"[{cid}] {desc}：校验器崩溃 {type(e).__name__}: {e}")

    assert result["valid"] is False, f"[{cid}] {desc}：畸形输入被判为通过"
    assert result["errors"], f"[{cid}] {desc}：应给出可读错误"


def test_ad10_corpus_replay_is_deterministic():
    """同一畸形输入重复校验，结论必须一致（可回归、可重跑）。"""
    files = [{"name": "cases.yaml", "language": "yaml",
              "content": "TC-01: 'just a string'\n"}]
    a, b = validate_files(files), validate_files(files)
    assert a == b


@pytest.mark.parametrize("bad_container", [{"files": []}, "not-a-list", None],
                         ids=["dict-wrapper", "str", "none"])
def test_ad10_non_list_container_does_not_crash(bad_container):
    """G4 已修：顶层不是列表时返回结构化错误而非 AttributeError。"""
    result = validate_files(bad_container)
    assert result["valid"] is False
    assert any("must be a list" in e for e in result["errors"]), result["errors"]
