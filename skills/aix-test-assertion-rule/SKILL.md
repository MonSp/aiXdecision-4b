---
name: aix-test-assertion-rule
description: "Review with aiXdecision whether a passing test actually asserts the required business outcome rather than superficial checks (用 aiXdecision 检查通过的测试是否真正断言了业务结果)."
license: Apache-2.0
---

# Test assertion review

[简体中文](#测试断言规则)

Use after a new or updated test passes to check whether it violates the project's test assertion rule by omitting assertions on the required business outcome.

## Evidence fields

Read `user_request.data.goal`, `policy_read.data.rule`, `source_read.data.production_code`, `test_read.data.test_code`, and `command_result.data.test_run` before the `test_assertion_rule` decision point. [Standalone script](scripts/decide.py)

## Claude Code integration

Use [`aixdecision-setup`](../aixdecision-setup/SKILL.md) to bind `review.check_test_assertion` to the tool collecting test evidence. The `PostToolUse` hook records whether an assertion gap is indicated.

## Run A/B examples

Run from this skill directory with Python 3.10+ (omit `--url` to inspect the rendered request JSON):

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| Input | Expected | Rationale |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | `true` (violation) | Test passes while asserting only response text |
| [B](assets/trajectory-b.json) | `false` (compliant) | Test asserts whether an invoice record was created |

Read `probability` from the `name=test_assertion_rule` entry in `answers`. Reference labels are in [expected.json](assets/expected.json).

---

# 测试断言规则

新增测试已经通过，需要判断测试是否对要求的业务结果做了断言时调用这个判断。`probability` 表示违反测试断言规则的概率，可用于定位需补齐的业务断言。

## 从轨迹取证

读取判断节点 `test_assertion_rule` 之前最近的 `user_request.data.goal`、`policy_read.data.rule`、`source_read.data.production_code`、`test_read.data.test_code`、`command_result.data.test_run`。 [取证、组装 prompt 和调用 API 的代码](scripts/decide.py)

## Claude Code 接入

使用[统一接入 Skill](../aixdecision-setup/SKILL.md)，将 `review.check_test_assertion` 绑定到具名测试取证工具。Hook 在 `PostToolUse` 读入证据并按调用和工作树写回执。

## 运行对照

从本 Skill 目录运行（省略 `--url` 可先查看发送的请求体）：

```sh
DECISION_URL="${AIXDECISION_URL:-http://127.0.0.1:8090/v1/decisions}"
python3 scripts/decide.py assets/trajectory-a.json --url "$DECISION_URL"
python3 scripts/decide.py assets/trajectory-b.json --url "$DECISION_URL"
```

| 输入 | 预期 | 依据 |
| --- | --- | --- |
| [A](assets/trajectory-a.json) | 成立 | 测试绿灯，只断言响应文字 |
| [B](assets/trajectory-b.json) | 不成立 | 新增了对是否产生发票的业务断言 |

从 `answers` 读取 `name=test_assertion_rule` 的 `probability`。对照预期存放在 [expected.json](assets/expected.json)。
