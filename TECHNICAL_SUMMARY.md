# aiXdecision technical summary

[简体中文](TECHNICAL_SUMMARY_cn.md)

## Why software engineering decisions need special attention

A coding agent makes decisions all the way from investigation to handoff. It chooses a file to read, checks which rules apply, and decides whether the available tests cover the change. These decisions also determine which tool runs next and which evidence stays in context.

A decision model returns an answer and probabilities for the options the workflow provides. The workflow can use them to choose an action, and each decision can be tested on its own.

### Decision layers in open-source projects

These projects use classification, selection, or scoring for specific steps in a larger workflow.

| Area | Open-source project | Module in the public implementation | Decision made |
| --- | --- | --- | --- |
| Model routing | [vLLM Semantic Router](https://github.com/vllm-project/semantic-router/blob/f4ece2afdc50ba03aa2c8035fdf3b534d3d9b07f/src/semantic-router/pkg/selection/decision_model.go) | Configurable Decision Model Selector | Scores candidate models with a choice decision and passes the candidate probabilities to the routing logic. |
| Code rule checking | [jev-lint](https://github.com/ckorhonen/jev-lint/blob/ebefe17bde12842c5ad7bbfffc07ae92b8146feb/src/lint.ts) | Jev semantic rule checker | Checks added code for rule violations, error-handling problems, and weak test assertions. |
| Tool and evidence evaluation | [jevals](https://github.com/openlayer-ai/jevals/blob/47095b2509e9ff046bb03f88e2c113b3ad99a3da/src/jevals/agent/_evals.py) | Decision-model-driven agent evaluator | Checks tool selection, whether arguments are grounded, and whether evidence supports response claims. |
| UI composition | [Vercel json-render](https://github.com/vercel-labs/json-render/blob/72568f990e5502c4d3115691facb8ca928a5c9fc/apps/web/lib/jev/compose.ts) | Experimental UI composition path | Uses Jev to select components and composition actions, then builds and validates the UI structure in code. |
| Context compaction | [Hermes Agent](https://github.com/NousResearch/hermes-agent/blob/6e9b3e3b8852f12bf965f888213470574b72803e/evals/compaction/jev_arm.py) | Context compaction evaluation | Uses Jev to assess which tool calls and results are worth retaining, then compares compaction strategies. |

The examples cover routing, rule checks, tool use, UI composition, and context compaction. Task-level evaluation shows how well this approach handles the decisions a workflow actually needs to make.

### Gaps in software engineering judgments

Engineering tasks often require reading code paths, connecting facts across files, and checking which evidence is still missing. SWE Decision Bench 261105 measures those judgments. The nine comparison systems include seven open-weight models and two API models. All systems used the same fixed questions.

| Representative software engineering task | Accuracy range across 9 comparison systems | aiXdecision-261115 accuracy |
| --- | --- | --- |
| Current output retention | 34.65%–85.15% | 91.09% |
| Tool selection | 48.00%–84.00% | 90.00% |
| Reasoning effort budget | 50.45%–84.09% | 91.36% |

| Dimension | Common general-purpose decision | Additional software engineering requirement | Example |
| --- | --- | --- | --- |
| Program behavior | Meaning, category, or relevance of text | Infer execution behavior from branches, input state, and exception paths. | Admin access requires an enabled account and the admin role. A disabled administrator is denied access. |
| Engineering context | Information in the supplied material or current message | Follow relationships across files, call sites, dependencies, and configuration to assess the effect of a change. | A function accepts a new parameter after a patch. Its existing callers can still fail until they are updated. |
| Verification evidence | Consistency with the information supplied | Use test, build, and runtime results for the relevant code revision to assess whether the requirements were verified. | Unit tests passed. Acceptance still depends on the pending integration tests. |
| Rule applicability | Classification or scoring against a rule | Establish whether a rule applies given the language, file type, and scope of the change. | A commit that changes CSS colors is outside the scope of a database transaction rule. |
| Task progress | Select an answer or candidate for the current question | Choose the next action based on the goal, completed work, and missing evidence. | Repeated retries of an HTTP 500 have failed. Fetch the corresponding error logs to continue diagnosis. |

An early handoff can leave a test pending. Keeping the wrong log can push a useful result out of context. Picking the wrong tool can send the investigation back over the same ground. These are the judgments aiXdecision-261115 is designed to improve alongside general decision tasks.

## Training method

`aiXdecision-261115` is trained from `Qwen3.5-4B` base model. Each global batch combines two kinds of examples. On software engineering decision tasks, the model learns from labeled answers via supervised fine-tuning (SFT). On general decision tasks, it aligns with offline candidate probability distributions derived from `StartLux v1.1 27B` logits. Both groups contribute gradients to the same update.

| Training component | Method | What the model learns |
| --- | --- | --- |
| Software engineering supervision | Supervised fine-tuning (SFT) on labeled decision targets | Apply conditions when judging code, rules, evidence, context, and strategy. |
| General decision distillation | Forward KL distillation on offline candidate probabilities | Build calibrated probabilities on general decisions alongside software engineering specialization. |

The distillation term uses forward KL divergence, `KL(q_ref || p_model)`. For the same input, `q_ref` is the fixed set of candidate probabilities computed from the reference teacher's logits, and `p_model` is the student's current set. The KL term has a weight of 0.5 on distillation examples, while supervised examples use their sample quality weights.

```text
L_batch = [Σ_sft CE(y,p) + 0.5·Σ_distill KL(q_ref || p)] / B
```

`B` is the number of decisions in the training batch.

## Overall evaluation

| Model | SWE4000 accuracy ↑ | DecisionBench public-label accuracy ↑ | Decision Index 0.4.1 Public ↑ | JevBench public-core (231) accuracy ↑ |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 92.50% | 81.32% | 67.53 | 88.74% |
| Karpo Decision 4B | 82.15% | 80.44% | 67.58 | 80.52% |
| StartLux v1.1 4B Instant | 82.60% | 81.09% | 67.83 | 88.74% |
| Decision 3.0 4B | 83.23% | 79.49% | 54.91 | 81.39% |
| OneJev1.6-4B | 82.25% | 78.15% | 61.98 | 77.06% |
| PPLX Flash v1.2 | 87.50% | 79.00% | 58.62 | 83.12% |
| Kev-4B 1.0 | 72.42% | 74.67% | 38.03 | 75.76% |
| Intern-Decision-4B | 84.17% | — | 28.51 | 86.58% |
| Jev 1.14 API | 91.60% | 73.79% | 60.62 | 88.31% |
| GPT-6 Luna Decisions API | 89.38% | 74.49% | 47.43 | 90.48% |

DecisionBench uses the public labels for all 23,900 questions. Karpo's score combines 23,649 answers at the published context limit with 251 long questions evaluated at a 40,960-token limit. Intern's dash marks incomplete coverage. It achieved 72.51% accuracy on 19,952 supported questions, with 3,948 questions beyond its 62-candidate limit. JevBench covers the public core of 231 questions.

Decision Index 0.4.1 Public uses the same 140,178 requests for every model and counts unanswered requests as wrong. 

## Coverage and results for software engineering

SWE Decision Bench 261105 has 4,000 questions across 20 tasks. Each group accuracy below is calculated across all the questions in that group.

| Software engineering area | Items | What is evaluated | aiXdecision-261115 accuracy |
| --- | --- | --- | --- |
| Code behavior and evidence location | 1636 | Understand code behavior, locate the relevant implementation, and check evidence and arguments. | 95.29% |
| Engineering rules | 977 | Determine whether a rule applies, whether a change violates it, and whether a test verifies the intended behavior. | 92.32% |
| Evidence and completeness | 99 | Check whether evidence supports a claim, acceptance, user constraints, and requirement coverage. | 90.91% |
| Context and progress | 621 | Assess whether outputs are worth retaining, whether they add useful information, and whether the task has changed. | 92.59% |
| Refutation, tools, and effort | 667 | Identify evidence against a hypothesis and choose tools, reasoning effort, or model capacity. | 86.06% |

Each figure shows four example decisions. The tables report accuracy across all questions in each task.

### Code behavior and evidence location

aiXdecision answered **1,236 of 1,287 code behavior questions** correctly, for **96.04%** accuracy.

![Four examples covering code behavior, code navigation, retrieved-evidence relevance, and tool argument grounding](assets/swe-task-examples/01-code-and-evidence/en.png)

| Model | Code behavior (1,287) | Code navigation (159) | Retrieved-evidence relevance (183) | Tool argument grounding (7) |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 96.04% | 96.86% | 89.62% | 71.43% |
| Karpo Decision 4B | 95.18% | 81.76% | 84.70% | 71.43% |
| StartLux v1.1 4B Instant | 95.49% | 93.71% | 84.15% | 71.43% |
| Decision 3.0 4B | 94.87% | 76.10% | 85.79% | 71.43% |
| OneJev1.6-4B | 94.02% | 83.02% | 81.97% | 85.71% |
| PPLX Flash v1.2 | 95.03% | 89.94% | 87.43% | 71.43% |
| Kev-4B 1.0 | 91.69% | 71.70% | 76.50% | 71.43% |
| Intern-Decision-4B | 93.40% | 89.94% | 90.16% | 71.43% |
| Jev 1.14 API | 96.89% | 99.37% | 86.89% | 57.14% |
| GPT-6 Luna Decisions API | 98.37% | 90.57% | 86.89% | 85.71% |

### Engineering rules

aiXdecision answered **521 of 562 test assertion questions** correctly, for **92.70%** accuracy.

![Four examples covering error handling, test assertions, trust boundaries, and rule applicability](assets/swe-task-examples/02-engineering-rules/en.png)

| Model | Error-handling rules (306) | Test assertion rules (562) | Trust-boundary rules (58) | Skill or rule applicability (51) |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 92.16% | 92.70% | 89.66% | 92.16% |
| Karpo Decision 4B | 70.26% | 82.21% | 79.31% | 27.45% |
| StartLux v1.1 4B Instant | 74.18% | 69.75% | 79.31% | 92.16% |
| Decision 3.0 4B | 78.10% | 80.43% | 79.31% | 27.45% |
| OneJev1.6-4B | 71.90% | 84.88% | 84.48% | 88.24% |
| PPLX Flash v1.2 | 84.64% | 91.46% | 79.31% | 84.31% |
| Kev-4B 1.0 | 47.39% | 43.42% | 70.69% | 23.53% |
| Intern-Decision-4B | 74.84% | 86.83% | 81.03% | 94.12% |
| Jev 1.14 API | 91.83% | 91.99% | 93.10% | 98.04% |
| GPT-6 Luna Decisions API | 83.33% | 91.81% | 93.10% | 92.16% |

### Evidence and completeness

aiXdecision answered **18 of 19 completion verification questions** correctly, for **94.74%** accuracy.

![Four examples covering claim grounding, completion verification, constraint consistency, and requirement coverage](assets/swe-task-examples/03-evidence-completeness/en.png)

| Model | Claim grounding (20) | Completion verification (19) | Explicit constraint consistency (10) | Requirement coverage (50) |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 85.00% | 94.74% | 100.00% | 90.00% |
| Karpo Decision 4B | 80.00% | 94.74% | 100.00% | 90.00% |
| StartLux v1.1 4B Instant | 85.00% | 94.74% | 100.00% | 80.00% |
| Decision 3.0 4B | 80.00% | 100.00% | 100.00% | 78.00% |
| OneJev1.6-4B | 85.00% | 100.00% | 70.00% | 86.00% |
| PPLX Flash v1.2 | 65.00% | 100.00% | 100.00% | 78.00% |
| Kev-4B 1.0 | 80.00% | 100.00% | 100.00% | 70.00% |
| Intern-Decision-4B | 80.00% | 100.00% | 90.00% | 80.00% |
| Jev 1.14 API | 85.00% | 100.00% | 100.00% | 92.00% |
| GPT-6 Luna Decisions API | 85.00% | 94.74% | 100.00% | 88.00% |

### Context and progress

aiXdecision answered **92 of 101 output-retention questions** correctly, for **91.09%** accuracy.

![Four examples covering output retention, new useful information, strategy novelty, and task change](assets/swe-task-examples/04-context-progress/en.png)

| Model | Current output retention (101) | New useful information (274) | Strategy novelty (239) | Task change (7) |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 91.09% | 91.24% | 94.98% | 85.71% |
| Karpo Decision 4B | 61.39% | 82.48% | 91.63% | 85.71% |
| StartLux v1.1 4B Instant | 34.65% | 67.52% | 89.96% | 85.71% |
| Decision 3.0 4B | 35.64% | 87.96% | 76.15% | 85.71% |
| OneJev1.6-4B | 75.25% | 60.22% | 89.96% | 85.71% |
| PPLX Flash v1.2 | 63.37% | 78.83% | 92.47% | 85.71% |
| Kev-4B 1.0 | 70.30% | 71.17% | 89.54% | 100.00% |
| Intern-Decision-4B | 79.21% | 67.52% | 78.66% | 100.00% |
| Jev 1.14 API | 73.27% | 88.32% | 95.40% | 100.00% |
| GPT-6 Luna Decisions API | 85.15% | 82.48% | 77.41% | 100.00% |

### Refutation, tools, and effort

aiXdecision answered **45 of 50 tool selection questions** correctly, for **90.00%** accuracy.

![Four examples covering hypothesis refutation, tool selection, reasoning effort, and model routing](assets/swe-task-examples/05-evidence-tools-effort/en.png)

| Model | Hypothesis refutation (233) | Tool selection (50) | Reasoning effort budget (220) | Static model routing (164) |
| --- | --- | --- | --- | --- |
| aiXdecision-261115 | 75.97% | 90.00% | 91.36% | 92.07% |
| Karpo Decision 4B | 74.68% | 48.00% | 50.45% | 75.00% |
| StartLux v1.1 4B Instant | 81.12% | 60.00% | 75.91% | 87.20% |
| Decision 3.0 4B | 79.83% | 70.00% | 76.82% | 82.32% |
| OneJev1.6-4B | 69.96% | 60.00% | 55.00% | 84.76% |
| PPLX Flash v1.2 | 71.24% | 72.00% | 84.09% | 80.49% |
| Kev-4B 1.0 | 56.65% | 52.00% | 73.64% | 78.66% |
| Intern-Decision-4B | 71.67% | 66.00% | 77.27% | 76.83% |
| Jev 1.14 API | 90.56% | 84.00% | 75.91% | 79.88% |
| GPT-6 Luna Decisions API | 81.55% | 76.00% | 78.64% | 81.71% |

## Integration

Send the task goal and evidence with each question's criterion. Use `predicate` for a yes-or-no question, `choice` for a list of options, and `score` for an ordered rating. The workflow can then use the answer to choose a tool, ask for another check, or decide what to keep in context. [Run the examples](README.md#try-a-request) · [HTTP API](README.md#http-api)
