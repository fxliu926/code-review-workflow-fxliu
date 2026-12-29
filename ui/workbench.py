"""代码审查任务编排工作台：数据模型 + HTML 渲染。

与 `ui/graph.py` 的紧凑拓扑图不同，这里是产品级“工作视图”：

- 7 个阶段泳道、32 个任务卡，覆盖输入、实现、并行审查、质量闸门、修复、
  测试闭环与交付归档；每个子任务都能对应到真实 Agent / 工具 / 状态字段。
- 卡片状态与数字来自本次 Trace + 最终 State，不写死演示文案。
- 侧栏、顶部指标、回炉连线、节点详情全部同源。
- 画布支持缩放 / 平移 / 聚焦 / 全屏 / 节点详情，交互脚本在 `ui/workbench.js`。

布局是当前代码审查产品的领域视图；通用 YAML 拓扑仍由 `ui/graph.py` 自动推导。
"""
from __future__ import annotations

import html
import re
from collections import Counter, defaultdict
from pathlib import Path

from workflow.psp import DefectLog, count_loc

WORLD_W, WORLD_H = 900, 700

STAGES = {
    "intake": {"title": "需求接入", "no": "01", "x": 12, "y": 24, "w": 120, "h": 230},
    "implement": {"title": "实现与快照", "no": "02", "x": 142, "y": 24, "w": 156, "h": 230},
    "review": {"title": "并行审查", "no": "03", "x": 308, "y": 24, "w": 376, "h": 280},
    "gate": {"title": "质量闸门", "no": "04", "x": 694, "y": 24, "w": 194, "h": 240},
    "fix": {"title": "修复回炉", "no": "05", "x": 12, "y": 340, "w": 352, "h": 330},
    "test": {"title": "测试闭环", "no": "06", "x": 374, "y": 340, "w": 316, "h": 330},
    "delivery": {"title": "交付与归档", "no": "07", "x": 700, "y": 340, "w": 188, "h": 330},
}

# id: (stage, x, y, w, h, title, subtitle, kind, tag)
NODE_SPECS = [
    ("req-input", "intake", 22, 58, 100, 52, "需求说明", "Input · requirement", "data", "INPUT"),
    ("exec-config", "intake", 22, 120, 100, 52, "流程配置", "YAML · workflow.yaml", "config", "YAML"),
    ("run-context", "intake", 22, 182, 100, 52, "执行上下文", "Context · 模式与运行", "context", "MODE"),

    ("coder", "implement", 152, 58, 136, 64, "编码 Agent", "LLM · 从需求生成首版实现", "agent", "AGENT"),
    ("version-snapshot", "implement", 152, 132, 136, 50, "版本快照", "State · versions[]", "state", "STATE"),
    ("code-size", "implement", 152, 192, 136, 50, "规模统计", "Tool · AST 行数与函数", "tool", "TOOL"),

    ("inspector-static", "review", 320, 58, 172, 50, "语法解析", "Tool · CodeParser / AST", "tool", "TOOL"),
    ("inspector-runtime", "review", 320, 116, 172, 50, "运行探针", "Tool · 子进程实际执行", "tool", "TOOL"),
    ("tool-issues", "review", 320, 174, 172, 50, "事实问题合成", "Rule · parser / runner → issues", "rule", "RULE"),
    ("review-llm", "review", 320, 236, 172, 60, "审查 Agent", "LLM · 语义审查 + 工具事实", "agent", "AGENT"),

    ("lint-rules", "review", 502, 58, 172, 50, "规则引擎", "Local · 行宽 / TODO / 密钥 / AST", "rule", "LOCAL"),
    ("lint-main", "review", 502, 116, 172, 60, "规范检查", "Agent · 本地规则，不消耗 token", "agent", "AGENT"),
    ("review-parse", "review", 502, 188, 172, 50, "结构化解析", "Parser · JSON / 级别归一化", "rule", "RULE"),
    ("review-summary", "review", 502, 248, 172, 52, "审查结论", "State · review + passed", "state", "STATE"),

    ("merge-issues", "gate", 706, 58, 170, 58, "问题合并器", "Function · merge_issues", "merge", "MERGE"),
    ("quality-gate", "gate", 706, 126, 170, 58, "质量闸门", "Gate · 无 Critical / Major 才放行", "gate", "GATE"),
    ("defect-ledger", "gate", 706, 194, 170, 50, "缺陷台账", "PSP · defect_log 生命周期", "state", "PSP"),

    ("issue-inject", "fix", 22, 382, 161, 56, "问题单注入", "State · issues / test_failure", "state", "STATE"),
    ("fixer", "fix", 193, 382, 161, 62, "修复 Agent", "LLM · 带着问题列表改写", "agent", "AGENT"),
    ("version-writeback", "fix", 22, 462, 161, 52, "新版本写回", "State · code + versions[]", "state", "STATE"),
    ("round-budget", "fix", 193, 462, 161, 52, "轮次预算", "Schedule · 最多 3 轮", "rule", "SCHEDULE"),
    ("fix-history", "fix", 22, 590, 332, 52, "回炉记录", "Trace · 审查打回 / 测试失败", "state", "TRACE"),

    ("tester", "test", 384, 382, 143, 62, "测试 Agent", "LLM · 生成用例 + 自愈", "agent", "AGENT"),
    ("test-generate", "test", 537, 382, 143, 52, "用例生成", "LLM · 契约与边界用例", "doc", "LLM"),
    ("contamination", "test", 384, 466, 143, 50, "防抄袭清洗", "Rule · AST 剔除重复实现", "rule", "RULE"),
    ("test-runner", "test", 537, 466, 143, 50, "代码执行器", "Tool · CodeRunner 子进程", "tool", "TOOL"),
    ("test-attribution", "test", 384, 550, 143, 52, "结果归因", "Rule · 代码缺陷 vs 测试脚本", "rule", "RULE"),
    ("test-report", "test", 537, 550, 143, 52, "测试报告", "Artifact · 用例明细与输出", "file", "ARTIFACT"),

    ("artifact-code", "delivery", 710, 382, 168, 50, "最终代码", "Artifact · code.py", "file", "ARTIFACT"),
    ("artifact-review", "delivery", 710, 446, 168, 50, "审查报告", "Artifact · Markdown", "file", "ARTIFACT"),
    ("artifact-tests", "delivery", 710, 510, 168, 50, "测试报告", "Artifact · cases + output", "file", "ARTIFACT"),
    ("artifact-trace", "delivery", 710, 574, 168, 50, "轨迹与度量", "Artifact · trace / report", "file", "ARTIFACT"),
]

NODE_META = {row[0]: row for row in NODE_SPECS}

ICON_PATHS = {
    "data": '<path d="M4 5.5c0-1.4 3.6-2.5 8-2.5s8 1.1 8 2.5-3.6 2.5-8 2.5-8-1.1-8-2.5Z"/><path d="M4 5.5v6c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5v-6"/><path d="M4 11.5v4c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5v-4"/>',
    "config": '<path d="M5 4h14v16H5z"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    "context": '<circle cx="12" cy="12" r="7"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/><circle cx="12" cy="12" r="2"/>',
    "agent": '<path d="M12 3 14.3 9.7 21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3L12 3Z"/>',
    "state": '<rect x="4" y="5" width="16" height="5" rx="2"/><rect x="4" y="14" width="16" height="5" rx="2"/><path d="M7 7.5h.01M7 16.5h.01M15 7.5h2M15 16.5h2"/>',
    "tool": '<path d="M14.5 6.5a4 4 0 0 0-4.8 5.2L4 17.4V21h3.6l5.7-5.7a4 4 0 0 0 5.2-4.8l-2.7 2.7-2.8-.7-.7-2.8 2.2-3.2Z"/>',
    "rule": '<path d="M5 6h14M5 12h14M5 18h8"/><circle cx="17" cy="18" r="2"/>',
    "merge": '<circle cx="6" cy="6" r="2"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="12" r="2"/><path d="M8 6c5 0 3 6 8 6M8 18c5 0 3-6 8-6"/>',
    "gate": '<path d="M12 3 21 12l-9 9L3 12l9-9Z"/><path d="m8.5 12 2.3 2.3 4.7-5"/>',
    "file": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "doc": '<path d="M5 4h14v16H5z"/><path d="M8 8h8M8 12h8M8 16h4"/><path d="m15.5 16 1.4 1.4 2.6-3"/>',
}


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _short(text, limit: int = 96) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _fmt_ms(ms) -> str:
    try:
        ms = float(ms or 0)
    except (TypeError, ValueError):
        return "—"
    if ms <= 0:
        return "<0.1ms"
    if ms < 1000:
        return f"{ms:.1f}ms" if ms < 100 else f"{ms:.0f}ms"
    return f"{ms / 1000:.2f}s"


def _fmt_secs(ms) -> str:
    try:
        return f"{float(ms or 0) / 1000:.1f}s"
    except (TypeError, ValueError):
        return "0.0s"


def position_css() -> str:
    """世界坐标 → 绝对定位 CSS。节点与泳道布局只在这里维护一份。"""
    lines = []
    for stage_id, st in STAGES.items():
        lines.append(
            f'.ow-stage[data-stage="{stage_id}"]{{left:{st["x"]}px;top:{st["y"]}px;'
            f'width:{st["w"]}px;height:{st["h"]}px;}}'
        )
    for node_id, stage, x, y, w, h, *_rest in NODE_SPECS:
        lines.append(
            f'.ow-node[data-step="{node_id}"]{{left:{x}px;top:{y}px;width:{w}px;height:{h}px;}}'
        )
    return "\n".join(lines)


def _css_text() -> str:
    return (Path(__file__).with_name("workbench.css")).read_text(encoding="utf-8")


def _js_text() -> str:
    return (Path(__file__).with_name("workbench.js")).read_text(encoding="utf-8")


WORKBENCH_CSS = _css_text() + "\n" + position_css()
WORKBENCH_JS = _js_text()


def _status(target: str, by_node: dict, running: bool, active: set) -> str:
    if running and target in active:
        return "active"
    recs = by_node.get(target, [])
    if recs:
        return "done" if recs[-1].get("ok") else "failed"
    return "idle"


def _sub_status(parent: str, order: int) -> str:
    if parent in ("done", "failed", "warn"):
        return parent
    if parent == "active":
        return "active" if order == 0 else "idle"
    return "idle"


def _pair_from_summary(text) -> tuple:
    matches = re.findall(r"(\d+)\s*通过\s*/\s*(\d+)\s*失败", str(text or ""))
    if not matches:
        return 0, 0
    passed, failed = matches[-1]
    return int(passed), int(failed)


def _test_counts(state: dict, by_node: dict) -> tuple:
    cases = state.get("test_cases") or []
    if cases:
        passed = sum(1 for c in cases if c.get("status") == "PASS")
        return passed, len(cases) - passed
    for rec in reversed(by_node.get("test", [])):
        passed, failed = _pair_from_summary((rec.get("changed") or {}).get("test_summary"))
        if passed or failed:
            return passed, failed
    return 0, 0


def _build_edges(nodes: dict, status: dict, top_recs: list) -> list:
    def A(node_id: str, side: str):
        spec = NODE_META[node_id]
        x, y, w, h = spec[2], spec[3], spec[4], spec[5]
        return {
            "l": (x, y + h / 2), "r": (x + w, y + h / 2),
            "t": (x + w / 2, y), "b": (x + w / 2, y + h),
            "c": (x + w / 2, y + h / 2),
        }[side]

    edges = []

    def add(src, tgt, points, used=None, loop=False, label="", label_at=None):
        if used is None:
            used = (status.get(src) in ("done", "warn")
                    and status.get(tgt) in ("done", "warn", "active"))
        edges.append({
            "src": src, "tgt": tgt, "points": points, "used": bool(used),
            "loop": loop, "label": label, "label_at": label_at,
        })

    gate_fail = any(r.get("node") == "analyze" and r.get("next") == "fix" for r in top_recs)
    gate_pass = any(r.get("node") == "analyze" and r.get("next") in ("test", "done") for r in top_recs)
    test_fail = any(r.get("node") == "test" and r.get("next") == "fix" for r in top_recs)
    fix_loop = any(r.get("node") == "fix" for r in top_recs)

    # 需求 → 编码；编码同时触发审查与规范检查两条并行分支。
    add("req-input", "coder", [A("req-input", "r"), (137, A("req-input", "r")[1]),
                               (137, A("coder", "r")[1]), A("coder", "l")])
    add("coder", "inspector-static", [A("coder", "r"), (300, A("coder", "r")[1]),
                                      (300, A("inspector-static", "l")[1]),
                                      A("inspector-static", "l")])
    add("coder", "lint-rules", [(220, 58), (220, 10), (588, 10), (588, 58)],
        used=status.get("coder") in ("done", "active", "failed"))

    # 实现阶段内部的版本与规模派生。
    add("coder", "version-snapshot", [A("coder", "b"), A("version-snapshot", "t")])
    add("version-snapshot", "code-size", [A("version-snapshot", "b"), A("code-size", "t")])

    # 审查分支：Inspector 两步 → 工具问题 → 审查 Agent。
    for src, tgt in [("inspector-static", "inspector-runtime"),
                     ("inspector-runtime", "tool-issues"),
                     ("tool-issues", "review-llm")]:
        add(src, tgt, [A(src, "b"), A(tgt, "t")])
    add("review-llm", "review-parse", [A("review-llm", "r"), (497, A("review-llm", "r")[1]),
                                       (497, A("review-parse", "l")[1]), A("review-parse", "l")])
    add("review-parse", "review-summary", [A("review-parse", "b"), A("review-summary", "t")])

    # 规范检查分支。
    add("lint-rules", "lint-main", [A("lint-rules", "b"), A("lint-main", "t")])

    # 两个并行分支汇入问题合并器。
    add("review-summary", "merge-issues", [A("review-summary", "r"), (690, A("review-summary", "r")[1]),
                                            (690, 87), A("merge-issues", "l")])
    add("lint-main", "merge-issues", [A("lint-main", "r"), (686, A("lint-main", "r")[1]),
                                       (686, 103), A("merge-issues", "l")])

    # 质量闸门内部的判定与台账。
    add("merge-issues", "quality-gate", [A("merge-issues", "b"), A("quality-gate", "t")])
    add("quality-gate", "defect-ledger", [A("quality-gate", "b"), A("defect-ledger", "t")])

    # 闸门未通过 → 修复：沿两行之间的通道回到左侧。
    add("quality-gate", "issue-inject",
        [A("quality-gate", "l"), (692, A("quality-gate", "l")[1]), (692, 322),
         (102, 322), (102, 382)], used=gate_fail, loop=True,
        label="未通过", label_at=(460, 318))
    # 审查通过 → 测试：从右侧绕行到测试入口。
    add("quality-gate", "tester",
        [A("quality-gate", "r"), (884, A("quality-gate", "r")[1]), (884, 322),
         (456, 322), (456, 382)], used=gate_pass, loop=False,
        label="审查通过", label_at=(720, 318))

    # 修复阶段：问题单 → 修复 Agent → 新版本 → 预算；再回炉到审查。
    add("issue-inject", "fixer", [A("issue-inject", "r"), A("fixer", "l")])
    add("fixer", "version-writeback", [A("fixer", "b"), (274, 452), (102, 452),
                                        A("version-writeback", "t")])
    add("version-writeback", "round-budget", [A("version-writeback", "r"), A("round-budget", "l")])
    add("round-budget", "review-llm", [A("round-budget", "r"), (368, A("round-budget", "r")[1]),
                                       (368, 330), (406, 330), A("review-llm", "b")],
        used=fix_loop, loop=True, label="新版本 · 再审", label_at=(438, 326))

    # 测试阶段：Agent → 生成 → 剔除副本 → 执行 → 归因 → 报告。
    add("tester", "test-generate", [A("tester", "r"), A("test-generate", "l")])
    add("test-generate", "contamination", [A("test-generate", "b"), (608, 450),
                                            (456, 450), A("contamination", "t")])
    add("contamination", "test-runner", [A("contamination", "r"), A("test-runner", "l")])
    add("test-runner", "test-attribution", [A("test-runner", "b"), (608, 530),
                                             (456, 530), A("test-attribution", "t")])
    add("test-attribution", "test-report", [A("test-attribution", "r"), A("test-report", "l")])
    add("test-report", "artifact-tests", [A("test-report", "r"), (694, A("test-report", "r")[1]),
                                           (694, A("artifact-tests", "l")[1]),
                                           A("artifact-tests", "l")])

    # 测试失败 → 沿画布底部回到问题单，再进入修复。
    add("test-attribution", "issue-inject", [A("test-attribution", "b"), (456, 682),
                                               (4, 682), (4, A("issue-inject", "l")[1]),
                                               A("issue-inject", "l")],
        used=test_fail, loop=True, label="测试失败", label_at=(230, 678))
    return edges


def build_model(config: dict, records: list = None, state: dict = None,
                running: bool = False, meta: dict = None) -> dict:
    """把 YAML / Trace / State 映射成工作台的完整展示模型。"""
    records = list(records or [])
    state = state if isinstance(state, dict) else None
    meta = meta or {}
    top_recs = [r for r in records if "/" not in r.get("node", "")]
    by_node = defaultdict(list)
    for rec in records:
        by_node[rec.get("node")].append(rec)

    active = set()
    if running:
        if not top_recs:
            active = {config.get("start", "code")}
        else:
            nxt = top_recs[-1].get("next")
            if nxt and nxt not in ("done", "abort"):
                active.add(nxt)

    code_status = _status("code", by_node, running, active)
    analyze_status = _status("analyze", by_node, running, active)
    fix_status = _status("fix", by_node, running, active)
    test_status = _status("test", by_node, running, active)
    review_status = _status("analyze/review", by_node, running, active)
    lint_status = _status("analyze/lint", by_node, running, active)
    if running and "analyze" in active:
        review_status = lint_status = "active"

    fix_recs = by_node.get("fix", [])
    test_recs = by_node.get("test", [])
    analyze_recs = by_node.get("analyze", [])
    code_recs = by_node.get("code", [])
    review_recs = by_node.get("analyze/review", [])
    lint_recs = by_node.get("analyze/lint", [])

    s = state or {}
    requirement = meta.get("requirement") or s.get("requirement") or ""
    mode = meta.get("mode")
    mode_label = {"demo": "离线演示", "real": "真实 LLM"}.get(mode, "未运行")
    mode_short = {"demo": "演示", "real": "真实"}.get(mode, "待运行")

    versions = s.get("versions") or []
    versions_count = len(versions) if state is not None else (
        sum(1 for r in code_recs if r.get("ok")) + sum(1 for r in fix_recs if r.get("ok")))
    code = s.get("code") or ""
    loc = count_loc(code) if code else {"total": 0, "functions": 0, "code": 0,
                                        "comment": 0, "blank": 0}

    counts = s.get("issue_counts") or {}
    if not counts and analyze_recs:
        counts = analyze_recs[-1].get("issues") or {}
    blocking = int(counts.get("Critical", 0) or 0) + int(counts.get("Major", 0) or 0)
    minor = int(counts.get("Minor", 0) or 0)
    total_issues = blocking + minor
    issues = s.get("issues") or []
    tool_issue_count = sum(1 for i in issues if i.get("source") in ("parser", "runner"))
    llm_issue_count = sum(1 for i in issues if i.get("source", "llm") == "llm")
    lint_state = s.get("lint") or {}
    lint_count = lint_state.get("issue_count")

    test_passed, test_failed = _test_counts(s, by_node)
    test_total = test_passed + test_failed
    tests_passed = bool(s.get("tests_passed")) if state is not None else (
        test_total > 0 and test_failed == 0)
    script_broken = bool(s.get("test_script_broken"))
    contaminated = s.get("test_contaminated") or []
    test_summary = s.get("test_summary") or (
        f"{test_passed} 通过 / {test_failed} 失败" if test_total else "未执行")

    rounds = s.get("round") if state is not None else max(
        [int(r.get("round") or 0) for r in top_recs] or [0])
    if not rounds:
        rounds = max([int(r.get("round") or 0) for r in top_recs] or [0])

    found = fixed = remaining = 0
    if s.get("defect_log"):
        summary = DefectLog(s.get("defect_log")).summary()
        found, fixed, remaining = summary["found"], summary["fixed"], summary["remaining"]

    passed = s.get("passed")
    run_state = "就绪"
    state_kind = "idle"
    if running:
        run_state, state_kind = "运行中", "run"
    elif state is not None:
        run_state, state_kind = ("通过" if passed else "未通过"), ("ok" if passed else "bad")
    elif records:
        run_state, state_kind = "执行中断", "bad"

    elapsed_ms = meta.get("elapsed_ms")
    if elapsed_ms is None:
        elapsed_ms = sum(float(r.get("duration_ms") or 0) for r in top_recs)

    # ---------- 32 张任务卡的状态与真实指标 ----------
    status = {}
    metric = {}
    detail = {}

    status["req-input"] = ("active" if running and not records else
                           "done" if (records or state is not None or running) else "idle")
    metric["req-input"] = f"{len(requirement)} 字" if requirement else "等待输入"
    detail["req-input"] = requirement or "还没有提交需求。填写需求后运行，或直接使用离线演示。"

    configured = len([n for n in (config.get("nodes") or []) if isinstance(n, dict)])
    branch_count = sum(len(n.get("parallel") or []) for n in (config.get("nodes") or [])
                       if isinstance(n, dict))
    status["exec-config"] = "done" if (records or running or state is not None) else "idle"
    metric["exec-config"] = f"{configured} 节点"
    detail["exec-config"] = (f"config/workflow.yaml 已加载：{configured} 个节点，"
                             f"{branch_count} 个并行分支。引擎与注册表共享同一份配置。")

    status["run-context"] = ("done" if (records or state is not None)
                             else "active" if running else "idle")
    metric["run-context"] = mode_short
    detail["run-context"] = (f"当前模式：{mode_label}。本次已记录 {len(records)} 条节点事件；"
                             "界面只负责展示，调度由 WorkflowEngine 执行。")

    status["coder"] = code_status
    metric["coder"] = _fmt_ms(code_recs[-1].get("duration_ms")) if code_recs else "—"
    detail["coder"] = (f"需求已交给编码 Agent，共写出 {versions_count} 个代码版本。"
                       + (f"\n当前代码 {loc['total']} 行、{loc['functions']} 个函数。" if code else ""))

    status["version-snapshot"] = ("done" if versions_count else
                                  "active" if code_status == "active" else "idle")
    metric["version-snapshot"] = f"{versions_count} 版" if versions_count else "—"
    detail["version-snapshot"] = f"versions[] 保存了 {versions_count} 个快照；修复每成功一次追加一版。"

    status["code-size"] = ("done" if code else "active" if code_status == "active" else "idle")
    metric["code-size"] = f"{loc['total']} 行 · {loc['functions']} 函数" if code else "—"
    detail["code-size"] = ("由 workflow.psp.count_loc 统计最终代码："
                           f"{loc['total']} 行，其中代码 {loc['code']} / 注释 {loc['comment']} / 空行 {loc['blank']}。")

    status["inspector-static"] = _sub_status(review_status, 0)
    metric["inspector-static"] = (f"{s.get('unit_count')} 单元" if state and s.get("unit_count")
                                  else "AST")
    detail["inspector-static"] = s.get("static") or "reviewer_agent 调用 Inspector 做 ast 解析，先查明可审查单元。"

    runtime = s.get("runtime") or ""
    status["inspector-runtime"] = _sub_status(review_status, 1)
    if "运行成功" in runtime:
        runtime_metric = "运行成功"
    elif "运行失败" in runtime:
        runtime_metric = "运行失败"
    elif "运行超时" in runtime:
        runtime_metric = "超时"
    else:
        runtime_metric = "子进程"
    metric["inspector-runtime"] = runtime_metric if (review_status in ("done", "failed") or runtime) else "—"
    detail["inspector-runtime"] = _short(runtime, 240) or "Inspector 用子进程真实执行代码并观察行为；它是工具，不是 Agent。"

    status["tool-issues"] = _sub_status(review_status, 2)
    metric["tool-issues"] = f"{tool_issue_count} 条" if state is not None and review_recs else "—"
    detail["tool-issues"] = ("parser / runner 来源的工具问题会合成 Critical 或 Major，"
                             f"不依赖 LLM 是否发现。本次工具问题：{tool_issue_count} 条。")

    status["review-llm"] = review_status
    metric["review-llm"] = _fmt_ms(review_recs[-1].get("duration_ms")) if review_recs else "—"
    detail["review-llm"] = (f"语义审查由 LLM 完成，并合并 Inspector 的工具事实。第 {rounds} 轮结论："
                            + ("放行" if (passed is True and state is not None) else
                               "降级" if s.get("degraded") else "待汇总" if state is None else "打回"))

    status["lint-rules"] = _sub_status(lint_status, 0)
    metric["lint-rules"] = f"{lint_count} 条" if lint_count is not None else "本地"
    detail["lint-rules"] = ("纯规则检查：行宽、TODO/FIXME、疑似硬编码密钥、docstring、命名、"
                            "eval/exec、裸 except 等；不调用 LLM。")

    status["lint-main"] = lint_status
    metric["lint-main"] = _fmt_ms(lint_recs[-1].get("duration_ms")) if lint_recs else "—"
    detail["lint-main"] = "规范检查 Agent 与审查 Agent 同时运行，结果合并后再统一判定是否放行。"

    status["review-parse"] = _sub_status(review_status, 3)
    metric["review-parse"] = f"{llm_issue_count} 条" if state is not None and review_recs else "—"
    detail["review-parse"] = ("parse_review 把 LLM 的 JSON 转成结构化问题：级别归一化为 "
                              "Critical / Major / Minor，缺字段或解析失败会重试并可能降级。"
                              + ("\n本次发生了解析降级。" if s.get("degraded") else ""))

    status["review-summary"] = _sub_status(review_status, 4)
    if state is not None and review_recs:
        review_metric = "降级" if s.get("degraded") else ("放行" if passed else "打回")
    else:
        review_metric = "—"
    metric["review-summary"] = review_metric
    detail["review-summary"] = _short(s.get("summary"), 240) or "最终审查结论会写入共享状态 review / passed。"

    status["merge-issues"] = analyze_status
    metric["merge-issues"] = f"{total_issues} 条" if (analyze_recs or state is not None) else "—"
    detail["merge-issues"] = ("merge_issues 从 review / lint 两个分支重新收集问题，按（等级, 描述）去重，"
                              f"重算分级计数与 passed。当前 Critical {counts.get('Critical', 0)} / "
                              f"Major {counts.get('Major', 0)} / Minor {counts.get('Minor', 0)}。")

    status["quality-gate"] = analyze_status
    if state is not None:
        gate_metric = "放行" if passed else "未通过"
    elif analyze_status == "active":
        gate_metric = "判定中"
    elif analyze_recs:
        gate_metric = "打回" if analyze_recs[-1].get("next") == "fix" else "放行"
    else:
        gate_metric = "待判定"
    metric["quality-gate"] = gate_metric
    detail["quality-gate"] = ("只有 Critical 与 Major 会阻止放行；Minor 保留为改进建议。"
                              " 未通过且 round < 3 进入修复；通过或达到轮次上限进入测试/收尾。")

    status["defect-ledger"] = ("done" if (found or analyze_recs) else "idle")
    metric["defect-ledger"] = f"{found} 个" if found else ("待结算" if analyze_recs else "—")
    detail["defect-ledger"] = f"defect_log 共发现 {found} 个缺陷，已修复 {fixed} 个，遗留 {remaining} 个；修复率由 PSP 计算。"

    status["issue-inject"] = ("done" if fix_recs else
                              "done" if fix_status == "active" else "idle")
    metric["issue-inject"] = f"触发 {len(fix_recs)} 次" if fix_recs else "—"
    detail["issue-inject"] = ("修复 Agent 收到的输入：审查问题列表；若由测试失败触发，还会带上 "
                              "test_failure（失败用例名与报错）。")

    status["fixer"] = fix_status
    metric["fixer"] = _fmt_ms(fix_recs[-1].get("duration_ms")) if fix_recs else "—"
    detail["fixer"] = ("修复 Agent 根据问题列表或失败用例重写代码；每次修复都会作为新版本写回，"
                       f"并重新进入审查。本次修复 {len(fix_recs)} 次。")

    status["version-writeback"] = ("done" if fix_recs and fix_recs[-1].get("ok") else
                                   "failed" if fix_recs else
                                   "active" if fix_status == "active" else "idle")
    metric["version-writeback"] = f"{versions_count} 版" if versions_count else "—"
    detail["version-writeback"] = f"修复后的代码写回 state['code'] 与 versions[]，当前共 {versions_count} 个版本。"

    status["round-budget"] = ("done" if (records or state is not None) else
                              "active" if running else "idle")
    metric["round-budget"] = f"{rounds}/3"
    detail["round-budget"] = f"轮次上限为 3，本次已用 {rounds} 轮。达到上限仍未放行时不会无限回炉。"

    status["fix-history"] = "done" if fix_recs else "idle"
    metric["fix-history"] = f"{len(fix_recs)} 次" if fix_recs else "0 次"
    if fix_recs:
        reasons = "；".join(f"第 {r.get('round') or '—'} 轮后修复" for r in fix_recs)
        detail["fix-history"] = f"本次共触发 {len(fix_recs)} 次修复：{reasons}。数据来自同一次运行的 Trace。"
    else:
        detail["fix-history"] = "本次没有触发修复回炉。若审查或测试打回，这里会记录原因与轮次。"

    status["tester"] = test_status
    metric["tester"] = _fmt_ms(test_recs[-1].get("duration_ms")) if test_recs else "—"
    detail["tester"] = ("测试 Agent 生成 test_ 函数，经静态清洗后交给 CodeRunner 真实执行；"
                        "脚本自身错误会自愈重试，不把测试脚本的锅算到被测代码上。")

    status["test-generate"] = _sub_status(test_status, 0)
    metric["test-generate"] = (f"{test_total} 个用例" if test_total else
                               "生成中" if test_status == "active" else "—")
    detail["test-generate"] = f"本次生成 {test_total} 个可执行用例（{test_summary}）。"

    status["contamination"] = _sub_status(test_status, 1)
    metric["contamination"] = (f"剔除 {len(contaminated)}" if test_recs or state is not None else "—")
    detail["contamination"] = ("用 AST 比对测试与源码的模块级定义，剔除测试里对被测代码的重复实现，"
                               "保证测到真实代码而不是副本。"
                               + (f"\n本次剔除：{', '.join(contaminated)}" if contaminated else "\n本次未发现重复实现。"))

    status["test-runner"] = _sub_status(test_status, 2)
    metric["test-runner"] = (f"{test_passed}/{test_total} 通过" if test_total else "—")
    detail["test-runner"] = f"CodeRunner 子进程实际执行：{test_summary}。"

    status["test-attribution"] = _sub_status(test_status, 3)
    if script_broken:
        attr_metric, attr_status = "脚本问题", "warn"
    elif test_total and test_failed:
        attr_metric, attr_status = "发现失败", "warn"
    elif test_total and tests_passed:
        attr_metric, attr_status = "全部通过", "done"
    elif test_status == "active":
        attr_metric, attr_status = "归因中", "active"
    else:
        attr_metric, attr_status = "—", status["test-attribution"]
    metric["test-attribution"] = attr_metric
    if status["test-attribution"] not in ("idle", "active"):
        status["test-attribution"] = attr_status
    detail["test-attribution"] = ("区分被测代码缺陷与测试脚本自身错误：脚本级错误发生在任何 test_ "
                                  "执行之前，按 traceback 行号判断责任方，后者不触发回炉。"
                                  + ("\n本次判定：测试脚本自身错误。" if script_broken else
                                     "\n本次判定：用例全部通过。" if tests_passed and test_total else
                                     "\n本次判定：用例失败，代码需要修复。" if test_failed else ""))

    status["test-report"] = ("done" if test_recs else "active" if test_status == "active" else "idle")
    metric["test-report"] = f"{test_passed}/{test_total} 通过" if test_total else "—"
    detail["test-report"] = (f"{test_summary}。" + (f"\n{s.get('test_note')}" if s.get("test_note") else ""))

    status["artifact-code"] = ("idle" if state is None else "done" if passed else "warn")
    metric["artifact-code"] = f"{loc['total']} 行" if state is not None else "—"
    detail["artifact-code"] = f"最终交付代码，共 {loc['total']} 行、{versions_count} 个版本。\n" + _short(code, 180)

    status["artifact-review"] = ("idle" if state is None or not s.get("review") else
                                 "done" if passed else "warn")
    metric["artifact-review"] = f"{blocking} 阻断 / {minor} 建议" if state is not None else "—"
    detail["artifact-review"] = f"最后一轮审查意见：Critical {counts.get('Critical', 0)} / Major {counts.get('Major', 0)} / Minor {minor}。"

    status["artifact-tests"] = ("idle" if state is None or not test_total else
                                "done" if tests_passed and not script_broken else "warn")
    metric["artifact-tests"] = f"{test_passed}/{test_total} 通过" if state is not None and test_total else "—"
    detail["artifact-tests"] = f"单元测试报告：{test_summary}。" + (f"\n{s.get('test_note')}" if s.get("test_note") else "")

    status["artifact-trace"] = ("done" if state is not None or (records and not running) else
                                "active" if running and records else "idle")
    metric["artifact-trace"] = f"{len(records)} 条记录"
    detail["artifact-trace"] = (f"本次运行已记录 {len(records)} 条 Trace 事件，耗时 {_fmt_secs(elapsed_ms)}。"
                                " 最终会落盘 trace.jsonl、report.md 与 PSP 度量。")

    nodes = []
    for node_id, stage, x, y, w, h, title, sub, kind, tag in NODE_SPECS:
        nodes.append({
            "id": node_id, "stage": stage, "x": x, "y": y, "w": w, "h": h,
            "title": title, "sub": sub, "kind": kind, "tag": tag,
            "status": status.get(node_id, "idle"),
            "metric": metric.get(node_id, "—"),
            "detail": detail.get(node_id, ""),
        })

    node_by_id = {n["id"]: n for n in nodes}
    stage_list = []
    for stage_id, st in STAGES.items():
        members = [n for n in nodes if n["stage"] == stage_id]
        statuses = [n["status"] for n in members]
        if any(x == "failed" for x in statuses):
            st_status = "failed"
        elif any(x == "active" for x in statuses):
            st_status = "active"
        elif statuses and all(x in ("done", "warn") for x in statuses):
            st_status = "done"
        elif any(x in ("done", "warn") for x in statuses):
            st_status = "partial"
        else:
            st_status = "idle"
        done = sum(1 for x in statuses if x in ("done", "warn"))
        stage_list.append({**st, "id": stage_id, "status": st_status,
                           "done": done, "total": len(members),
                           "meta": f"{done}/{len(members)} 任务"})

    edges = _build_edges(node_by_id, status, top_recs)

    done_tasks = sum(1 for n in nodes if n["status"] in ("done", "warn"))
    blocking_label = f"{blocking} 阻断" if blocking else "无阻断"
    test_label = f"{test_passed}/{test_total}" if test_total else "未执行"
    top = {
        "workspace": "代码审查工作区",
        "tag": "CODE REVIEW",
        "run_state": run_state,
        "state_kind": state_kind,
        "mode": mode_label,
        "mode_key": mode or "idle",
        "round": f"{rounds}/3",
        "blocking": blocking_label,
        "minor": f"{minor} 建议",
        "tests": test_label,
        "progress": f"{done_tasks}/{len(nodes)}",
        "records": f"{len(records)} trace",
        "elapsed": _fmt_secs(elapsed_ms),
        "lines": f"{loc['total']} 行" if code else "0 行",
    }

    side_sections = [
        {
            "title": "输入与上下文", "count": 2,
            "items": [
                {"title": "需求说明", "body": _short(requirement, 58) or "等待输入需求",
                 "meta": f"{len(requirement)} 字" if requirement else "空", "kind": "data"},
                {"title": "流程配置", "body": "workflow.yaml · 开关与回炉条件",
                 "meta": f"{configured} 节点", "kind": "config"},
            ],
        },
        {
            "title": "运行产物", "count": 4,
            "items": [
                {"title": "最终代码", "body": f"{loc['total']} 行 · {loc['functions']} 个函数" if code else "等待交付",
                 "meta": f"{versions_count} 版", "kind": "file"},
                {"title": "审查报告", "body": f"{blocking} 个阻断 · {minor} 条建议" if state is not None else "等待审查",
                 "meta": "Markdown" if s.get("review") else "未生成", "kind": "file"},
                {"title": "测试报告", "body": test_summary if test_total else "尚未执行测试",
                 "meta": f"{test_passed}/{test_total}" if test_total else "—", "kind": "file"},
                {"title": "轨迹与度量", "body": f"{len(records)} 条事件 · {_fmt_secs(elapsed_ms)}",
                 "meta": "PSP" if records else "尚未记录", "kind": "state"},
            ],
        },
    ]
    tools = [
        {"name": "AST Parser", "note": "静态解析", "status": code_status},
        {"name": "Inspector", "note": "真实执行探针", "status": review_status},
        {"name": "CodeRunner", "note": "子进程执行", "status": test_status},
        {"name": "YAML Engine", "note": "调度 / 重试", "status": "done" if (records or running) else "idle"},
    ]
    return {
        "nodes": nodes, "node_by_id": node_by_id, "stages": stage_list, "edges": edges,
        "top": top, "side_sections": side_sections, "tools": tools,
        "world": {"w": WORLD_W, "h": WORLD_H},
    }


def _icon(kind: str) -> str:
    return (
        '<svg class="ow-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{ICON_PATHS.get(kind, ICON_PATHS['file'])}</svg>"
    )


def _rail_icon(name: str) -> str:
    paths = {
        "grid": '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
        "layers": '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>',
        "review": '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4M8.5 11l1.7 1.7 3.3-3.6"/>',
        "test": '<path d="M9 3h6M10 3v6l-4 8a2 2 0 0 0 1.8 3h8.4A2 2 0 0 0 18 17l-4-8V3"/><path d="M8 15h8"/>',
        "package": '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>',
    }
    return (
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths.get(name, paths["grid"])}</svg>'
    )


def _path_d(points: list) -> str:
    if not points:
        return ""
    pts = [points[0]]
    for p in points[1:]:
        if abs(p[0] - pts[-1][0]) > 0.1 or abs(p[1] - pts[-1][1]) > 0.1:
            pts.append(p)
    if len(pts) == 1:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    parts = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    radius = 8
    from math import hypot
    for i in range(1, len(pts) - 1):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        nx, ny = pts[i + 1]
        l1 = hypot(cx - px, cy - py)
        l2 = hypot(nx - cx, ny - cy)
        if not l1 or not l2:
            continue
        r1, r2 = min(radius, l1 / 2), min(radius, l2 / 2)
        ax, ay = cx - (cx - px) / l1 * r1, cy - (cy - py) / l1 * r1
        bx, by = cx + (nx - cx) / l2 * r2, cy + (ny - cy) / l2 * r2
        parts.append(f"L {ax:.1f} {ay:.1f} Q {cx:.1f} {cy:.1f} {bx:.1f} {by:.1f}")
    parts.append(f"L {pts[-1][0]:.1f} {pts[-1][1]:.1f}")
    return " ".join(parts)


def _edge_svg(edges: list) -> str:
    out = []
    for edge in edges:
        d = _path_d(edge["points"])
        cls = "ow-edge"
        if edge["used"]:
            cls += " is-used"
        if edge["loop"]:
            cls += " is-loop"
        marker = "url(#ow-arrow-used)" if edge["used"] else "url(#ow-arrow)"
        out.append(
            f'<path class="{cls}" d="{d}" marker-end="{marker}" '
            f'data-src="{_esc(edge["src"])}" data-tgt="{_esc(edge["tgt"])}" '
            f'data-used="{1 if edge["used"] else 0}"/>'
        )
        if edge["label"] and edge["label_at"]:
            lx, ly = edge["label_at"]
            label_cls = "ow-edge-label is-used" if edge["used"] else "ow-edge-label"
            if edge["loop"]:
                label_cls += " is-loop"
            out.append(
                f'<text class="{label_cls}" x="{lx}" y="{ly}" text-anchor="middle">'
                f'{_esc(edge["label"])}</text>'
            )
    return "".join(out)


def _node_html(node: dict) -> str:
    return (
        f'<button type="button" class="ow-node ow-kind-{node["kind"]} is-{node["status"]}" '
        f'data-step="{_esc(node["id"])}" data-status="{_esc(node["status"])}" '
        f'data-title="{_esc(node["title"])}" data-sub="{_esc(node["sub"])}" '
        f'data-kind="{_esc(node["tag"])}" data-metric="{_esc(node["metric"])}" '
        f'data-detail="{_esc(node["detail"])}" '
        'title="拖动调整位置，点击查看详情" '
        f'aria-label="{_esc(node["title"])}，{_esc(node["sub"])}，{_esc(node["metric"])}">'
        f'<span class="ow-node-head"><span class="ow-node-icon">{_icon(node["kind"])}</span>'
        f'<span class="ow-node-title">{_esc(node["title"])}</span>'
        f'<span class="ow-status-dot"></span></span>'
        f'<span class="ow-node-sub">{_esc(node["sub"])}</span>'
        f'<span class="ow-node-foot"><span class="ow-node-tag">{_esc(node["tag"])}</span>'
        f'<span class="ow-node-metric">{_esc(node["metric"])}</span></span>'
        "</button>"
    )


def render_workbench(config: dict, records: list = None, state: dict = None,
                     running: bool = False, meta: dict = None) -> str:
    """输出完整工作台 HTML；交互由 Gradio `js_on_load` 绑定。"""
    model = build_model(config, records, state, running, meta)
    top = model["top"]
    stages_html = "".join(
        f'<section class="ow-stage is-{st["status"]}" data-stage="{st["id"]}">'
        f'<header class="ow-stage-head"><span class="ow-stage-no">{st["no"]}</span>'
        f'<span class="ow-stage-name">{_esc(st["title"])}</span>'
        f'<span class="ow-stage-meta">{_esc(st["meta"])}</span></header>'
        f"</section>"
        for st in model["stages"]
    )

    edge_svg = _edge_svg(model["edges"])
    nodes_html = "".join(_node_html(n) for n in model["nodes"])

    top_chips = "".join(
        f'<span class="ow-chip"><b>{_esc(label)}</b><em>{_esc(top[key])}</em></span>'
        for key, label in [
            ("round", "轮次"), ("blocking", "阻断"), ("minor", "建议"),
            ("tests", "测试"), ("progress", "任务"), ("records", "轨迹"), ("elapsed", "耗时"),
        ]
    )

    side_html = []
    for section in model["side_sections"]:
        items = "".join(
            f'<div class="ow-side-item"><span class="ow-side-icon">{_icon(it["kind"])}</span>'
            f'<div><div class="ow-side-title">{_esc(it["title"])}</div>'
            f'<div class="ow-side-body">{_esc(it["body"])}</div></div>'
            f'<span class="ow-side-meta">{_esc(it["meta"])}</span></div>'
            for it in section["items"]
        )
        side_html.append(
            f'<div class="ow-side-section"><div class="ow-side-head">'
            f'<span>{_esc(section["title"])}</span><em>{section["count"]}</em></div>{items}</div>'
        )
    tools_html = "".join(
        f'<span class="ow-tool is-{t["status"]}" title="{_esc(t["note"])}">'
        f'<i></i>{_esc(t["name"])}</span>'
        for t in model["tools"]
    )
    side_html.append(
        '<div class="ow-side-section ow-tools"><div class="ow-side-head">'
        '<span>运行时工具</span><em>LOCAL</em></div>'
        f'<div class="ow-tool-list">{tools_html}</div></div>'
    )

    rail_buttons = [
        ("overview", "grid", "总览", "overview"),
        ("review", "layers", "阶段聚焦", "review"),
        ("test", "test", "测试闭环", "test"),
        ("delivery", "package", "交付与产物", "delivery"),
    ]
    rail_buttons.append(("fit", "review", "适应画布", "fit"))
    rail_html = "".join(
        f'<button type="button" class="ow-rail-btn{" is-active" if key == "overview" else ""}" '
        f'data-ow-focus="{focus}" title="{_esc(title)}" aria-label="{_esc(title)}">'
        f'{_rail_icon(icon)}</button>'
        for key, icon, title, focus in rail_buttons
    )

    state_cls = top["state_kind"]
    # 窄屏下隐藏次要指标；宽屏仍保留完整遥测。
    return (
        '<div class="ow-shell" data-ow-root '
        f'data-world-w="{WORLD_W}" data-world-h="{WORLD_H}">'
        '<div class="ow-topbar">'
        '<div class="ow-brand"><span class="ow-brand-mark">'
        f'{_rail_icon("grid")}</span><div><div class="ow-brand-name">{_esc(top["workspace"])}</div>'
        f'<div class="ow-brand-tag">{_esc(top["tag"])}</div></div></div>'
        f'<span class="ow-state is-{state_cls}"><i></i>{_esc(top["run_state"])}</span>'
        f'<span class="ow-mode is-{_esc(top["mode_key"])}"><i></i>{_esc(top["mode"])}</span>'
        f'<div class="ow-top-metrics">{top_chips}</div>'
        '<div class="ow-top-actions">'
        '<span class="ow-save-note">自动保存 · trace</span>'
        '<button type="button" class="ow-top-btn" data-ow-action="fit">适应画布</button>'
        '</div></div>'
        '<button type="button" class="ow-side-tab" data-ow-action="toggle-side" '
        'title="展开 / 收起运行现场">运行现场</button>'

        '<div class="ow-body">'
        f'<aside class="ow-rail"><div class="ow-rail-logo">{_rail_icon("layers")}</div>'
        f'<div class="ow-rail-nav">{rail_html}'
        f'<button type="button" class="ow-rail-btn ow-rail-side" data-ow-action="toggle-side" '
        f'title="运行现场" aria-label="打开运行现场侧栏">{_rail_icon("package")}</button></div>'
        '<div class="ow-rail-foot"><span class="ow-rail-dot"></span><span>LOCAL</span></div></aside>'

        '<main class="ow-viewport" tabindex="0" aria-label="可缩放的任务编排画布">'
        '<div class="ow-world" data-ow-world>'
        f'<div class="ow-grid"></div>'
        f'{stages_html}'
        '<svg class="ow-edges" viewBox="0 0 900 700" aria-hidden="true">'
        '<defs>'
        '<marker id="ow-arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" '
        'markerHeight="6" orient="auto"><path d="M0 0 10 5 0 10Z" class="ow-arrow"/></marker>'
        '<marker id="ow-arrow-used" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" '
        'markerHeight="6" orient="auto"><path d="M0 0 10 5 0 10Z" class="ow-arrow is-used"/></marker>'
        f'</defs>{edge_svg}</svg>'
        f'{nodes_html}'
        '</div>'

        '<div class="ow-detail" data-ow-detail hidden>'
        '<button type="button" class="ow-detail-close" data-ow-action="close-detail" '
        'aria-label="关闭节点详情">×</button>'
        '<div class="ow-detail-kicker" data-ow-detail-kind>NODE</div>'
        '<div class="ow-detail-title" data-ow-detail-title>节点</div>'
        '<div class="ow-detail-sub" data-ow-detail-sub>说明</div>'
        '<div class="ow-detail-metric"><span>本次指标</span><b data-ow-detail-metric>—</b></div>'
        '<div class="ow-detail-body" data-ow-detail-body>点击任意节点查看它实际做了什么。</div>'
        '</div>'

        '<div class="ow-hint">拖动节点调整位置（连线跟随） · 拖动空白处平移 · Ctrl + 滚轮缩放</div>'
        '<div class="ow-toolbar" role="toolbar" aria-label="画布缩放与视图控制">'
        '<button type="button" data-ow-action="zoom-out" aria-label="缩小">−</button>'
        '<span class="ow-zoom" data-ow-zoom>100%</span>'
        '<button type="button" data-ow-action="zoom-in" aria-label="放大">+</button>'
        '<i></i>'
        '<button type="button" class="ow-tb-text" data-ow-action="fit">适应</button>'
        '<button type="button" class="ow-tb-text" data-ow-action="actual">1:1</button>'
        '<button type="button" class="ow-tb-text" data-ow-action="reset-layout">重置布局</button>'
        '<button type="button" class="ow-tb-text" data-ow-action="fullscreen">全屏</button>'
        '<span class="ow-view-pill">工作视图</span>'
        '</div>'
        '</main>'

        f'<aside class="ow-side"><div class="ow-side-heading"><span>运行现场</span>'
        '<em>LIVE</em></div>' + "".join(side_html) + '</aside>'
        '</div></div>'
    )
