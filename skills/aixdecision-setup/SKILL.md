---
name: aixdecision-setup
description: Install aiXdecision's recurring software engineering checks into a Claude Code project. Use when connecting verified handoff, test assertion review, code navigation, output retention, code behavior check, or next read-only tool selection to a real workflow tool (接入 aiXdecision 软件工程判断).
license: Apache-2.0
---

# Set up aiXdecision

[简体中文](#接入-aixdecision)

Connect recurring software engineering decisions to real project events. The agent prepares and installs the binding; the project hook calls aiXdecision at runtime.

Locate scenario skills and `harness/claude-code/install.mjs` from the skills package path supplied when `/aixdecision-setup` is invoked. Read `<skills-package>/README.md` and `<skills-package>/harness/routes.json` for the exact field schemas and failure behavior.

## Select scenarios and evidence sources

1. Identify which recurring decision applies and which tool or step consumes the result. Inspect existing MCP tools, hooks, and receipts. Keep deterministic rules in host code.
2. Read the target scenario's `SKILL.md` and A/B assets under `<skills-package>/<skill>/`. Record the exact tool name, raw evidence available in the project, and how the result will be consumed. Add a small host evidence adapter if a required field is missing.
3. Return `{ aixdecision: { event, fields } }` from the evidence tool (or map a built-in tool field via `output`). Populate `goal` from `historyGoal` only when absent from tool output. Handle non-decided receipts with a safe project fallback.

| Scenario Skill | Bound event |
| --- | --- |
| `aix-completion-verification-claim` | `delivery.before_handoff` |
| `aix-test-assertion-rule` | `review.check_test_assertion` |
| `aix-code-navigation` | `navigation.choose_next_file` |
| `aix-current-output-retention` | `context.before_compact_output` |
| `aix-tool-selection` | `dispatch.select_read_tool` |
| `aix-code-predicate` | `code.check_concrete_behavior` |

## Plan, apply, and verify

Write a project configuration with `bindings`. Specify `event` and the exact `tool` name for each entry. For `delivery.before_handoff`, also set `verificationTool` (and optional `requiredChecks`), pass `verification_ref` to the handoff tool, and consume the approval via `takeHandoffApproval`. Other scenarios can specify a project-relative `.mjs` `consumer` reading the receipt JSON from stdin.

Run `node <skills-package>/harness/claude-code/install.mjs --project <project> --bindings <file>` to preview the plan, then re-run with `--apply` once confirmed. Reopen Claude Code after applying changes. Verify both A/B branches with real tool calls, plus tool failure, timeout, and worktree-change cases. Run with `--project <project> --remove` to suspend the hooks.

---

# 接入 aiXdecision

把场景接到当前项目中的业务事件上。安装由 Agent 完成，日常执行由项目 Hook 调用 Decision。

从调用时提供的包路径 `<skills-package>` 定位场景文件和安装器，并参考 `<skills-package>/README_cn.md` 与 `<skills-package>/harness/routes.json` 核对字段及失败行为。

## 选场景与证据来源

1. 确认项目中哪个业务判断会重复发生，结果由哪个工具或步骤使用。检查项目现有的 MCP 工具、Hook 和回执。用确定规则就能处理的条件留在宿主代码里。
2. 阅读 `<skills-package>/<skill>/SKILL.md` 和 A/B 资产。记录真实的具名工具、在本项目中能取得的原始证据、输出消费方式。若项目还缺一个字段，先补一小段宿主取证代码。
3. 让工具输出 `{ aixdecision: { event, fields } }`（或用 `output` 映射内置工具属性）。只在缺少目标时按 `historyGoal` 从保存的会话补取。用项目自己的消费者处理本次回执，保留失败兜底。

| 场景 Skill | 绑定的业务事件 |
| --- | --- |
| `aix-completion-verification-claim`（完成验证） | `delivery.before_handoff` |
| `aix-test-assertion-rule`（测试断言规则） | `review.check_test_assertion` |
| `aix-code-navigation`（代码导航） | `navigation.choose_next_file` |
| `aix-current-output-retention`（当前输出保留） | `context.before_compact_output` |
| `aix-tool-selection`（下一步工具选择） | `dispatch.select_read_tool` |
| `aix-code-predicate`（代码行为判断） | `code.check_concrete_behavior` |

## 计划、安装、验证

编写带 `bindings` 的项目配置，每条指定 `event` 和实际 `tool`。完成验证另指定 `verificationTool`（及可选 `requiredChecks`），把验证引用交给交付工具并调用 `takeHandoffApproval` 核销许可；其它场景可指定从 stdin 接收回执的项目 `.mjs` 消费者。

先运行 `node <skills-package>/harness/claude-code/install.mjs --project <project> --bindings <file>` 预览计划；确认后加 `--apply` 应用并重开 Claude Code。验收时用真实工具触发 A/B，并补测工具失败、模型超时及工作树变化。不再使用时运行 `node <skills-package>/harness/claude-code/install.mjs --project <project> --remove`。
