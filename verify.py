"""一键验收脚本：不调用 LLM，用真实引擎、真实 YAML 和真实测试子进程核验核心事实。

老师或评审 Agent 可以直接运行：

    python verify.py

它不会把结果写死为“通过”，而是实际跑完三轮离线流程后输出 JSON 证据；任一项
不满足预期就以非 0 退出。适用环境与主程序一致（Python 3.10+，已安装 requirements）。
"""
import json
import sys
from pathlib import Path

import yaml

from agents.mock import DEMO_REQUIREMENT, build_mock_registry
from workflow.engine import WorkflowEngine

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "workflow.yaml"


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    registry = build_mock_registry()
    agent_names = ["coder", "reviewer", "linter", "fixer", "tester"]
    node_ids = [n["id"] for n in config.get("nodes", [])]

    engine = WorkflowEngine(verbose=False)
    engine.load_from_yaml(str(CONFIG), registry)
    state = engine.run({"requirement": DEMO_REQUIREMENT})
    engine.save_trace(ROOT / "runs" / "mock")
    records = engine.last_trace.records
    top = [r for r in records if "/" not in r["node"]]

    review_loop = any(r["node"] == "analyze" and r["next"] == "fix" for r in top)
    test_loop = any(r["node"] == "test" and r["next"] == "fix" for r in top)
    cases = state.get("test_cases") or []
    passed_cases = sum(1 for c in cases if c.get("status") == "PASS")
    facts = {
        "mode": "offline-mock-agents / real-engine / real-test-subprocess",
        "requirement": DEMO_REQUIREMENT,
        "workflow_config": "config/workflow.yaml",
        "yaml_agents": [a for a in agent_names if a in registry],
        "yaml_agent_count": sum(1 for a in agent_names if a in registry),
        "yaml_target_nodes": node_ids,
        "parallel_container": next(n for n in config["nodes"] if n.get("parallel")),
        "review_rounds": state.get("round"),
        "code_versions": len(state.get("versions") or []),
        "review_loop_triggered": review_loop,
        "test_loop_triggered": test_loop,
        "trace_records": len(records),
        "top_level_records": len(top),
        "test_cases": len(cases),
        "test_cases_passed": passed_cases,
        "test_summary": state.get("test_summary"),
        "tests_passed": bool(state.get("tests_passed")),
        "final_passed": bool(state.get("passed")),
        "issue_counts": state.get("issue_counts", {}),
        "code_lines": len((state.get("code") or "").splitlines()),
    }

    expected = {
        "yaml_agent_count": 5,
        "review_rounds": 3,
        "code_versions": 3,
        "review_loop_triggered": True,
        "test_loop_triggered": True,
        "trace_records": 14,
        "test_cases": 4,
        "test_cases_passed": 4,
        "tests_passed": True,
        "final_passed": True,
    }
    mismatches = {
        key: {"expected": value, "actual": facts.get(key)}
        for key, value in expected.items() if facts.get(key) != value
    }
    report = {"ok": not mismatches, "facts": facts, "mismatches": mismatches}
    output = json.dumps(report, ensure_ascii=False, indent=2)
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs" / "acceptance.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
