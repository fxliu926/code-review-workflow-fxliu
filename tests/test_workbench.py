"""任务编排工作台的回归测试。

工作台不是把旧拓扑图放大，而是把一次真实运行拆成 7 个阶段、32 张任务卡：
输入、实现、并行审查、质量闸门、修复回炉、测试闭环、交付归档。

这里锁住四件事：
1. 30+ 节点的布局全部落在各自泳道内，连线坐标不越界；
2. 离线演示完成后，卡片状态、指标、侧栏与顶部遥测来自真实 State/Trace；
3. 运行中、失败、未通过三种状态能被正确表达；
4. HTML 转义正确，用户需求不会变成注入。
"""
from pathlib import Path

import pytest
import yaml

from agents.mock import DEMO_REQUIREMENT, build_mock_registry
from ui.app import render_orchestration
from ui.workbench import (
    NODE_SPECS,
    STAGES,
    WORKBENCH_CSS,
    WORKBENCH_JS,
    WORLD_H,
    WORLD_W,
    build_model,
    render_workbench,
)
from workflow.engine import WorkflowEngine

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "workflow.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def mock_run():
    engine = WorkflowEngine(verbose=False)
    engine.load_from_yaml(str(ROOT / "config" / "workflow.yaml"), build_mock_registry())
    state = engine.run({"requirement": DEMO_REQUIREMENT})
    return state, engine.last_trace.records, engine.last_trace.duration_ms


def _meta(run=None):
    return {"mode": "demo", "requirement": DEMO_REQUIREMENT,
            "elapsed_ms": run[2] if run else 18.0}


def test_workbench_has_dense_but_real_inventory():
    model = build_model(CFG)
    assert len(model["nodes"]) == 32
    assert len(model["stages"]) == 7
    assert len(model["edges"]) == 28
    assert sum(n["status"] == "idle" for n in model["nodes"]) == 32
    assert sum(e["used"] for e in model["edges"]) == 0
    assert model["top"]["run_state"] == "就绪"
    assert model["top"]["progress"] == "0/32"


def test_every_card_fits_inside_its_swimlane_and_edges_inside_world():
    for node_id, stage, x, y, w, h, *_rest in NODE_SPECS:
        lane = STAGES[stage]
        assert x >= lane["x"] and y >= lane["y"], node_id
        assert x + w <= lane["x"] + lane["w"], node_id
        assert y + h <= lane["y"] + lane["h"], node_id
        assert 0 <= x and 0 <= y and x + w <= WORLD_W and y + h <= WORLD_H, node_id
    model = build_model(CFG)
    for edge in model["edges"]:
        for x, y in edge["points"]:
            assert 0 <= x <= WORLD_W and 0 <= y <= WORLD_H, (edge["src"], edge["tgt"], x, y)


def test_demo_final_model_is_driven_by_real_state_and_trace(mock_run):
    state, records, elapsed = mock_run
    model = build_model(CFG, records, state=state, meta=_meta(mock_run))
    assert len(records) == 14
    assert all(node["status"] == "done" for node in model["nodes"])
    top = model["top"]
    assert top["run_state"] == "通过"
    assert top["mode"] == "离线演示"
    assert top["round"] == "3/3"
    assert top["blocking"] == "无阻断"
    assert top["tests"] == "4/4"
    assert top["progress"] == "32/32"
    assert top["records"] == "14 trace"

    by_id = model["node_by_id"]
    assert by_id["coder"]["metric"] == "<0.1ms"
    assert by_id["version-snapshot"]["metric"] == "3 版"
    assert by_id["review-summary"]["metric"] == "放行"
    assert by_id["quality-gate"]["metric"] == "放行"
    assert by_id["fix-history"]["metric"] == "2 次"
    assert by_id["test-runner"]["metric"] == "4/4 通过"
    assert by_id["artifact-code"]["metric"] == "12 行"
    assert "本次修复 2 次" in by_id["fixer"]["detail"]

    loops = {(e["src"], e["tgt"]): e["used"] for e in model["edges"] if e["loop"]}
    assert loops[("quality-gate", "issue-inject")] is True
    assert loops[("round-budget", "review-llm")] is True
    assert loops[("test-attribution", "issue-inject")] is True
    assert all(e["used"] for e in model["edges"])


def test_workbench_html_contains_all_live_regions(mock_run):
    state, records, elapsed = mock_run
    out = render_workbench(CFG, records, state=state, meta=_meta(mock_run))
    assert out.count('data-step="') == 32
    assert out.count('data-stage="') == 7
    assert 'data-ow-root' in out
    assert 'data-article' not in out
    assert 'data-ow-detail' in out
    assert 'data-ow-zoom' not in out
    assert 'data-ow-action="zoom-in"' not in out
    assert 'data-ow-action="zoom-out"' not in out
    assert 'data-ow-action="reset-layout"' not in out
    assert 'title="只读 · 布局固定"' in out
    assert 'data-ow-action="toggle-side"' in out
    assert "静态编排视图 · 点击节点看详情 · 布局固定不可拖动" in out
    assert "pointerdown" not in WORKBENCH_JS
    assert "pointermove" not in WORKBENCH_JS
    assert "dynamicRoute" not in WORKBENCH_JS
    assert "cursor: grab" not in WORKBENCH_CSS
    assert 'data-used="1"' in out
    assert "运行现场" in out and "输入与上下文" in out and "运行产物" in out
    assert "编码 Agent" in out and "问题合并器" in out and "防抄袭清洗" in out
    assert "32/32" in out and "4/4" in out and "14 trace" in out
    assert "<script" not in out.lower()


def test_running_state_marks_parallel_review_active(mock_run):
    _, records, _ = mock_run
    model = build_model(CFG, records[:1], running=True, meta=_meta(mock_run))
    by_id = model["node_by_id"]
    assert by_id["coder"]["status"] == "done"
    assert by_id["inspector-static"]["status"] == "active"
    assert by_id["review-llm"]["status"] == "active"
    assert by_id["lint-main"]["status"] == "active"
    assert model["top"]["run_state"] == "运行中"
    assert model["top"]["progress"] == "6/32"


def test_failed_final_state_is_not_dressed_up_as_success():
    records = [{"step": 1, "node": "code", "round": None, "ok": True,
                "duration_ms": 10, "next": "analyze", "changed": {}, "issues": {}}]
    state = {
        "passed": False, "round": 3, "versions": [{"code": "def f(): pass"}],
        "code": "def f(): pass", "issues": [{"level": "Major", "description": "x",
                                             "source": "llm"}],
        "issue_counts": {"Critical": 0, "Major": 1, "Minor": 0},
        "review": "## 总结\n\nstill broken", "tests_passed": False,
        "test_cases": [{"name": "t", "status": "FAIL", "message": "boom"}],
        "test_summary": "0 通过 / 1 失败", "test_script_broken": False,
        "defect_log": [{"round": 3, "issues": [{"level": "Major", "description": "x"}]}],
    }
    model = build_model(CFG, records, state=state, meta=_meta())
    assert model["top"]["run_state"] == "未通过"
    assert model["node_by_id"]["quality-gate"]["metric"] == "未通过"
    assert model["node_by_id"]["artifact-code"]["status"] == "warn"
    assert model["node_by_id"]["artifact-review"]["status"] == "warn"
    assert model["node_by_id"]["artifact-tests"]["status"] == "warn"


def test_requirement_is_escaped_in_cards_and_side_panel():
    attack = '<img src=x onerror="alert(1)">'
    model = build_model(CFG, meta={"mode": "demo", "requirement": attack})
    out = render_workbench(CFG, meta={"mode": "demo", "requirement": attack})
    assert "&lt;img src=x onerror=" in out
    assert '<img src=x onerror=' not in out
    assert attack in model["node_by_id"]["req-input"]["detail"]


def test_app_render_entry_uses_new_workbench():
    out = render_orchestration(meta={"mode": "demo", "requirement": "测试"})
    assert "ow-shell" in out and "WORKFLOW GRAPH" not in out
    assert out.count('data-step="') == 32
