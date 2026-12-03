---
name: aix-completion-verification-claim
description: "Check with aiXdecision whether current-revision passing receipts and observed runtime results cover every acceptance condition before handoff (用 aiXdecision 做交付前的完成验证判断)."
license: Apache-2.0
---

# Completion verification

[简体中文](#完成验证判断)

Run this check before handoff to verify whether current-revision passing receipts and observed business results satisfy every acceptance condition. Host code enforces the revision, exit codes, and required checks (`requiredChecks` when configured); the model evaluates semantic completion.

## Evidence fields

Read `user_request.data.goal`, `user_request.data.acceptance`, `runtime_observation.data.current_revision`, and `command_result.data.receipts` (`{ check, revision, exit_code, ... }`) before the `completion_verification_claim` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `delivery.before_handoff` to your handoff `tool` and `verificationTool` (with optional `requiredChecks`). Only proceed with handoff when both hard receipt checks and the semantic predicate pass.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `false` | Both commands exit 0, yet replay still produced two invoice rows |
| [B](assets/trajectory-b.json) | `true` | Current revision passed both checks and observed one invoice row |

Read `probability` from the `name=completion_verification_claim` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 完成验证判断

准备交付时，需要判断当前版本的通过回执和实测结果是否覆盖验收条件时调用这个判断。程序按当前版本、退出码和检查清单（可选 `requiredChecks`）核对硬条件，再把模型的语义判断连同回执交回宿主。

## 从轨迹取证

读取判断节点 `completion_verification_claim` 之前最近的 `user_request.data.goal`、`user_request.data.acceptance`、`runtime_observation.data.current_revision`、`command_result.data.receipts`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，为 `delivery.before_handoff` 指定验证工具 `verificationTool` 和交付工具 `tool`（可按需配置 `requiredChecks`）。验证工具提交检查回执及 `verification_ref`；交付工具接收 `PreToolUse` 注入的调用 ID，并在执行前核对和消费本次工作树许可。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | 不成立 | 两个命令都成功，重放仍生成两行 |
| [B](assets/trajectory-b.json) | 成立 | 当前版本有两份通过回执，实测行数也满足要求 |

从 `answers` 读取 `name=completion_verification_claim` 的 `probability`。对照预期存放在 [expected.json](assets/expected.json)。
