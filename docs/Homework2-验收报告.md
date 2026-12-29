# Homework 2 复盘与验收报告

> 项目：`code-review-workflow`（多 Agent 协作的代码审查工作流）  
> PPT 的最低门槛是「2–3 个 Agent + 顺序执行 + 状态共享」，本项目的实际目标不止于交一个能跑的 MVP。

## 1. 结论

仓库原有内核已经明显高于 PPT 最低要求：五个 Agent、并行审查、两道回炉、真实测试执行、PSP 度量、错误恢复、配置化流程都已具备。问题出在展示层：

- 最开始页面以统计格、执行轨迹表和流程定义表为主，缺一个“工作台”。
- v0.5 补了由 YAML + Trace 驱动的拓扑图，但对照参考的多阶段任务编排后，仍只有 5 个主节点的流程示意，节点密度、阶段感、产物上下文和交互都不够。
- v0.6 因此把主视图升级为 **任务编排工作台**：7 个阶段泳道、32 张任务卡、顶部实时遥测、右侧运行现场，以及可点开的节点详情。
- v0.7 再修正两个可读性问题：整页改为白底深字的浅色高对比主题；工作台外框从 704px 收紧到 560px，右侧运行现场默认收起为抽屉，把宽度让给画布，默认适应比例由约 50% 提高到约 67%，每张任务卡同步放大。
- v0.9 做减法：v0.8 的拖拽 / 平移 / 缩放交互被判定为不稳定且容易造成布局错乱，已全部移除；当前是**只读静态编排视图**——自动适配一次后节点与连线位置固定，只保留点击节点看详情和右侧运行现场开关。

需要说清楚：32 张卡是阶段、子步骤、工具调用、状态字段和产物的**工作分解**，不是 32 个独立 Agent；其中只有编码 / 审查 / 规范检查 / 修复 / 测试是真正的 Agent，卡片上的 `AGENT / TOOL / RULE / STATE / ARTIFACT` 标签明确标了身份。工作台里的每个数字都来自本次 Trace 与最终 State，没有摆假节点凑密度。

### 1.1 诚信与真实性边界

- **没有复制他人项目的代码、素材、数据或文案。** 参考的只是“泳道分区、卡片、工作视图”这种通用的任务编排界面形态；实现全部由本仓库的 HTML / CSS / JS 与 Python 重新编写。
- **不虚报 Agent 数量。** 自主 Agent 仍是 5 个；合并函数、AST 工具、子进程执行器、状态字段、报告产物都按真实身份标注，不叫 Agent。
- **不伪造运行结果。** 节点状态、耗时、版本数、问题数、测试通过数和回边是否点亮全部从本次 Trace / State 计算；界面在未运行时就是 0/32，不会假装已经成功。
- **离线演示明确标注。** 离线模式只替换 LLM Agent 为确定性桩，`WorkflowEngine`、同一份 YAML、真实的 `CodeRunner` 测试子进程保持不变，状态栏明确显示“离线演示”。
- **真实 LLM 证据单独留档。** [安全除法真实运行样例](../examples/sample-run-safe-divide.md) 是一次真实调用结果；同时写明通过 = 无 Critical / Major，仍有 3 条非阻塞 Minor，没有夸大成“零缺陷”。
- **失败与边界公开。** 报告第 5 节保留已知限制；测试脚本错误、解析降级、未通过终态都不会被视觉粉饰。

![离线演示完成后的任务编排工作台](screenshots/workflow-demo-complete.png)

点击任务卡可以查看它实际读写什么、为什么处在这个状态：

![任务节点详情抽屉](screenshots/workflow-node-detail.png)

## 2. 对照 PPT：最低门槛与当前实现

| PPT 要求 | 当前实现 | 可直接核查的证据 |
| --- | --- | --- |
| 至少 2 个 Agent 协作完成完整流程 | 五个职责分离的 Agent：编码、审查、规范检查、修复、测试；另有并行合并函数与代码执行工具，不把它们冒充 Agent | `agents/`；`config/workflow.yaml` |
| Agent 间消息传递或状态共享 | 共享同一份状态字典（`requirement / code / issues / round / tests / defect_log` 等）；并行分支用深拷贝隔离，再由 `merge_issues` 汇总问题并重算放行判定 | `workflow/engine.py`、`agents/aggregator.py`、`Design.md` 第 6、8 节 |
| 基本流程控制：顺序执行 | 引擎按 YAML 的 `next` 顺序调度，无需把流程写死在 Python 里 | `config/workflow.yaml`、`workflow/engine.py` |
| 推荐：条件分支 | 审查不通过且轮次未满才去修复，否则去测试；测试失败且脚本自身无错才回炉 | YAML 中两处 `next` 条件列表；`tests/test_review_loop.py` |
| 推荐：循环 / 回炉 | 两道独立回环：`analyze → fix → analyze` 与 `test → fix → analyze → test`；最多 3 轮，并有全局步数上限 | `python main.py --mock` 三轮轨迹 |
| 推荐：并行执行 | `review` 与 `lint` 同属 `analyze` 并行容器，各自状态隔离，结束后合并 | `tests/test_parallel.py`；编排图中 `analyze` 容器内的两个分支 |
| 推荐：可视化 Workflow 编排 | **v0.9 只读工作台**：7 个阶段、32 张真实任务卡、顶部遥测、右侧运行产物 / 工具、固定布局与节点详情；**v0.5 通用拓扑图**仍保留，可从任意 YAML 自动推导 | `ui/workbench.py`、`ui/workbench.css`、`ui/workbench.js`、`ui/graph.py`、[初始视图](screenshots/workflow-initial.png)、[完成视图](screenshots/workflow-demo-complete.png)、[节点详情](screenshots/workflow-node-detail.png) |
| 推荐：执行日志与状态追踪 | 每次运行写入 `trace.jsonl` 与 `report.md`；界面按 trace 增量刷新 | `workflow/trace.py`；[真实运行样例](../examples/sample-run-safe-divide.md) |
| 推荐：错误处理与恢复 | 节点级重试、可配的 `abort / skip / goto` 失败策略、受限表达式求值、步数上限 | `workflow/engine.py`、`workflow/expr.py`、`tests/test_engine_safety.py` |
| 复用项目 1 | 复用代码解析与子进程执行能力，接成审查前的事实采集和测试的真实执行；`reporter.py` 仍未接入主流程 | `agents/parser.py`、`agents/tools.py`、`agents/inspector.py`、`agents/tester.py` |
| 文档：README / Design.md | 两份文档均维护；另有 CHANGELOG 说明每次为什么改、测试结果如何 | `README.md`、`Design.md`、`CHANGELOG.md` |

## 3. 本次实际运行结果

### 3.1 自动化测试

```powershell
.\venv\Scripts\python.exe -m pytest tests/ -q
```

结果：**221 passed**。其中 v0.6 新增 8 条工作台回归：32 节点 / 7 泳道清单、全部卡片在各自泳道内且连线不越界、真实 State / Trace 指标、HTML 实时区域完整、运行中并行审查状态、失败终态不被粉饰、需求内容转义、界面入口切换到新工作台。此前 v0.5 新增 11 条（10 条实时编排图 + 1 条统计格压缩）。LLM 调用在单测里用桩替换，不消耗密钥额度。

### 3.2 离线全流程

```powershell
.\venv\Scripts\python.exe main.py --mock
```

实际结果：

- `python verify.py` 独立复核 `"ok": true`：5 个 Agent、YAML 6 个目标节点、`analyze` 含 `review / lint` 两分支、3 轮、3 个代码版本、审查与测试两种回炉均触发、14 条 Trace、4 个用例全过；
- 审查 3 轮，`passed = True`；
- 主轨迹 8 步，加 6 条并行分支记录，共 14 条节点记录；
- 代码版本 3 个；最终测试 **4 通过 / 0 失败**；
- 同时走过“审查打回”和“测试打回”两种回环；
- 测试执行走真实子进程，不是预制动画。

### 3.3 真实 LLM 运行

```powershell
.\venv\Scripts\python.exe main.py --trace-dir runs
```

本次实际结果：

- 需求：用 Python 写一个安全的除法函数，需要处理除数为零的情况；
- 1 轮即通过，审查 0 Critical / 0 Major / 3 Minor；
- 生成 18 个真实用例并实际执行，**18 通过 / 0 失败**；
- 总耗时约 5.7 秒，产出一个代码版本；
- 报告已留档为 [sample-run-safe-divide.md](../examples/sample-run-safe-divide.md)。

这里需要如实说明：通过表示没有阻塞级问题（Critical / Major），不表示没有任何改进项。3 个 Minor 是特殊浮点值、极小除数与类型别名注释等非阻塞建议；因此 PSP 的“遗留缺陷”计 3、“修复率”显示 0%，并不是流程失败。离线演示与真实运行的差异只在 Agent 实现，配置和引擎是同一份。

### 3.4 界面实测

真实用浏览器打开 `ui/app.py`，浅色高对比界面下勾选「离线演示（不调用 LLM）」并运行后，页面显示“演示通过”、3/3 轮、无阻断、1 条建议、4/4 测试、32/32 任务、14 条 Trace。工作台实测：

- 工作台外框高 560px，默认约 67% 适应画布，任务卡不再被缩在一个过大的空框里；
- 右侧运行现场默认收起为“运行现场”页签，点击后悬浮展开，不挤压或缩小画布；
- 白色卡片配深色标题、浅色阶段泳道、蓝色实际路径与琥珀色回炉虚线，投影和截图下均可读；
- 7 个阶段泳道、32 张任务卡全部渲染，卡片按 `AGENT / TOOL / RULE / STATE / ARTIFACT` 着色与标记；
- 审查回炉 `质量闸门 → 问题单注入`、新版再审 `轮次预算 → 审查 Agent`、测试失败回炉 `测试归因 → 问题单注入` 三条回边在本次真实触发后以琥珀色虚线高亮；
- 顶部遥测、右侧运行现场（需求 29 字、最终代码 12 行 / 3 版、审查 0 阻断 1 建议、测试 4/4、轨迹 14 条、4 个本地工具）全部同步；
- 画布为只读静态视图：节点、阶段和连线位置固定，没有拖拽 / 平移 / 缩放控件，不会因误操作而错乱；
- 点击“编码 Agent”弹出详情，显示 `<0.1ms`、3 个代码版本与 12 行 / 1 函数；
- 运行完成后 Gradio 流式更新仍保持当前总览，不需要手动刷新页面。

## 4. 比最低门槛多做了什么

| 评分维度（PPT） | 超出最低门槛的设计 |
| --- | --- |
| 流程完整性 40% | 不是“编码 → 审查 → 修复”演示桩，而是带真实执行验证的闭环：审查看静态语义，测试看运行结果；测试脚本自身的错误与被测代码 bug 做了责任区分，避免让代码白背锅 |
| Agent 协作 30% | 结构化问题列表与等级判定；并行分支深拷贝隔离、结果合并；修复后写回共享状态；缺陷生命周期与修复轮次可追踪 |
| 可扩展性 20% | 顺序、条件、并行、重试与失败策略均在 YAML；换整套 Agent 只换注册表；通用拓扑图 `ui/graph.py` 从任意 YAML 推导；工作台是代码审查领域的精细任务视图，二者分工明确 |
| 文档 10% | README 的使用说明、Design 的架构与取舍、CHANGELOG 的迭代证据，加上本报告的逐项对照与运行结果 |

## 5. 已知限制

以下问题是实现边界，不应在答辩时夸大：

- 修复 Agent 目前整体重写代码，尚未做到按 issue 精确定位到函数级修改。
- 并行节点不支持嵌套；当前只有一层并行容器。
- 测试执行器只支持 `test_` 函数配 `assert`，不支持 pytest fixture / 参数化。
- `reporter.py` 尚未接入主流程。
- 任务编排工作台的 32 节点布局是针对当前代码审查流程维护的领域视图；新增完全不同的流程时应更新布局映射，或使用通用 `ui/graph.py`。
- 通用拓扑图对“一列一个主节点”的线性 / 分支 / 回边结构有清晰布局，但复杂任意有向图没有通用碰撞优化。
- 真实 LLM 的输出有随机性；上面的真实运行结果是一次具体证据，可重复的基线是 `--mock` 与 221 条测试。

## 6. 复现步骤

```powershell
cd code-review-workflow

# 1）测试，不需要密钥
.\venv\Scripts\python.exe -m pytest tests/ -q

# 2）AI / 老师一键验收：真实引擎 + 真实测试子进程，输出 JSON 事实
.\venv\Scripts\python.exe verify.py

# 3）离线全流程，不需要密钥
.\venv\Scripts\python.exe main.py --mock

# 4）真实 LLM，需要 .env 中的 OPENAI_API_KEY
.\venv\Scripts\python.exe main.py

# 5）界面，浏览器打开 http://127.0.0.1:7860
.\venv\Scripts\python.exe ui\app.py
```

没有密钥时，直接勾选界面上的「离线演示（不调用 LLM）」，需求框留空即可运行。

## 7. 一分钟演示视频脚本（可选）

1. **0–8 秒：问题与定位。** 屏幕上放待运行的编排图：编码 → 并行审查 → 修复 → 测试，并指出两条回边。
2. **8–20 秒：一键离线演示。** 勾选离线演示、点击运行，不展示任何密钥，空需求使用内置示例。
3. **20–36 秒：讲清协作。** 指出 `analyze` 内审查与规范检查并行；随后代码先因审查 Major 回炉，再因测试失败回炉。
4. **36–50 秒：给结果证据。** 展示 3 轮、3 个版本、4/4 测试通过；指出绿色节点与蓝色回边来自本次 trace，不是静态图。
5. **50–60 秒：收束。** 说明同一份 YAML 既能用桩 Agent 离线跑，也能在 `.env` 配好后调用真实 LLM；221 条测试和不依赖密钥的可复现性是交付底气。
