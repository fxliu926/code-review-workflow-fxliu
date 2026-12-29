"""实时编排图的回归测试。

这和 test_ui_render.py 里的执行轨迹表是两层：表回答“每一步做了什么”，
图回答“它们在同一条流程里的什么位置、哪些边真的走过、现在跑到了哪”。
这里锁住四类行为：拓扑由 YAML 推导、分支被画进并行容器、回边使用轨迹高亮、
运行中与失败态能被正确标出。
"""
import html
from pathlib import Path

import yaml

from agents.mock import build_mock_registry
from ui.graph import render_graph

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "workflow.yaml").read_text(encoding="utf-8"))


def _rec(node, step=1, ok=True, nxt="done", round_no=1, duration=1.0):
    return {"step": step, "node": node, "round": round_no, "ok": ok,
            "duration_ms": duration, "next": nxt, "error": None}


def _mock_records():
    """三轮完整轨迹，含并行分支和两种回炉。"""
    return [
        _rec("code", 1, nxt="analyze", round_no=None),
        _rec("analyze/review", 2, nxt="analyze", round_no=1),
        _rec("analyze/lint", 2, nxt="analyze", round_no=1),
        _rec("analyze", 2, nxt="fix", round_no=1),
        _rec("fix", 3, nxt="analyze", round_no=1),
        _rec("analyze/review", 4, nxt="analyze", round_no=2),
        _rec("analyze/lint", 4, nxt="analyze", round_no=2),
        _rec("analyze", 4, nxt="test", round_no=2),
        _rec("test", 5, nxt="fix", round_no=2),
        _rec("fix", 6, nxt="analyze", round_no=2),
        _rec("analyze/review", 7, nxt="analyze", round_no=3),
        _rec("analyze/lint", 7, nxt="analyze", round_no=3),
        _rec("analyze", 7, nxt="test", round_no=3),
        _rec("test", 8, nxt="done", round_no=3),
    ]


def test_static_graph_comes_from_current_yaml():
    out = render_graph(CFG)
    for node in ("code", "analyze", "analyze/review", "analyze/lint",
                 "fix", "test", "done"):
        assert f'data-node="{node}"' in out, f"缺少节点 {node}"
    assert out.count("data-src=") == 6, "当前 YAML 有 6 条主流程跳转"
    assert 'data-node="code" data-status="idle"' in out
    assert "WORKFLOW GRAPH" in out and "等待运行" in out
    text = html.unescape(out)
    assert "when not passed and round &lt; 3" not in text  # 已反转义，下面才是原文
    assert "when not passed and round < 3" in text
    assert "when not get('tests_passed', False)" in text


def test_branches_are_rendered_inside_the_parallel_container():
    out = render_graph(CFG)
    container_start = out.index('data-node="analyze"')
    container_end = out.index('class="wf-node is-idle" data-node="fix"')
    block = out[container_start:container_end]
    assert 'data-node="analyze/review"' in block
    assert 'data-node="analyze/lint"' in block
    assert "并行审查" in block and "规范检查" in block


def test_finished_run_highlights_nodes_and_both_loops():
    records = _mock_records()
    out = render_graph(CFG, records, state={"passed": True})
    for node in ("code", "analyze", "fix", "test", "done"):
        assert f'data-node="{node}" data-status="done"' in out
    assert 'data-node="analyze/review" data-status="done"' in out
    assert 'data-node="analyze/lint" data-status="done"' in out
    assert 'data-src="fix" data-tgt="analyze" data-used="2"' in out
    assert 'data-src="test" data-tgt="fix" data-used="1"' in out
    assert 'data-src="analyze" data-tgt="test" data-used="2"' in out
    assert 'data-src="test" data-tgt="done" data-used="1"' in out
    assert 'data-src="fix" data-tgt="analyze" data-used="2"' in out
    assert "本次运行 · 14 条节点记录" in out


def test_running_state_marks_next_node_and_branches_active():
    out = render_graph(CFG, [_rec("code", nxt="analyze", round_no=None)], running=True)
    assert 'data-node="code" data-status="done"' in out
    assert 'data-node="analyze" data-status="active"' in out
    assert 'data-node="analyze/review" data-status="active"' in out
    assert 'data-node="analyze/lint" data-status="active"' in out
    assert 'data-node="done" data-status="idle"' in out
    assert "实时运行中" in out


def test_initial_running_state_marks_start_node_active():
    out = render_graph(CFG, [], running=True)
    assert 'data-node="code" data-status="active"' in out
    assert 'data-node="fix" data-status="idle"' in out


def test_failed_node_and_terminal_result_are_visible():
    out = render_graph(CFG, [_rec("test", ok=False, nxt="abort")])
    assert 'data-node="test" data-status="failed"' in out
    assert 'data-node="done" data-status="idle"' in out

    finished = render_graph(CFG, _mock_records(), state={"passed": False})
    assert 'data-node="done" data-status="failed"' in finished


def test_unknown_yaml_nodes_still_render_and_unsafe_ids_are_escaped():
    cfg = {"start": "a", "nodes": [
        {"id": "a<b", "agent": "custom", "next": "done"},
    ]}
    out = render_graph(cfg)
    assert 'data-node="a&lt;b"' in out
    assert "<b>" not in out
    assert "custom" in out
    assert "done" in out


def test_linear_config_gets_its_own_topology_without_hardcoded_nodes():
    cfg = {"start": "first", "nodes": [
        {"id": "first", "agent": "one", "next": "second"},
        {"id": "second", "agent": "two", "next": "done"},
    ]}
    out = render_graph(cfg)
    assert 'data-node="first"' in out and 'data-node="second"' in out
    assert 'data-node="code"' not in out
    assert out.count("data-src=") == 2


def test_empty_config_returns_a_hint_instead_of_crashing():
    assert "还没有可渲染" in render_graph({})


def test_mock_registry_is_shared_by_cli_and_ui():
    """main 与界面用同一份离线注册表，避免两处 Agent 列表漂移。"""
    registry = build_mock_registry()
    assert set(registry) == {"coder", "reviewer", "linter", "fixer",
                             "tester", "merge_issues"}
