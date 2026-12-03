# SPDX-License-Identifier: Apache-2.0
"""Candidate scoring with the embedded vLLM 0.31 engine."""

import os
import uuid
from importlib.metadata import version

from .model import Profile


class VLLMBackend:
    name = "vllm"
    parallel_scores = 32
    default_memory_fraction = 0.82

    def __init__(self, profile: Profile, memory_fraction: float, max_model_len: int):
        self.profile = profile
        self.memory_fraction = memory_fraction
        self.max_model_len = max_model_len
        self.engine = None

    async def start(self) -> dict:
        installed = version("vllm")
        if installed != "0.31.0":
            raise RuntimeError(f"Expected vLLM 0.31.0, found {installed}")
        os.environ.update({
            "VLLM_PLUGINS": "aixdecision_bidir", "VLLM_USE_V2_MODEL_RUNNER": "0",
            "VLLM_USE_FLASHINFER_SAMPLER": "0", "VLLM_NO_USAGE_STATS": "1",
        })
        import torch
        from vllm import AsyncEngineArgs, SamplingParams
        from vllm.sampling_params import RequestOutputKind
        from vllm.v1.attention.backends.registry import AttentionBackendEnum
        from vllm.v1.engine.async_llm import AsyncLLM

        if torch.cuda.device_count() != 1:
            raise RuntimeError("Expose exactly one CUDA GPU to the vLLM service")
        self.sampling = SamplingParams
        self.output_kind = RequestOutputKind.FINAL_ONLY
        self.engine = AsyncLLM.from_engine_args(AsyncEngineArgs(
            model=str(self.profile.path), dtype="bfloat16", max_model_len=self.max_model_len,
            gpu_memory_utilization=self.memory_fraction, max_num_batched_tokens=self.max_model_len,
            max_num_seqs=self.parallel_scores, attention_backend=AttentionBackendEnum.FLASH_ATTN,
            enforce_eager=True, enable_chunked_prefill=False, enable_prefix_caching=False,
            max_logprobs=26, logprobs_mode="processed_logprobs", generation_config="vllm",
            limit_mm_per_prompt={"image": 0, "video": 0}, disable_log_stats=True,
        ))
        # Exercise a real prefill before readiness, and verify both the worker patch and all 26 readout scores.
        await self.score_candidates([32, 33, 34, 35], self.profile.letter_ids)
        workers = await self.engine.collective_rpc("aixdecision_attention_status", timeout=30)
        if len(workers) != 1 or not all(w["active"] and w["fixup_calls"] > 0 for w in workers):
            raise RuntimeError("vLLM did not execute the bidirectional attention adapter")
        return {"vllm_version": installed, "attention": workers, "gpu": torch.cuda.get_device_name(0)}

    async def score_candidates(self, token_ids: list[int], candidate_ids: tuple[int, ...]) -> list[float]:
        params = self.sampling(
            max_tokens=1, temperature=1.0, allowed_token_ids=list(candidate_ids),
            logprobs=len(candidate_ids), detokenize=False, output_kind=self.output_kind,
        )
        async for result in self.engine.generate({"prompt_token_ids": token_ids}, params, uuid.uuid4().hex):
            if result.finished:
                logprobs = result.outputs[0].logprobs
                if len(logprobs or []) == 1 and all(token in logprobs[0] for token in candidate_ids):
                    return [logprobs[0][token].logprob for token in candidate_ids]
                break
        raise RuntimeError("vLLM did not return all candidate token scores")

    async def check_health(self) -> None:
        if self.engine is None:
            raise RuntimeError("vLLM model is not loaded")
        await self.engine.check_health()

    async def close(self) -> None:
        if self.engine is not None:
            self.engine.shutdown(timeout=30)
            self.engine = None
