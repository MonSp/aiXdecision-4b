# aiXdecision

[简体中文](README_cn.md)

aiXdecision is an open-source project for software engineering decisions. Give it a piece of code, a log, or a test record, then tell it what you want to decide. It returns answers and probabilities. Use it to reason about what code will do, check a change against repository rules, choose the next tool, or see whether test results meet the acceptance criteria.

The project provides a 4B-class text decision model trained from `Qwen3.5-4B` base model. It runs on PyTorch and vLLM, and both backends accept the same requests.

- aiXdecision-261115 model weights: https://huggingface.co/aiXcoder/aiXdecision-261115
- SWE Decision Bench 261105 evaluation data: https://huggingface.co/datasets/aiXcoder/SWE-DecisionBench-261105
- Training method and 20-task SWE breakdown: [Technical summary](TECHNICAL_SUMMARY.md)

## Evaluation

| Model | SWE4000 accuracy ↑ | DecisionBench public accuracy ↑ | Decision Index 0.4.1 Public ↑ | JevBench public accuracy ↑ |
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

SWE4000 is SWE Decision Bench 261105, with 4,000 questions across 20 tasks. DecisionBench uses the public labels for all 23,900 questions. Karpo's score combines 23,649 answers at the published context limit with 251 long questions evaluated at a 40,960-token limit. Intern's dash marks incomplete coverage. It achieved 72.51% accuracy on 19,952 supported questions, with 3,948 questions beyond its 62-candidate limit. JevBench uses the public core of 231 questions.

Decision Index 0.4.1 Public uses the same 140,178 requests for every model and counts unanswered requests as wrong. 

## Prerequisites

The deployment examples use Linux x86_64, Docker with NVIDIA GPU support, and Docker Buildx. The reference setup runs BF16 inference on one NVIDIA A100 40 GB GPU.

Download the complete model files from Hugging Face into a local directory (`--local-dir` writes concrete files rather than cache symlinks for Docker volume mounting). Set the paths and GPU number for your machine.

| Variable | What to enter |
| --- | --- |
| `PROJECT_DIR` | Where dependencies, caches, and temporary files are stored |
| `CODE_DIR` | The directory containing this code repository |
| `MODEL_DIR` | The downloaded model directory containing `model.safetensors` |
| `GPU_DEVICE` | The GPU assigned to the service |

```sh
PROJECT_DIR=/absolute/path/to/runtime-work
CODE_DIR=/absolute/path/to/this-repository
MODEL_DIR=/absolute/path/to/model-snapshot
GPU_DEVICE=0

hf download aiXcoder/aiXdecision-261115 --local-dir "$MODEL_DIR"
mkdir -p "$PROJECT_DIR/cache" "$PROJECT_DIR/tmp"
```

The start commands check the model files. The `--verify-weights` flag also checks the weight file's SHA-256. Choose one backend. Both examples use localhost port 8090. [Model file list](aixdecision/MODEL_FILES.json)

## Deploy with PyTorch

Download the pinned dependencies, build the CUDA extension in the development container, and build the image. By default, the extension targets Ampere, Ada, and Hopper GPUs (`8.0;8.6;8.9;9.0+PTX`); pass `-e TORCH_CUDA_ARCH_LIST=<arch>` to `aixdecision-build-extension` to target a single GPU architecture for faster builds.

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

Start the service when the image is ready. Check startup and runtime logs with `docker logs -f aixdecision-8090`.

```sh
docker run -d --rm --name aixdecision-8090 --gpus "device=$GPU_DEVICE" \
  --read-only -p 127.0.0.1:8090:8090 \
  -v "$MODEL_DIR:/model:ro" -v "$PROJECT_DIR:/work" \
  aixdecision:pytorch \
  --model /model --host 0.0.0.0 --port 8090 --verify-weights
```

## Deploy with vLLM

These commands use vLLM 0.31.0. Download the dependencies and build the image.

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

Start the service. Check startup and runtime logs with `docker logs -f aixdecision-vllm-8090`.

```sh
docker run -d --rm --name aixdecision-vllm-8090 --gpus "device=$GPU_DEVICE" \
  --read-only --shm-size 2g -p 127.0.0.1:8090:8090 \
  -v "$MODEL_DIR:/model:ro" -v "$PROJECT_DIR:/work" \
  aixdecision:vllm \
  --model /model --host 0.0.0.0 --port 8090 --verify-weights
```

## Try a request

Call `GET /health` first. Once it returns `"status": "ok"`, send the login-fix example.

```sh
cd "$CODE_DIR"
curl -fsS http://127.0.0.1:8090/health

curl -fsS http://127.0.0.1:8090/v1/decisions \
  -H 'Content-Type: application/json' \
  --data-binary @examples/en/04_shared_context.json
```

Look for two entries in `answers`. Read `probability` in the `verified_complete` entry to see how likely the model thinks the fix is ready to hand off. Read `choice` in the `next_action` entry to see the selected action. This example is expected to select `run_integration`.

| Example | Question it asks |
| --- | --- |
| [Rule check](examples/en/01_rule_check.json) | Does this change violate the repository's error-handling rule? |
| [Tool selection](examples/en/02_next_tool.json) | Given the request ID, which tool should you use to investigate? |
| [Output value](examples/en/03_output_value.json) | How useful is this log entry for investigating the problem? |
| [Shared context](examples/en/04_shared_context.json) | Is the fix ready to hand off? Which check should run next? |

To stop the service, run `docker stop aixdecision-8090` for PyTorch or `docker stop aixdecision-vllm-8090` for vLLM. The container is removed on exit.

## Claude Code SWE Skills

Use `aixdecision-setup` to connect recurring decisions to the tools in your Claude Code project. After installation, a matching hook collects the workflow evidence, calls the aiXdecision server, and records a typed result for the project to use.

The first release covers completion verification, test assertion review, code navigation, output retention, next read-only tool selection, and code behavior. All six passed paired A/B tests through Claude Code. The completion check gated an actual test handoff tool, and the other checks supplied results to the test workflow. [Set up the Skills](skills/README.md)

## HTTP API

Send requests to `POST /v1/decisions`. The request body contains three fields.

| Field | What to enter |
| --- | --- |
| `model` | The model identifier returned by `GET /health`. The bundled examples already include it. |
| `input` | Material shared by all questions, such as code, logs, or test records. |
| `questions` | Between 1 and 400 questions. Each uses `type` to select the question type and `instructions` for the question itself. |

Pass plain text as a string in `input`. To send JSON, use an array containing one message with `role` set to `user`. The message's `content` can contain ordered text parts (`input_text`) and JSON parts (`input_json`). Put the JSON in the corresponding part's `data` field. [Structured request example](examples/en/04_shared_context.json)

| Type | How to ask | How to read the answer |
| --- | --- | --- |
| `predicate` | Write a yes-or-no question in `instructions`. | `probability` is the probability that the condition holds. |
| `choice` | List 2–255 options in order in `choices`. Each option has a string or Boolean `value` and can include a description. | `choice` is the selected value. `probabilities` lists probabilities for all options. The response also includes `confidence`. |
| `score` | List 2–10 levels from low to high in `levels`. Each level needs a `label` and can include a description. | `score` adds up each level's index multiplied by its probability. Indices start at 0. `probabilities` lists the level probabilities. The response also includes `confidence`. |

The response includes `model`, `answers`, and `usage`. Answers follow the order of the questions and include the `name` you supplied. Give each question a distinct name if you want to look up results by name.

For thresholds, read `probability` for a yes-or-no question. For choices or scores, use the relevant option or level in `probabilities`. The server calculates `confidence` from the full distribution using a rule for each question type. PyTorch and vLLM can return slightly different probabilities, so check thresholds on the backend you deploy.

`--max-model-len` defaults to 65,536. One position is reserved for scoring candidates, leaving 65,535 tokens per model prompt, including the code, question, options, and template. `usage.input_tokens` counts the tokens read across the entire request. If there are more than 26 candidates, it includes the tokens for group screening and final scoring.

To require a key, run `export AIXDECISION_API_KEY=<key>`, pass `-e AIXDECISION_API_KEY` to `docker run` alongside `--require-api-key`, and send `Authorization: Bearer <key>` in the request header. Check `auth_required` in `GET /health` to confirm authentication is active. The bundled client uses only the Python standard library and reads the same environment variable. It rejects HTTP redirects, so pass the final endpoint URL directly. [Example client](examples/client.py)

## License

The inference code, original examples, and SWE Skills are licensed under Apache-2.0. Upstream dependencies retain their respective licenses. [License](LICENSE) · [Attribution notice](NOTICE)
