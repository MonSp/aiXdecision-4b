---
name: aix-tool-selection
description: "Select with aiXdecision the next read-only tool that most directly obtains the missing evidence for the goal (用 aiXdecision 从可用只读工具中选择补齐证据缺口的下一步工具)."
license: Apache-2.0
---

# Next read-only tool selection

[简体中文](#下一步工具选择)

Use when available read-only tools and current observations are known and the workflow needs to pick the next tool that directly addresses the evidence gap.

## Evidence fields

Read `user_request.data.goal`, `state_snapshot.data.current_state`, and `tool_inventory.data.available_tools` before the `tool_selection` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `dispatch.select_read_tool` to the tool collecting candidate read-only tools. Map the returned `choice` ID back to the host's registered tool allowlist.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `read_job_log` | Job failure cause is still unknown; inspect the job log first |
| [B](assets/trajectory-b.json) | `read_worker_config` | Job log was already read; inspect worker retry configuration next |

Read `choice` and `probabilities` from the `name=tool_selection` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 下一步工具选择

可用工具和已知事实都已明确，需要选择能补齐当前证据的一个工具时调用这个判断。按稳定 ID 映射到宿主可用工具，核对前置条件后执行。

## 从轨迹取证

读取判断节点 `tool_selection` 之前最近的 `user_request.data.goal`、`state_snapshot.data.current_state`、`tool_inventory.data.available_tools`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，将 `dispatch.select_read_tool` 绑定到具名工具。Hook 在 `PostToolUse` 读入证据并按调用和工作树写回执；宿主核对白名单和参数前置条件后执行。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `read_job_log` | 缺少该任务的错误原因，先读具体任务日志 |
| [B](assets/trajectory-b.json) | `read_worker_config` | 日志已读，需补查运行实例的重试配置 |

从 `answers` 读取 `name=tool_selection` 的 `choice` 和 `probabilities`。对照预期存放在 [expected.json](assets/expected.json)。
