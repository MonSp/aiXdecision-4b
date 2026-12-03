---
name: aix-code-navigation
description: "Choose the next file to read from search candidates given the observed symptom and snippets using aiXdecision (用 aiXdecision 从候选搜索结果中选择优先读取的代码文件)."
license: Apache-2.0
---

# Code navigation

[简体中文](#代码导航)

Use when search returns multiple candidate locations and the workflow needs to pick one allowed file to inspect next. Match the returned `choice` against the candidate paths supplied in the search results.

## Evidence fields

Read `user_request.data.goal`, `runtime_observation.data.observation`, and `search_results.data.search_hits` before the `code_navigation` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `navigation.choose_next_file` to the tool that collects search candidates. The `PostToolUse` hook records a typed receipt for the call and worktree.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `src/orders/repository.py` | The filter reaches the query layer, which hardcodes `"open"` |
| [B](assets/trajectory-b.json) | `src/orders/serializer.py` | The query returns `cancel_reason`, which the serializer omits |

Read `choice` and `probabilities` from the `name=code_navigation` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 代码导航

检索已返回多个候选代码位置，需要选一个优先读取的文件时调用这个判断。用 `choice` 中的路径匹配原搜索结果，作为下一次文件读取的候选。

## 从轨迹取证

读取判断节点 `code_navigation` 之前最近的 `user_request.data.goal`、`runtime_observation.data.observation`、`search_results.data.search_hits`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，将 `navigation.choose_next_file` 绑定到具名搜索工具。Hook 在 `PostToolUse` 读入证据，按调用和工作树写回执；宿主确认候选仍在允许范围内后安排下一次读取。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `src/orders/repository.py` | 筛选条件传到了查询层，但查询写死了 open |
| [B](assets/trajectory-b.json) | `src/orders/serializer.py` | 查询结果已有取消原因，响应序列化漏了字段 |

从 `answers` 读取 `name=code_navigation` 的 `choice` 和 `probabilities`。对照预期存放在 [expected.json](assets/expected.json)。
