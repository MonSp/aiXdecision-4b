---
name: aix-code-predicate
description: "Check with aiXdecision whether a concrete runtime behavior claim holds for the supplied implementation and inputs (用 aiXdecision 根据实现代码和具体输入判断运行行为是否成立)."
license: Apache-2.0
---

# Code behavior check

[简体中文](#代码行为判断)

Use when the implementation and concrete inputs are already available and you want to check whether a verifiable runtime behavior claim holds.

## Evidence fields

Read `user_request.data.goal`, `source_read.data.code`, `runtime_observation.data.inputs`, and `proposed_claim.data.behavior_claim` before the `code_predicate` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `code.check_concrete_behavior` to your behavior-evidence tool. The `PostToolUse` hook records the boolean signal and probability for the call and worktree.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `false` | Member order total is one cent below the 30.00 threshold |
| [B](assets/trajectory-b.json) | `true` | Member order total reaches the exact threshold |

Read `probability` from the `name=code_predicate` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 代码行为判断

已经读到实现和具体输入，需要确认一个可验证的运行行为时调用这个判断。把概率与相关实现一起交回 Agent，可据此解释行为或决定补一条边界测试。

## 从轨迹取证

读取判断节点 `code_predicate` 之前最近的 `user_request.data.goal`、`source_read.data.code`、`runtime_observation.data.inputs`、`proposed_claim.data.behavior_claim`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，将 `code.check_concrete_behavior` 绑定到具名行为检查工具。Hook 在 `PostToolUse` 读入证据，按调用和工作树写回执。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | 不成立 | 会员订单金额低于 30.00 元门槛一分 |
| [B](assets/trajectory-b.json) | 成立 | 会员订单金额刚好达到门槛 |

从 `answers` 读取 `name=code_predicate` 的 `probability`。对照预期存放在 [expected.json](assets/expected.json)。
