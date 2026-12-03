# SPDX-License-Identifier: Apache-2.0
"""Single-GPU BF16 candidate scores from the PyTorch text decoder."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

from .model import Profile


class TorchBackend:
    name = "pytorch"
    parallel_scores = 1
    default_memory_fraction = 0.90

    def __init__(self, profile: Profile, memory_fraction: float, max_model_len: int):
        self.profile = profile
        self.memory_fraction = memory_fraction
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="decision-torch")

    async def start(self) -> dict:
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._start)

    def _start(self) -> dict:
        import os

        import torch

        from .kernel_policy import install

        if torch.cuda.device_count() != 1:
            raise RuntimeError("Expose exactly one CUDA GPU to the PyTorch service")
        os.makedirs(os.environ["TRITON_CACHE_DIR"], exist_ok=True)
        install()

        from transformers import Qwen3_5ForConditionalGeneration

        from .torch_attention import enable, text_forward

        torch.cuda.set_device(0)
        torch.cuda.set_per_process_memory_fraction(self.memory_fraction)
        torch.set_float32_matmul_precision("highest")
        torch.backends.cuda.matmul.allow_tf32 = False
        self.device = torch.device("cuda:0")
        model = Qwen3_5ForConditionalGeneration.from_pretrained(
            self.profile.path, dtype=torch.bfloat16, device_map={"": self.device}, local_files_only=True,
        ).eval()
        self.decoder = model.model.language_model
        self.head = model.get_output_embeddings().weight
        self.text_forward = text_forward
        report = enable(self.decoder)
        return {"torch_version": torch.__version__, "attention": report, "gpu": torch.cuda.get_device_name(0)}

    async def score_candidates(self, token_ids: list[int], candidate_ids: tuple[int, ...]) -> list[float]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self.pool, self._score, token_ids, candidate_ids)

    def _score(self, token_ids: list[int], candidate_ids: tuple[int, ...]) -> list[float]:
        import torch

        with torch.inference_mode():
            ids = torch.tensor([token_ids], device=self.device)
            hidden = self.text_forward(self.decoder, ids)[0, -1]
            rows = self.head.index_select(0, torch.tensor(candidate_ids, device=self.device))
            return (hidden.float() @ rows.float().T).tolist()

    async def check_health(self) -> None:
        if not hasattr(self, "head"):
            raise RuntimeError("PyTorch model is not loaded")

    async def close(self) -> None:
        self.pool.shutdown(wait=True, cancel_futures=True)
