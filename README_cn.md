# aiXdecision

[English](README.md)

aiXdecision 是面向软件工程决策的开源项目。给它一段代码、一份日志或测试记录，再告诉它你想判断什么。它会返回答案和概率。比如，可以用它判断一段代码会怎么执行、检查改动是否违反仓库规则、选择下一步要用的工具，或者判断测试结果是否满足验收条件。


- aiXdecision-261115 权重地址：https://huggingface.co/aiXcoder/aiXdecision-261115
- SWE Decision Bench 261105 数据地址：https://huggingface.co/datasets/aiXcoder/SWE-DecisionBench-261105
- 训练方法与 20 类软件工程分项评测：[技术摘要](TECHNICAL_SUMMARY_cn.md)



## 评测结果

如下是主评测表：

| 模型 | SWE Decision Bench 261105 准确率 ↑ | DecisionBench 准确率 ↑ | Decision Index 0.4.1 Public ↑ | JevBench Public 准确率 ↑ |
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

SWE Decision Bench 261105 有 4,000 题，覆盖 20 类软件工程任务。DecisionBench 使用全部 23,900 题的公开标签。Karpo 的成绩来自 23,649 道按发布版上下文上限评测的题，以及 251 道以 40,960 token 上限补测的长题。Intern 的「—」表示覆盖不完整。它在支持的 19,952 题上达到 72.51% 准确率，另有 3,948 题超过原生 62 候选限制。JevBench 使用公开核心集的 231 道题。

Decision Index 0.4.1 Public 对所有模型采用同一批 140,178 条请求，未答按错误计分。


## 准备运行环境

部署示例使用 Linux x86_64、支持 NVIDIA GPU 的 Docker 和 Docker Buildx。参考配置是一张 NVIDIA A100 40 GB，推理使用 BF16。

先从 Hugging Face 将完整的模型文件下载到本地目录（使用 `--local-dir` 落盘实体文件）。按实际环境填写下面的路径和 GPU 编号。

| 变量 | 填什么 |
| --- | --- |
| `PROJECT_DIR` | 保存依赖、缓存和临时文件的工作目录 |
| `CODE_DIR` | 本代码仓库所在目录 |
| `MODEL_DIR` | 下载的模型目录，里面应有 `model.safetensors` |
| `GPU_DEVICE` | 分配给服务的 GPU 编号 |

```sh
PROJECT_DIR=/absolute/path/to/runtime-work
CODE_DIR=/absolute/path/to/this-repository
MODEL_DIR=/absolute/path/to/model-snapshot
GPU_DEVICE=0

hf download aiXcoder/aiXdecision-261115 --local-dir "$MODEL_DIR"
mkdir -p "$PROJECT_DIR/cache" "$PROJECT_DIR/tmp"
```

下方启动命令会核对模型文件，并用 `--verify-weights` 检查权重的 SHA-256。选择 PyTorch 或 vLLM 部署一套服务即可，两套示例都使用本机的 8090 端口。 [模型文件清单](aixdecision/MODEL_FILES.json)

## 使用 PyTorch 部署

先下载固定版本的依赖，在开发容器里编译 CUDA 扩展，然后构建镜像。扩展默认面向 Ampere、Ada 和 Hopper 架构（`8.0;8.6;8.9;9.0+PTX`）编译；若只需针对单款显卡加速编译，可给 `aixdecision-build-extension` 传入 `-e TORCH_CUDA_ARCH_LIST=<架构号>`。

```sh
DEPS_DIR="$PROJECT_DIR/inference-deps"
mkdir -p "$DEPS_DIR/tmp"

docker run --rm --name aixdecision-fetch-deps \
  --read-only -e NVIDIA_VISIBLE_DEVICES=void -e TMPDIR=/deps/tmp \
  -v "$CODE_DIR:/code:ro" -v "$DEPS_DIR:/deps" \
  --entrypoint python \
  pytorch/pytorch:2.11.0-cuda13.0-cudnn9-runtime@sha256:bfbb4a2b4fdba0fefdb428ea737e626d61bb3daf74a16e1ff935bdb03aa7c3f0 \
  /code/deployment/fetch_dependencies.py --output /deps

docker run --rm --name aixdecision-build-extension \
  --network none --read-only -e NVIDIA_VISIBLE_DEVICES=void \
  -v "$CODE_DIR:/code:ro" -v "$DEPS_DIR:/deps" \
  --entrypoint sh \
  pytorch/pytorch:2.11.0-cuda13.0-cudnn9-devel@sha256:6e8a7a6dedf900096f90190f66f988e7e658cda4f1e6cbc7c17e3a38980a4f89 \
  /code/deployment/build_extension.sh /deps

docker buildx build --load --network none \
  --build-context inference_deps="$DEPS_DIR" \
  -t aixdecision:pytorch "$CODE_DIR"
```

镜像构建完后，启动服务。可通过 `docker logs -f aixdecision-8090` 查看启动和运行日志。

```sh
docker run -d --rm --name aixdecision-8090 --gpus "device=$GPU_DEVICE" \
  --read-only -p 127.0.0.1:8090:8090 \
  -v "$MODEL_DIR:/model:ro" -v "$PROJECT_DIR:/work" \
  aixdecision:pytorch \
  --model /model --host 0.0.0.0 --port 8090 --verify-weights
```

## 使用 vLLM 部署

下面使用 vLLM 0.31.0。先下载依赖，再构建镜像。

```sh
DEPS_DIR="$PROJECT_DIR/vllm-deps"
mkdir -p "$DEPS_DIR/tmp"

docker run --rm --name aixdecision-fetch-vllm \
  --read-only -e NVIDIA_VISIBLE_DEVICES=void -e TMPDIR=/deps/tmp \
  -v "$CODE_DIR:/code:ro" -v "$DEPS_DIR:/deps" \
  --entrypoint python3 \
  vllm/vllm-openai:v0.27.0@sha256:5b03c7de2951cda2d5fd087457902625eabbe9188478e439561ef34f325b0fd5 \
  /code/deployment/fetch_dependencies.py --manifest /code/deployment/vllm-inputs.json --output /deps

docker buildx build --load --network none \
  --build-context inference_deps="$DEPS_DIR" \
  -f "$CODE_DIR/Dockerfile.vllm" -t aixdecision:vllm "$CODE_DIR"
```

启动服务。可通过 `docker logs -f aixdecision-vllm-8090` 查看启动和运行日志。

```sh
docker run -d --rm --name aixdecision-vllm-8090 --gpus "device=$GPU_DEVICE" \
  --read-only --shm-size 2g -p 127.0.0.1:8090:8090 \
  -v "$MODEL_DIR:/model:ro" -v "$PROJECT_DIR:/work" \
  aixdecision:vllm \
  --model /model --host 0.0.0.0 --port 8090 --verify-weights
```

## 发送示例请求

先请求 `GET /health`。看到 `"status": "ok"`，就可以发送第二条请求，试跑前面的登录修复例子。

```sh
cd "$CODE_DIR"
curl -fsS http://127.0.0.1:8090/health

curl -fsS http://127.0.0.1:8090/v1/decisions \
  -H 'Content-Type: application/json' \
  --data-binary @examples/04_shared_context.json
```

在响应的 `answers` 数组里找这两条答案。第一条的 `name` 是 `verified_complete`，读它的 `probability` 就知道模型认为可以交付的概率。第二条的 `name` 是 `next_action`，读 `choice` 就知道模型选了哪个动作。这个例子的预期动作是 `run_integration`。

| 示例 | 这条请求在问什么 |
| --- | --- |
| [规则检查](examples/01_rule_check.json) | 这次改动违反了仓库的异常处理规则吗？ |
| [工具选择](examples/02_next_tool.json) | 已经知道请求 ID，下一步该用哪个工具排查？ |
| [输出价值](examples/03_output_value.json) | 这段日志对排查问题有多大帮助？ |
| [共享上下文](examples/04_shared_context.json) | 现在可以交付了吗？下一步该做哪项验证？ |

用完后可以停止服务。PyTorch 执行 `docker stop aixdecision-8090`，vLLM 执行 `docker stop aixdecision-vllm-8090`。容器退出时会自动移除。

## Claude Code 软件工程 Skills

用 `aixdecision-setup` 把重复发生的判断绑定到 Claude Code 项目的业务工具。绑定后，匹配的 Hook 读取工作流证据、调用 aiXdecision 服务，并把结构化结果交给项目后续步骤。

首发包含完成验证、测试断言规则、代码导航、当前输出保留、下一步只读工具选择和代码行为判断。六个场景均通过 Claude Code 的 A/B 实测。完成验证实际控制了测试交付工具是否执行，其余判断结果由测试工作流读取并使用。 [查看接入方法](skills/README_cn.md)

## HTTP 接口

请求发到 `POST /v1/decisions`。请求体包含三个字段。

| 字段 | 填什么 |
| --- | --- |
| `model` | `GET /health` 返回的模型标识。仓库里的示例已经填好。 |
| `input` | 供所有问题共用的材料，比如代码、日志或测试记录。 |
| `questions` | 要问的问题，每次可以提交 1–400 个。每题用 `type` 指定问题类型，用 `instructions` 写明问题。 |

`input` 可以直接填文本。需要传 JSON 时，把一条消息放进数组，消息的 `role` 填 `user`。在这条消息的 `content` 里，可以按顺序放入文本片段 `input_text` 和 JSON 片段 `input_json`，JSON 数据放在对应片段的 `data` 字段里。 [结构化请求示例](examples/04_shared_context.json)

| 类型 | 怎么提问 | 怎么读结果 |
| --- | --- | --- |
| `predicate` | 用 `instructions` 问一个能回答是或否的问题。 | `probability` 是条件成立的概率。 |
| `choice` | 在 `choices` 里按顺序列出 2–255 个选项。每项的 `value` 可以是字符串或布尔值，还可以附上说明。 | `choice` 是选中的值，`probabilities` 列出各选项的概率。响应还带有 `confidence`。 |
| `score` | 在 `levels` 里从低到高列出 2–10 个等级。每级要有 `label`，也可以附上说明。 | `score` 是把各等级的编号乘以对应概率，再相加得到的分数。编号从 0 开始。`probabilities` 列出各等级的概率，响应也带有 `confidence`。 |

响应包含 `model`、`answers` 和 `usage`。答案顺序与提问顺序一致，也会带回请求里填写的 `name`。需要按名称读取结果时，给每道题取一个不同的 `name`。

按概率设阈值时，二元题读 `probability`，选择题或评分题读 `probabilities` 里对应选项或等级的概率。`confidence` 是服务按题型从整组概率算出的置信度。PyTorch 和 vLLM 的概率可能有轻微差异，设阈值时请用实际部署的后端验证。

`--max-model-len` 默认是 65,536。留出一个位置给候选打分后，每次送进模型的提示最多是 65,535 个 token，代码、问题、选项和模板都算在内。`usage.input_tokens` 统计整次请求实际读入的 token。候选超过 26 个时，分组筛选和最后打分的输入都会计入。

要启用接口鉴权，先执行 `export AIXDECISION_API_KEY=<密钥>`，在 `docker run` 时传入 `-e AIXDECISION_API_KEY` 并加上服务参数 `--require-api-key`，请求头填 `Authorization: Bearer <密钥>`。可通过 `GET /health` 返回的 `auth_required` 确认鉴权已生效。仓库里的客户端只依赖 Python 标准库，会读取同一个环境变量。客户端拒绝 HTTP 重定向，请直接传入最终接口地址。 [示例客户端](examples/client.py)

## 许可

推理代码、原创示例和软件工程 Skills 采用 Apache-2.0。上游依赖采用各自的许可。 [许可](LICENSE) · [归属声明](NOTICE)
