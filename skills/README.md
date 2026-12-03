# aiXdecision SWE Demo Skills

[中文](README_cn.md)

This demo package contains one [integration Skill](aixdecision-setup/SKILL.md) and six software engineering scenario Skills. Claude Code is the default harness. An agent uses the integration Skill to map a project tool to a recurring decision and install the hook. At runtime, the matching hook reads host-owned evidence, calls aiXdecision, and records a typed result.

| Scenario | Runtime entry | How the host uses it |
| --- | --- | --- |
| [Completion verification](aix-completion-verification-claim/SKILL.md) | Before the handoff tool | Continue or ask for missing verification |
| [Test assertion review](aix-test-assertion-rule/SKILL.md) | After collecting test evidence | Flag an assertion gap for review |
| [Code navigation](aix-code-navigation/SKILL.md) | After collecting search candidates | Pick a path from the allowed list |
| [Output retention](aix-current-output-retention/SKILL.md) | After preparing a candidate for context summarization | Assign a retention level for the host's summary |
| [Next read-only tool](aix-tool-selection/SKILL.md) | After collecting allowed tools | Suggest a registered candidate |
| [Code behavior](aix-code-predicate/SKILL.md) | After collecting code, inputs and a concrete claim | Record whether the evidence supports the claim |

## Set up a project

Use a Git worktree, Node.js 20+, and Claude Code 2.1.328+. Set `AIXDECISION_URL` to your trusted aiXdecision server's `/v1/decisions` endpoint before starting Claude Code. Supply `AIXDECISION_API_KEY` through the environment when the server requires it.

1. Copy the [integration Skill](aixdecision-setup/) to the target project's `.claude/skills/aixdecision-setup/`. Run `/aixdecision-setup` in Claude Code and give it the path to this package and the workflow you want to install.
2. Map the event to an actual Claude Code tool with [bindings.example.json](harness/claude-code/bindings.example.json). Use the [scenario fields](harness/routes.json) to implement evidence and consumption.
3. Preview the configuration, then apply it in the selected project.

```sh
node /absolute/path/to/skills/harness/claude-code/install.mjs --project . --bindings ./bindings.json
node /absolute/path/to/skills/harness/claude-code/install.mjs --project . --bindings ./bindings.json --apply
```

The installer preserves other settings and hooks. Applying the installer writes a local `.claude/aixdecision/.gitignore` so evidence, receipts, and other runtime files stay out of Git by default. If Git already tracks runtime files there, remove those files from the index before retrying. Reopen Claude Code after applying the changes. Use `--project . --remove` to suspend the integration while keeping local runtime files protected by the ignore rule.

## Produce evidence and consume the result

Return `{ "aixdecision": { "event": "...", "fields": { ... } } }` in an MCP structured result or a single JSON text block. The hook checks that invocation's `tool_response` first. A binding can project a built-in tool result with `output`, for example `{ "field": "current_output", "path": ["stdout"] }`. If `goal` is absent and `historyGoal` is set, the hook finds the prefix, such as `"Decision goal:"`, in the latest user message of the saved transcript. The supplied `trajectory` examples still work with the standalone scripts.

For completion checks, set `verificationTool`. That tool supplies a unique `verification_ref` inside `aixdecision`, with `current_revision` set to the actual Git HEAD and `receipts` listing entries of `{ check, revision, exit_code }` (all current-revision entries must have unique `check` names and `exit_code: 0`; set `requiredChecks` on the binding, e.g. `["unit", "integration"]`, to enforce an exact check list). The handoff tool accepts the reference and declares an optional `aixdecision_call_id`. The `PreToolUse` hook supplies the call ID after approval. Before acting, the handoff tool calls `takeHandoffApproval(project, {tool, session, call, verificationRef})` from the installed `runtime-v2/harness/claude-code/receipts.mjs`.

The other scenarios use `PostToolUse` and `PostToolUseFailure`. An optional project-relative Node `.mjs` consumer receives the saved receipt JSON on stdin. Apply `signal` and `value` when `result.status` is `decided`. Use the project's fallback for other states. Output retention supplies a priority for the host's summary.

Evidence, receipts, and consumer status live under `.claude/aixdecision/` by session and call. The Git worktree identity covers HEAD, the index, and Git-visible content changes. Keep generated output in that directory or a Git-ignored path. Set the Decision deadline with `AIXDECISION_TIMEOUT_MS`, which defaults to 20 seconds. The hook reserves time for verification and consumption. Stale evidence, service failures, and hook failures block handoff. [Claude Code hook input and output](https://code.claude.com/docs/en/hooks)
