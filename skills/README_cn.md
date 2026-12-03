# aiXdecision 软件工程 Demo Skills

[English](README.md)

Demo 包含一个[统一接入 Skill](aixdecision-setup/SKILL.md)和六个软件工程场景 Skill，默认使用 Claude Code。接入时由 Agent 确认业务事件和证据来源、安装具名 Hook。运行时由 Hook 读取宿主证据，向 aiXdecision 发请求并记录类型化结果。

| 场景 | 触发位置 | 结果用途 |
| --- | --- | --- |
| [完成验证](aix-completion-verification-claim/SKILL.md) | 交付工具执行前 | 根据当前回执继续交付检查或补验证 |
| [测试断言规则](aix-test-assertion-rule/SKILL.md) | 测试证据准备完成后 | 标出可能缺失的业务断言 |
| [代码导航](aix-code-navigation/SKILL.md) | 搜索候选准备完成后 | 选择下一项允许读取的路径 |
| [当前输出保留](aix-current-output-retention/SKILL.md) | 摘要候选准备完成后 | 给宿主的上下文摘要提供保留等级 |
| [下一步工具选择](aix-tool-selection/SKILL.md) | 可用只读工具候选准备完成后 | 建议登记表中的下一项工具 |
| [代码行为判断](aix-code-predicate/SKILL.md) | 代码、输入和命题准备完成后 | 记录代码是否支持该命题 |

## 接入项目

需要 Git 工作树、Node.js 20+ 和 Claude Code 2.1.328+。启动 Claude Code 前，将 `AIXDECISION_URL` 设为可信 aiXdecision 服务的 `/v1/decisions` 地址。服务需要认证时，通过环境提供 `AIXDECISION_API_KEY`。

1. 将[统一接入 Skill](aixdecision-setup/)复制到目标项目的 `.claude/skills/aixdecision-setup/`。在 Claude Code 中调用 `/aixdecision-setup`，提供本包的路径和要接入的工作流。
2. 使用[绑定样例](harness/claude-code/bindings.example.json)填写业务事件和实际工具名。按[场景字段](harness/routes.json)配置工具输出和结果消费方式。
3. 预览计划。确认绑定后在同一项目应用。

```sh
node /absolute/path/to/skills/harness/claude-code/install.mjs --project . --bindings ./bindings.json
node /absolute/path/to/skills/harness/claude-code/install.mjs --project . --bindings ./bindings.json --apply
```

安装器保留项目的其它设置和 Hook。应用时会写入 `.claude/aixdecision/.gitignore`，让证据、回执和其它运行产物默认留在本地。若 Git 已跟踪其中的运行产物，先从索引解除跟踪，再重试安装。更新绑定后重开 Claude Code。用 `--project . --remove` 可暂停接入，忽略规则继续保护保留在本地的运行产物。

## 证据到结果

取证工具在 MCP 结构化结果或一个 JSON 文本块中返回 `{ "aixdecision": { "event": "...", "fields": { ... } } }`。Hook 优先使用本次 `tool_response`。已有工具可通过 `output` 映射一个属性，例如 `{ "field": "current_output", "path": ["stdout"] }`。若 `goal` 缺失且配置了 `historyGoal`（例如 `"Decision goal:"`），Hook 从本会话保存的 transcript 读取最近用户消息的对应行。现有 `trajectory` 样例可用于独立请求脚本。

完成验证的绑定须指定 `verificationTool`。该工具在 `aixdecision` 对象中返回唯一 `verification_ref`，`fields` 中包含实际 Git `HEAD`（`current_revision`）以及形如 `{ check, revision, exit_code }` 的 `receipts` 数组（当前版本的所有检查须名称唯一且 `exit_code: 0`；可在绑定中配置 `requiredChecks` 如 `["unit", "integration"]` 强制核对指定检查项）。交付工具接收该引用，并声明可选的 `aixdecision_call_id`。`PreToolUse` 只给已批准的调用补上调用 ID。交付工具执行前调用已安装的 `runtime-v2/harness/claude-code/receipts.mjs` 中的 `takeHandoffApproval(project, {tool, session, call, verificationRef})`，核对工作树并一次性使用许可。

其余场景使用 `PostToolUse` 和 `PostToolUseFailure`。可配置项目内的 Node `.mjs` 作为 `consumer`。同一 Hook 先落盘回执，再把回执 JSON 送入消费者的 stdin。在 `result.status === "decided"` 时应用 `signal` 和 `value`，其它状态走项目兜底。输出保留服务于宿主摘要。

`.claude/aixdecision/` 保存按会话与工具调用分开的证据、回执和消费状态。工作树身份覆盖 HEAD、暂存区和 Git 可见的内容变化。将运行产物放在该目录或 Git 忽略的路径。Decision 请求默认等待 20 秒，可通过 `AIXDECISION_TIMEOUT_MS` 配置。Hook 为版本复核和消费预留时间。证据失效、服务故障或 Hook 异常时，交付入口停止执行。 [Claude Code Hook 输入输出](https://code.claude.com/docs/en/hooks)
