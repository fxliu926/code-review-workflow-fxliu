# Workflow 执行报告

- run_id：`ca07edd8`
- 开始时间：2026-12-29 19:19:35
- 总耗时：5.7s
- 节点执行次数：5
- 结果：通过（第 1 轮，正常）
- 代码版本数：1

## 执行轨迹

| # | 节点 | 轮次 | 耗时(ms) | 结果 | 状态变化 | 跳转 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `code` | - | 1385.6 | 成功 | `code` 新增 = from typing import Union\n\nNumber = Union[int, float]\n\n\n…；`versions` 新增 = list[1] | → `analyze` |
| 2 | `analyze/review` | 1 | 1909.9 | 成功 | `static` 新增 = 找到 1 个可审查单元：safe_divide；`runtime` 新增 = 运行成功（退出码 0）\nstdout:\n(无输出)；`unit_count` 新增 = 1；`round` 新增 = 1；`issues` 新增 = list[3]；`issue_counts` 新增 = dict[3]；`review` 新增 = ## 总结\n\n代码结构清晰、类型校验和除零处理完善，整体质量良好，仅有少量边界与风格层面的改进空间。\n\n## 问…；`summary` 新增 = 代码结构清晰、类型校验和除零处理完善，整体质量良好，仅有少量边界与风格层面的改进空间。；`passed` 新增 = True；`degraded` 新增 = False；`parse_errors` 新增 = list[0] | → `analyze` |
| 2 | `analyze/lint` | - | 0.4 | 成功 | `issues` 新增 = list[0]；`lint` 新增 = dict[3] | → `analyze` |
| 2 | `analyze` | 1 | 1910.6 | 成功 | `static` 新增 = 找到 1 个可审查单元：safe_divide；`runtime` 新增 = 运行成功（退出码 0）\nstdout:\n(无输出)；`unit_count` 新增 = 1；`round` 新增 = 1；`issues` 新增 = list[3]；`issue_counts` 新增 = dict[3]；`review` 新增 = ## 总结\n\n代码结构清晰、类型校验和除零处理完善，整体质量良好，仅有少量边界与风格层面的改进空间。\n\n## 问…；`summary` 新增 = 代码结构清晰、类型校验和除零处理完善，整体质量良好，仅有少量边界与风格层面的改进空间。；`passed` 新增 = True；`degraded` 新增 = False；`parse_errors` 新增 = list[0]；`lint` 新增 = dict[3]；`defect_log` 新增 = list[1] | → `test` |
| 3 | `test` | 1 | 2406.4 | 成功 | `tests` 新增 = def test_safe_divide_int_result():\n    assert safe_divide(1…；`test_cases` 新增 = list[18]；`test_summary` 新增 = 18 通过 / 0 失败；`test_output` 新增 = 运行成功（退出码 0）\nstdout:\nRESULT PASS test_safe_divide_bool_argu…；`tests_passed` 新增 = True；`test_attempts` 新增 = 1；`test_script_broken` 新增 = False；`test_note` 新增 = ；`test_contaminated` 新增 = list[0]；`test_failure` 新增 =  | → `done` |

## 单元测试

结果：18 通过 / 0 失败

| 用例 | 结果 | 说明 |
| --- | --- | --- |
| `test_safe_divide_bool_arguments` | PASS | — |
| `test_safe_divide_float_result` | PASS | — |
| `test_safe_divide_float_zero_numerator` | PASS | — |
| `test_safe_divide_int_result` | PASS | — |
| `test_safe_divide_large_numbers` | PASS | — |
| `test_safe_divide_list_arguments` | PASS | — |
| `test_safe_divide_negative_numbers` | PASS | — |
| `test_safe_divide_negative_zero_denominator` | PASS | — |
| `test_safe_divide_negative_zero_numerator` | PASS | — |
| `test_safe_divide_none_denominator` | PASS | — |
| `test_safe_divide_none_numerator` | PASS | — |
| `test_safe_divide_returns_float_type` | PASS | — |
| `test_safe_divide_small_numbers` | PASS | — |
| `test_safe_divide_string_arguments` | PASS | — |
| `test_safe_divide_zero_by_zero` | PASS | — |
| `test_safe_divide_zero_denominator_float` | PASS | — |
| `test_safe_divide_zero_denominator_int` | PASS | — |
| `test_safe_divide_zero_numerator` | PASS | — |

## PSP 度量

### Size（规模）

| 指标 | 数值 |
| --- | --- |
| 最终代码行数 | 30 行（代码 19 / 注释 3 / 空行 8） |
| 函数数 | 1 |
| 产出版本数 | 1 |
| 相对初版行数 | +0 |

### Effort（时间分布）

| 阶段 | 耗时(s) | 占比 |
| --- | --- | --- |
| 编码 | 1.39 | 24% |
| 审查 | 1.91 | 33% |
| 规范检查 | 0.00 | 0% |
| 修复 | 0.00 | 0% |
| 测试 | 2.41 | 42% |
| **合计** | **5.70** | 100% |

- 并行：各分支耗时累加 1.91s，容器实际 1.91s，节省 0%
  - 快分支耗时占比极低，本例的时间收益有限；并行的意义在于再加一个慢分支也不会拖长总时长

### Quality（缺陷）

| 指标 | 数值 |
| --- | --- |
| 发现 | 3 |
| 已修复 | 0 |
| 遗留 | 3 |
| 修复率 | 0% |
| 缺陷密度 | 15.8 / 100 行 |
| 按等级 | Minor 3 |
| 按来源 | llm 3 |

### Schedule（进度）

| 指标 | 数值 |
| --- | --- |
| 计划轮次上限 | 3 |
| 实际轮次 | 1 |
| 结论 | 在预算内（≤ 3 轮），通过 |

### 缺陷追踪

| 等级 | 发现轮次 | 修复轮次 | 存活 | 状态 | 来源 | 描述 |
| --- | --- | --- | --- | --- | --- | --- |
| Minor | 1 | — | — | 遗留 | llm | 未处理 NaN 与 Infinity 等特殊浮点值：denominator 为 float(… |
| Minor | 1 | — | — | 遗留 | llm | 类型别名 `Number = Union[int, float]` 未排除 bool，而运行… |
| Minor | 1 | — | — | 遗留 | llm | 除零判断使用 `denominator == 0`，对 -0.0 有效，但对极小值（如 1e… |

