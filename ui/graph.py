"""把 YAML 流程和本次 trace 渲染成一张可读的实时编排图。

这张图不是 README 里那张写死的示意图：节点、并行分支、条件跳转和回边都
从 `config/workflow.yaml` 推导。改 YAML 后刷新页面，图的拓扑会跟着变；
同一次运行的轨迹则决定节点状态、执行次数和哪些边真的被走过。

输出是纯 HTML + inline SVG，不依赖前端框架，也不引入额外绘图库。
"""
from __future__ import annotations

import html
from collections import Counter, defaultdict
from math import hypot

# 当前流程的展示文案。未知节点会退回 YAML 里的 id / agent，不影响渲染。
NODE_META = {
    "code": ("编码 Agent", "理解需求 · 生成首版实现"),
    "analyze": ("并行审查", "并发执行 · 汇总后统一判定"),
    "analyze/review": ("审查 Agent", "LLM · 语义缺陷"),
    "analyze/lint": ("规范检查", "本地规则 · 零 token"),
    "review": ("审查 Agent", "LLM · 语义缺陷"),
    "lint": ("规范检查", "本地规则 · 零 token"),
    "fix": ("修复 Agent", "带着问题列表回炉重写"),
    "test": ("测试 Agent", "生成用例 · 真实执行"),
    "done": ("交付", "DONE"),
}

# 把具体表达式压缩成边上的短标签；完整条件放在 SVG 的悬浮提示里。
EDGE_LABELS = {
    ("analyze", "fix"): "未通过",
    ("analyze", "test"): "通过",
    ("test", "fix"): "失败",
    ("test", "done"): "通过",
    ("fix", "analyze"): "修订",
}

MARGIN = 38
GAP = 66
CENTER_Y = 160
NORMAL_W, NORMAL_H = 148, 92
CONTAINER_W = 232
DONE_W, DONE_H = 96, 56
BRANCH_H, BRANCH_GAP = 46, 8


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _outgoing(spec: dict):
    """产出 (目标, 完整条件, 是否来自条件列表)。"""
    raw = spec.get("next", "done")
    if isinstance(raw, list):
        for cond in raw:
            if isinstance(cond, dict) and "goto" in cond:
                yield cond["goto"], cond.get("when"), True
    else:
        yield raw or "done", None, False


def _condition_label(src: str, tgt: str, when, conditional: bool) -> str:
    hint = EDGE_LABELS.get((src, tgt))
    if hint:
        return hint
    if not conditional:
        return ""
    if not when:
        return "否则"
    compact = " ".join(str(when).split())
    return compact if len(compact) <= 12 else compact[:11] + "…"


def _topology(config: dict):
    specs = [s for s in (config.get("nodes") or [])
             if isinstance(s, dict) and s.get("id")]
    by_id = {s["id"]: s for s in specs}

    # 并行分支不是独立的主流程节点，它们会画进并行容器内部。
    branch_parent = {}
    for spec in specs:
        for branch in spec.get("parallel") or []:
            branch_parent[branch] = spec["id"]

    top = [s for s in specs
           if s["id"] not in branch_parent and s["id"] != "done"]
    index = {s["id"]: i for i, s in enumerate(top)}

    # 根据“配置顺序 + 跳转方向”求分层：普通跳转让目标在右边，
    # 回边让来源在右边。当前图会得到 code → analyze → fix → test → done。
    layer = {s["id"]: 0 for s in top}
    for _ in range(max(1, len(top))):
        changed = False
        for spec in top:
            src = spec["id"]
            for tgt, _when, _conditional in _outgoing(spec):
                if tgt not in layer:
                    continue
                if index[src] < index[tgt]:
                    need = layer[src] + 1
                    if layer[tgt] < need:
                        layer[tgt] = need
                        changed = True
                elif index[src] > index[tgt]:
                    need = layer[tgt] + 1
                    if layer[src] < need:
                        layer[src] = need
                        changed = True
        if not changed:
            break

    ordered = sorted({layer[s["id"]] for s in top})
    remap = {value: pos for pos, value in enumerate(ordered)}
    for node_id in layer:
        layer[node_id] = remap[layer[node_id]]

    edges = []
    for spec in top:
        src = spec["id"]
        for tgt, when, conditional in _outgoing(spec):
            if tgt != "done" and tgt not in layer:
                continue
            edges.append({
                "src": src,
                "tgt": tgt,
                "when": when,
                "label": _condition_label(src, tgt, when, conditional),
            })

    return specs, by_id, branch_parent, top, layer, edges


def _container_height(branch_count: int) -> int:
    count = max(1, branch_count)
    return 66 + count * BRANCH_H + max(0, count - 1) * BRANCH_GAP + 14


def _layout(config: dict):
    specs, by_id, branch_parent, top, layer, edges = _topology(config)
    schema = {"specs": specs, "by_id": by_id, "branch_parent": branch_parent,
              "top": top, "edges": edges, "nodes": {}, "branches": {}}
    if not top:
        return schema, 0, 0

    # done 永远放在最右侧一列。
    done_layer = max(layer.values()) + 1
    columns = defaultdict(list)
    for spec in top:
        columns[layer[spec["id"]]].append(spec)
    columns[done_layer] = [{"id": "done", "virtual": True}]
    col_ids = sorted(columns)

    cursor = MARGIN
    for col_pos, key in enumerate(col_ids):
        items = columns[key]
        widths = []
        for spec in items:
            if spec["id"] == "done":
                widths.append(DONE_W)
            elif spec.get("parallel"):
                widths.append(CONTAINER_W)
            else:
                widths.append(NORMAL_W)
        col_w = max(widths)
        center_x = cursor + col_w / 2
        for spec, width in zip(items, widths):
            node_id = spec["id"]
            if node_id == "done":
                height = DONE_H
            elif spec.get("parallel"):
                height = _container_height(len(spec.get("parallel") or []))
            else:
                height = NORMAL_H
            geo = {
                "id": node_id, "spec": spec, "x": center_x - width / 2,
                "y": CENTER_Y - height / 2, "w": width, "h": height,
                "cx": center_x, "cy": CENTER_Y,
                "col": col_pos, "col_key": key,
            }
            schema["nodes"][node_id] = geo

            if spec.get("parallel"):
                bx = geo["x"] + 12
                bw = geo["w"] - 24
                first_y = geo["y"] + 66
                for i, branch_id in enumerate(spec.get("parallel") or []):
                    schema["branches"][f"{node_id}/{branch_id}"] = {
                        "id": f"{node_id}/{branch_id}",
                        "branch_id": branch_id,
                        "parent": node_id,
                        "spec": by_id.get(branch_id, {}),
                        "x": bx, "y": first_y + i * (BRANCH_H + BRANCH_GAP),
                        "w": bw, "h": BRANCH_H,
                    }
        cursor += col_w + GAP

    return schema, cursor - GAP + MARGIN, col_ids


def _active_nodes(records: list, running: bool, start: str) -> set:
    if not running:
        return set()
    top_records = [r for r in records if "/" not in r.get("node", "")]
    if not top_records:
        return {start} if start else set()
    target = top_records[-1].get("next")
    return {target} if target and target not in ("done", "abort") else set()


def _node_status(node_id: str, recs: list, active: set, branch: bool = False) -> str:
    if branch:
        return "active" if active else ("done" if recs and recs[-1].get("ok")
                                        else ("failed" if recs else "idle"))
    if node_id in active:
        return "active"
    if recs:
        return "done" if recs[-1].get("ok") else "failed"
    return "idle"


def _duration(ms: float) -> str:
    if ms < 0.1:
        return "<0.1ms"
    if ms < 100:
        return f"{ms:.1f}ms"
    return f"{ms / 1000:.2f}s"


def _metric(recs: list, status: str, node_id: str) -> str:
    if node_id == "done":
        return "已交付" if status == "done" else ("未达标" if status == "failed" else "")
    if status == "active":
        return "执行中…"
    if not recs:
        return "待执行"
    last = recs[-1]
    text = f"×{len(recs)} · {_duration(last.get('duration_ms', 0))}"
    if last.get("round"):
        text += f" · R{last['round']}"
    return text


def _status_text(status: str) -> str:
    return {"done": "已完成", "active": "执行中", "failed": "失败",
            "idle": "待执行"}.get(status, status)


def _render_node(geo: dict, recs: list, status: str, node_id: str, spec: dict,
                 all_records: list = None) -> str:
    label, sub = NODE_META.get(node_id, (node_id, spec.get("agent", "工作流节点")))
    x, y, w, h = geo["x"], geo["y"], geo["w"], geo["h"]
    metric = _metric(recs, status, node_id)
    tip = f"{label} · {_status_text(status)}"
    if recs:
        tip += f" · 已执行 {len(recs)} 次"

    if node_id == "done":
        return (
            f'<g class="wf-node is-{status} wf-terminal" data-node="done" '
            f'data-status="{status}">'
            f"<title>{_esc(tip)}</title>"
            f'<rect class="wf-box" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
            f'height="{h:.1f}" rx="28"/>'
            f'<circle class="wf-dot" cx="{x + 19:.1f}" cy="{y + h / 2:.1f}" r="3.6"/>'
            f'<text class="wf-title" x="{geo["cx"] + 7:.1f}" y="{y + 27:.1f}" '
            f'text-anchor="middle">{_esc(label)}</text>'
            f'<text class="wf-sub" x="{geo["cx"] + 7:.1f}" y="{y + 43:.1f}" '
            f'text-anchor="middle">DONE</text>'
            "</g>"
        )

    if spec.get("parallel"):
        parts = [
            f'<g class="wf-node is-{status} wf-container" data-node="{_esc(node_id)}" '
            f'data-status="{status}">',
            f"<title>{_esc(tip)}</title>",
            f'<rect class="wf-box" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
            f'height="{h:.1f}" rx="11"/>',
            f'<text class="wf-id" x="{x + 14:.1f}" y="{y + 17:.1f}">{_esc(node_id)}</text>',
            f'<text class="wf-count" x="{x + w - 25:.1f}" y="{y + 17:.1f}" '
            f'text-anchor="end">{("×" + str(len(recs))) if recs else ""}</text>',
            f'<circle class="wf-dot" cx="{x + w - 14:.1f}" cy="{y + 13:.1f}" r="3.6"/>',
            f'<text class="wf-title" x="{x + 14:.1f}" y="{y + 38:.1f}">{_esc(label)}</text>',
            f'<text class="wf-sub" x="{x + 14:.1f}" y="{y + 55:.1f}">{_esc(sub)}</text>',
        ]
        for branch_id in spec.get("parallel") or []:
            key = f"{node_id}/{branch_id}"
            bgeo = _branch_geometry(spec, geo, branch_id)
            branch_recs = [r for r in (all_records or []) if r.get("node") == key]
            bstatus = _node_status(key, branch_recs,
                                   {node_id} if status == "active" else set(), branch=True)
            blabel, bsub = NODE_META.get(key, (branch_id, "并行分支"))
            btip = f"{blabel} · {_status_text(bstatus)}"
            if branch_recs:
                btip += f" · 已执行 {len(branch_recs)} 次"
            parts += [
                f'<g class="wf-branch is-{bstatus}" data-node="{_esc(key)}" '
                f'data-status="{bstatus}">',
                f"<title>{_esc(btip)}</title>",
                f'<rect x="{bgeo["x"]:.1f}" y="{bgeo["y"]:.1f}" width="{bgeo["w"]:.1f}" '
                f'height="{bgeo["h"]:.1f}" rx="7"/>',
                f'<circle class="wf-dot" cx="{bgeo["x"] + 13:.1f}" '
                f'cy="{bgeo["y"] + 16:.1f}" r="3.2"/>',
                f'<text class="wf-branch-title" x="{bgeo["x"] + 23:.1f}" '
                f'y="{bgeo["y"] + 20:.1f}">{_esc(blabel)}</text>',
                f'<text class="wf-sub" x="{bgeo["x"] + 23:.1f}" '
                f'y="{bgeo["y"] + 35:.1f}">{_esc(bsub)}</text>',
            ]
            if branch_recs:
                parts.append(
                    f'<text class="wf-count" x="{bgeo["x"] + bgeo["w"] - 9:.1f}" '
                    f'y="{bgeo["y"] + 20:.1f}" text-anchor="end">×{len(branch_recs)}</text>'
                )
            parts.append("</g>")
        parts.append("</g>")
        return "".join(parts)

    return (
        f'<g class="wf-node is-{status}" data-node="{_esc(node_id)}" data-status="{status}">'
        f"<title>{_esc(tip)}</title>"
        f'<rect class="wf-box" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
        f'height="{h:.1f}" rx="11"/>'
        f'<text class="wf-id" x="{x + 14:.1f}" y="{y + 17:.1f}">{_esc(node_id)}</text>'
        f'<circle class="wf-dot" cx="{x + w - 14:.1f}" cy="{y + 13:.1f}" r="3.6"/>'
        f'<text class="wf-title" x="{x + 14:.1f}" y="{y + 40:.1f}">{_esc(label)}</text>'
        f'<text class="wf-sub" x="{x + 14:.1f}" y="{y + 58:.1f}">{_esc(sub)}</text>'
        f'<text class="wf-metric" x="{x + 14:.1f}" y="{y + 78:.1f}">{_esc(metric)}</text>'
        "</g>"
    )


def _branch_geometry(spec: dict, geo: dict, branch_id: str) -> dict:
    branches = spec.get("parallel") or []
    i = branches.index(branch_id)
    return {
        "x": geo["x"] + 12,
        "y": geo["y"] + 66 + i * (BRANCH_H + BRANCH_GAP),
        "w": geo["w"] - 24,
        "h": BRANCH_H,
    }


def _rounded_path(points: list, radius: float = 9.0) -> str:
    pts = []
    for p in points:
        if not pts or abs(p[0] - pts[-1][0]) > 0.01 or abs(p[1] - pts[-1][1]) > 0.01:
            pts.append(p)
    if len(pts) <= 1:
        return ""
    parts = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(1, len(pts) - 1):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        nx, ny = pts[i + 1]
        l1 = hypot(cx - px, cy - py)
        l2 = hypot(nx - cx, ny - cy)
        if not l1 or not l2:
            continue
        r1 = min(radius, l1 / 2)
        r2 = min(radius, l2 / 2)
        ax, ay = cx - (cx - px) / l1 * r1, cy - (cy - py) / l1 * r1
        bx, by = cx + (nx - cx) / l2 * r2, cy + (ny - cy) / l2 * r2
        parts.append(f"L {ax:.1f} {ay:.1f} Q {cx:.1f} {cy:.1f} {bx:.1f} {by:.1f}")
    parts.append(f"L {pts[-1][0]:.1f} {pts[-1][1]:.1f}")
    return " ".join(parts)


def _text_units(text: str) -> float:
    return sum(1.0 if ord(ch) < 128 else 2.0 for ch in text)


def _edge_label(text: str, x: float, center_y: float) -> str:
    if not text:
        return ""
    width = max(30.0, _text_units(text) * 5.25 + 14)
    return (
        f'<rect class="wf-edge-label-bg" x="{x - width / 2:.1f}" '
        f'y="{center_y - 9:.1f}" width="{width:.1f}" height="18" rx="9"/>'
        f'<text class="wf-edge-label" x="{x:.1f}" y="{center_y + 4:.1f}" '
        f'text-anchor="middle">{_esc(text)}</text>'
    )


def _render_edge(edge: dict, schema: dict, used: int, skip_index: int,
                 back_index: int, max_bottom: float) -> tuple[str, float, int]:
    nodes = schema["nodes"]
    src = nodes.get(edge["src"])
    tgt = nodes.get(edge["tgt"])
    if not src or not tgt:
        return "", max_bottom, 0.0

    src_col = src["col"]
    tgt_col = tgt["col"]
    backward = tgt_col <= src_col
    classes = ["wf-edge-group"]
    if backward:
        classes.append("is-back")
    if used:
        classes.append("is-used")
    cls = " ".join(classes)

    title = f"{edge['src']} → {edge['tgt']}"
    if edge.get("when"):
        title += f" · when {edge['when']}"
    title += f" · 本次经过 {used} 次" if used else " · 本次未经过"

    if backward:
        channel_y = max_bottom + 26 + back_index * 42
        points = [
            (src["cx"], src["y"] + src["h"]),
            (src["cx"], channel_y),
            (tgt["cx"], channel_y),
            (tgt["cx"], tgt["y"] + tgt["h"]),
        ]
        arrow = (f'{tgt["cx"]:.1f},{tgt["y"] + tgt["h"]:.1f} '
                 f'{tgt["cx"] - 5:.1f},{tgt["y"] + tgt["h"] + 8:.1f} '
                 f'{tgt["cx"] + 5:.1f},{tgt["y"] + tgt["h"] + 8:.1f}')
        label_x = (src["cx"] + tgt["cx"]) / 2
        label_cy = channel_y - 17
        new_max_bottom = max(max_bottom, channel_y)
    elif tgt_col == src_col + 1:
        points = [
            (src["x"] + src["w"], src["cy"]),
            (tgt["x"], tgt["cy"]),
        ]
        arrow = (f'{tgt["x"]:.1f},{tgt["cy"]:.1f} '
                 f'{tgt["x"] - 8:.1f},{tgt["cy"] - 4.5:.1f} '
                 f'{tgt["x"] - 8:.1f},{tgt["cy"] + 4.5:.1f}')
        label_x = (src["x"] + src["w"] + tgt["x"]) / 2
        label_cy = src["cy"] - 21
        new_max_bottom = max_bottom
    else:
        # 跨列向前的边从上方绕行，避免穿过中间节点的卡片。
        top_y = 23 + skip_index * 20
        sx = src["x"] + src["w"]
        points = [
            (sx, src["cy"]),
            (sx + 16, src["cy"]),
            (sx + 16, top_y),
            (tgt["cx"], top_y),
            (tgt["cx"], tgt["y"]),
        ]
        arrow = (f'{tgt["cx"]:.1f},{tgt["y"]:.1f} '
                 f'{tgt["cx"] - 4.5:.1f},{tgt["y"] - 8:.1f} '
                 f'{tgt["cx"] + 4.5:.1f},{tgt["y"] - 8:.1f}')
        label_x = (sx + 16 + tgt["cx"]) / 2
        label_cy = top_y - 11
        new_max_bottom = max_bottom

    d = _rounded_path(points)
    # 回边的标签放在水平通道上方，宽度不受节点间距限制。
    label = (_edge_label(edge.get("label", ""), label_x, channel_y - 17)
             if backward else _edge_label(edge.get("label", ""), label_x, label_cy))
    return (
        f'<g class="{cls}" data-src="{_esc(edge["src"])}" '
        f'data-tgt="{_esc(edge["tgt"])}" data-used="{used}">'
        f"<title>{_esc(title)}</title>"
        f'<path class="wf-edge" d="{d}"/>'
        f'<polygon class="wf-arrow" points="{arrow}"/>'
        f"{label}</g>",
        new_max_bottom,
        skip_index + (1 if (not backward and tgt_col > src_col + 1) else 0),
    )


def render_graph(config: dict, records: list = None, state: dict = None,
                 running: bool = False) -> str:
    """渲染一张由 YAML + trace 驱动的 SVG 编排图。"""
    records = list(records or [])
    schema, canvas_w, _col_ids = _layout(config)
    if not schema["nodes"]:
        return '<div class="hint">流程配置里还没有可渲染的节点</div>'

    start = schema["top"][0]["id"] if schema["top"] else None
    if config.get("start") in schema["nodes"]:
        start = config["start"]
    active = _active_nodes(records, running, start)
    top_records = [r for r in records if "/" not in r.get("node", "")]

    recs_by_node = defaultdict(list)
    for item in records:
        recs_by_node[item.get("node")].append(item)

    # 记录走过的边；分支内部的 trace 是并行容器自己的子轨迹，不算主图边。
    traversed = Counter((r.get("node"), r.get("next")) for r in top_records
                        if r.get("next") not in (None, "abort"))

    max_bottom = max(geo["y"] + geo["h"] for geo in schema["nodes"].values())
    edge_parts = []
    skip_index = 0
    back_index = 0
    for edge in schema["edges"]:
        used = traversed.get((edge["src"], edge["tgt"]), 0)
        src = schema["nodes"].get(edge["src"])
        tgt = schema["nodes"].get(edge["tgt"])
        if not src or not tgt:
            continue
        backward = tgt["col"] <= src["col"]
        part, max_bottom, next_skip = _render_edge(
            edge, schema, used, skip_index, back_index, max_bottom)
        if part:
            edge_parts.append(part)
        skip_index = next_skip
        if backward:
            back_index += 1

    canvas_h = max_bottom + 42
    if not schema["edges"]:
        canvas_h = max_bottom + 30

    node_parts = []
    for node_id, geo in schema["nodes"].items():
        recs = recs_by_node.get(node_id, [])
        if node_id == "done":
            if state is not None:
                status = "done" if state.get("passed") else "failed"
            elif running and top_records and top_records[-1].get("next") == "done":
                status = "done" if top_records[-1].get("ok") else "failed"
            else:
                status = "idle"
        else:
            status = _node_status(node_id, recs, active)
        node_parts.append(_render_node(geo, recs, status, node_id, geo["spec"],
                                       all_records=records))

    if not records:
        run_text = "等待运行"
    elif state is not None:
        run_text = f"本次运行 · {len(records)} 条节点记录"
    elif running:
        run_text = f"实时运行中 · 已记录 {len(records)} 条"
    else:
        run_text = f"已记录 {len(records)} 条节点记录"

    edge_svg = "".join(edge_parts)
    node_svg = "".join(node_parts)
    return (
        f'<div class="wf-shell" data-steps="{len(records)}">'
        f'<div class="wf-head"><span class="wf-kicker">WORKFLOW GRAPH</span>'
        f'<span class="wf-run-text">{_esc(run_text)}</span></div>'
        f'<div class="wf-scroll"><svg class="wf-canvas" viewBox="0 0 {canvas_w:.0f} {canvas_h:.0f}" '
        f'role="img" aria-label="由 YAML 与本次执行轨迹驱动的编排图">'
        f'<g class="wf-edges">{edge_svg}</g>'
        f'<g class="wf-nodes">{node_svg}</g>'
        f"</svg></div>"
        f'<div class="wf-legend">'
        f'<span><i class="wf-legend-dot is-done"></i>已完成</span>'
        f'<span><i class="wf-legend-dot is-active"></i>执行中</span>'
        f'<span><i class="wf-legend-dot is-failed"></i>失败</span>'
        f'<span><i class="wf-legend-line is-used"></i>本次走过的跳转</span>'
        f'<span><i class="wf-legend-line is-back"></i>回边 / 循环</span>'
        f'<span class="wf-legend-note">拓扑来自 config/workflow.yaml · 状态来自 trace</span>'
        f"</div></div>"
    )
