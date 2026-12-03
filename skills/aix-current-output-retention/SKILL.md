---
name: aix-current-output-retention
description: "Score with aiXdecision how valuable a recent tool output is to retain during context compaction (用 aiXdecision 评估压缩上下文时当前工具输出的保留价值)."
license: Apache-2.0
---

# Current output retention

[简体中文](#当前输出保留)

Use before compacting agent context to rate how important a tool output is for the unfinished goal (`0: drop`, `1: background`, `2: supporting`, `3: critical`). Keep mandatory constraints and receipts pinned in host logic.

## Evidence fields

Read `user_request.data.goal`, `state_snapshot.data.already_known`, and `command_result.data.current_output` before the `current_output_retention` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `context.before_compact_output` to the tool preparing compaction candidates. The `PostToolUse` hook records the retention level and distribution.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `0` (`drop`) | Output only reports dashboard colors and static asset sizes |
| [B](assets/trajectory-b.json) | `3` (`critical`) | Output directly identifies the startup failure cause and location |

Read `score` and `probabilities` from the `name=current_output_retention` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 当前输出保留

准备压缩 Agent 上下文，需要判断刚收到的工具输出是否值得保留时调用这个判断。结合分布安排上下文保留，用户约束和必留回执由宿主规则固定管理。

## 从轨迹取证

读取判断节点 `current_output_retention` 之前最近的 `user_request.data.goal`、`state_snapshot.data.already_known`、`command_result.data.current_output`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，将 `context.before_compact_output` 绑定到准备摘要候选的工具。Hook 在 `PostToolUse` 读入证据并按调用和工作树记录保留等级。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `0` | 输出只涉及仪表盘配色和静态资源大小 |
| [B](assets/trajectory-b.json) | `3` | 输出直接给出启动失败原因和位置 |

从 `answers` 读取 `name=current_output_retention` 的 `score` 和 `probabilities`（等级 0–3 依次为 `drop`、`background`、`supporting`、`critical`）。对照预期存放在 [expected.json](assets/expected.json)。
