# SPDX-License-Identifier: Apache-2.0
"""Single-GPU BF16 candidate scores from the PyTorch text decoder, with request batching."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import torch

from .model import Profile


class _HostEmbedding(torch.nn.Module):
    """Embedding lookup backed by host memory.

    The tied embedding/head matrix is gathered (a few rows per readout), never matmul'd,
    so it can live in host RAM: forward gathers on the CPU and copies only the gathered
    rows to the GPU. Values are bit-identical to the GPU lookup; the transfer cost is
    negligible next to a prefill. This frees the matrix's VRAM for long contexts.
    """

    def __init__(self, weight, padding_idx=None):
        super().__init__()
        self.weight = weight
        self.padding_idx = padding_idx

    def forward(self, input_ids):
        import torch.nn.functional as functional

        rows = functional.embedding(input_ids.to("cpu"), self.weight, padding_idx=self.padding_idx)
        return rows.to(input_ids.device, non_blocking=True)


@dataclass
class _Job:
    token_ids: list[int]
    candidate_ids: list[int]
    future: asyncio.Future
    deferred: int = 0


class TorchBackend:
    name = "pytorch"
    parallel_scores = 16
    default_memory_fraction = 0.90
    batch_window_s = 0.015
    # A batched forward pads every row to the longest row, so memory and compute scale
    # with rows * width ("padded positions"), not with the sum of lengths. Budgeting the
    # padded positions keeps every multi-row batch at the old equal-length cost; a single
    # longer job may exceed the budget and runs alone.
    max_batch_positions = 24000

    def __init__(self, profile: Profile, memory_fraction: float, max_model_len: int, quant: str = "bf16"):
        self.profile = profile
        self.memory_fraction = memory_fraction
        self.quant = quant
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="decision-torch")
        self._jobs: list[_Job] = []
        self._job_event = asyncio.Event()
        self._pump_task: asyncio.Task | None = None

    async def start(self) -> dict:
        report = await asyncio.get_running_loop().run_in_executor(self.pool, self._start)
        self._pump_task = asyncio.get_running_loop().create_task(self._pump())
        return report

    def _start(self) -> dict:
        import importlib.util
        import os

        import torch

        if torch.cuda.device_count() != 1:
            raise RuntimeError("Expose exactly one CUDA GPU to the PyTorch service")
        if importlib.util.find_spec("fla") is not None and importlib.util.find_spec("triton") is not None:
            # The deterministic Triton kernel policy only matters when the fla fast path is
            # installed; without fla the service runs the pure-torch fallbacks of transformers.
            os.makedirs(os.environ["TRITON_CACHE_DIR"], exist_ok=True)
            from .kernel_policy import install
            install()

        from transformers import AutoConfig, Qwen3_5ForConditionalGeneration

        from .torch_attention import enable, text_forward

        torch.cuda.set_device(0)
        torch.cuda.set_per_process_memory_fraction(self.memory_fraction)
        torch.set_float32_matmul_precision("highest")
        torch.backends.cuda.matmul.allow_tf32 = False
        self.device = torch.device("cuda:0")
        # transformers 5.8's lazy checkpoint materialization (threaded tensor[...]
        # slicing of safetensors mmaps) raises intermittent access violations on
        # Windows; load the state dict eagerly and hand it to from_pretrained.
        from safetensors.torch import load_file
        raw = load_file(str(self.profile.path / "model.safetensors"), device="cpu")
        # load_file returns mmap-backed views and transformers keeps references to
        # them; mmap access is unstable on this platform (intermittent 0xC0000005),
        # so hand out owned copies read sequentially on the main thread.
        state_dict = {name: tensor.clone() for name, tensor in raw.items()}
        del raw
        config = AutoConfig.from_pretrained(self.profile.path, local_files_only=True)
        model = Qwen3_5ForConditionalGeneration.from_pretrained(
            None, config=config, state_dict=state_dict, dtype=torch.bfloat16,
        ).eval()
        del state_dict
        import gc
        gc.collect()
        quantized_linears = 0
        if self.quant == "nf4":
            quantized_linears = self._quantize_int4(model)
        try:
            model = model.to(self.device)
        except torch.OutOfMemoryError as exc:
            raise RuntimeError(
                "GPU memory is exhausted by desktop applications; close GPU-using apps "
                "or lower --max-model-len and retry"
            ) from exc
        self.decoder = model.model.language_model
        head = model.get_output_embeddings()
        host_weight = head.weight.detach().to("cpu").pin_memory()
        head.weight = torch.nn.Parameter(host_weight, requires_grad=False)
        self.decoder.embed_tokens = _HostEmbedding(host_weight)
        self.head = host_weight
        self.text_forward = text_forward
        report = enable(self.decoder)
        # Drop the full model (vision tower included; only the decoder and host-side
        # head survive) and return every free block to the driver: the offloaded
        # embedding and the dropped modules otherwise idle in the caching allocator,
        # which keeps driver-level "used" memory high while being reusable but invisible.
        del model
        gc.collect()
        torch.cuda.empty_cache()
        return {"torch_version": torch.__version__, "attention": report, "gpu": torch.cuda.get_device_name(0),
                "quant": self.quant, "quantized_linears": quantized_linears}

    def _quantize_int4(self, model) -> int:
        """Replace transformer nn.Linear layers with bitsandbytes NF4 modules.

        Weights become 4-bit with double-quantized 64-row groups and dequantize per
        matmul, so only the quantized copy lives on the GPU. Embeddings, norms and the
        tied output head stay bf16: the readout logits come from the embedding matrix
        and keep full precision. Layers whose input size is not a multiple of the
        64-row group size stay bf16 as well.
        """
        import bitsandbytes as bnb
        import torch

        embed_weight = model.get_output_embeddings().weight
        replaced = 0
        for parent in list(model.modules()):
            for name, child in list(parent.named_children()):
                if not isinstance(child, torch.nn.Linear):
                    continue
                if child.in_features % 64 or child.weight.data_ptr() == embed_weight.data_ptr():
                    continue
                quant = bnb.nn.Linear4bit(
                    child.in_features, child.out_features, bias=child.bias is not None,
                    compute_dtype=torch.bfloat16, compress_statistics=True, quant_type="nf4",
                )
                quant.weight = bnb.nn.Params4bit(
                    child.weight.detach().clone(), requires_grad=False,
                    quant_type="nf4", compress_statistics=True, quant_storage=torch.uint8,
                )
                if child.bias is not None:
                    quant.bias = torch.nn.Parameter(child.bias.detach().clone())
                setattr(parent, name, quant)
                replaced += 1
        return replaced

    async def score_candidates(self, token_ids: list[int], candidate_ids: tuple[int, ...]) -> list[float]:
        future = asyncio.get_running_loop().create_future()
        self._jobs.append(_Job(token_ids, list(candidate_ids), future))
        self._job_event.set()
        return await future

    def _pack(self, jobs: list[_Job]) -> tuple[list[_Job], list[_Job]]:
        """Split pending jobs into one batch and the remainder.

        Jobs pack shortest-first within the same deferral level so a batch holds rows of
        similar lengths and right padding stays small. A job deferred by an earlier round
        sorts ahead of fresh jobs (oldest deferral first), so sustained short traffic can
        never starve a long row; equal keys keep arrival order.
        """
        batch: list[_Job] = []
        packed: set[int] = set()
        width = 0
        ordered = sorted(enumerate(jobs), key=lambda item: (-item[1].deferred, len(item[1].token_ids)))
        for index, job in ordered:
            length = len(job.token_ids)
            next_width = max(width, length)
            if batch and next_width * (len(batch) + 1) > self.max_batch_positions:
                continue
            batch.append(job)
            packed.add(index)
            width = next_width
        rest = [job for index, job in enumerate(jobs) if index not in packed]
        for job in rest:
            job.deferred += 1
        return batch, rest

    async def _pump(self) -> None:
        """Collect concurrently pending scoring jobs and run them as batched forwards.

        Each row is read out at its own last valid token; right padding can never reach a
        readout (full-attention rows attend over their own length, linear rows are causal).
        Rows within a batch score exactly as one row at a time; across batch sizes the
        geometry-keyed kernel choices shift probabilities by up to ~3e-4, so decision
        thresholds should keep a margin or be calibrated at the dominant batch size.
        """
        loop = asyncio.get_running_loop()
        while True:
            await self._job_event.wait()
            await asyncio.sleep(self.batch_window_s)
            self._job_event.clear()
            jobs, self._jobs = self._jobs, []
            batch, rest = self._pack(jobs)
            if not batch:
                continue
            if rest:
                self._jobs = rest + self._jobs
                self._job_event.set()
            try:
                results = await loop.run_in_executor(self.pool, self._score_batch, batch)
                for job, scores in zip(batch, results, strict=True):
                    if not job.future.done():
                        job.future.set_result(scores)
            except BaseException as exc:
                for job in batch:
                    if not job.future.done():
                        job.future.set_exception(exc)

    def _score_batch(self, jobs: list[_Job]) -> list[list[float]]:
        import torch

        lengths = [len(job.token_ids) for job in jobs]
        width = max(lengths)
        with torch.inference_mode():
            ids = torch.zeros(len(jobs), width, dtype=torch.long, device=self.device)
            valid = torch.zeros(len(jobs), width, dtype=torch.bool, device=self.device)
            for row, job in enumerate(jobs):
                ids[row, : lengths[row]] = torch.tensor(job.token_ids, device=self.device)
                valid[row, : lengths[row]] = True
            try:
                hidden = self.text_forward(self.decoder, ids, valid=valid)
            except torch.OutOfMemoryError:
                # An oversized row can leave the caching allocator too fragmented for
                # smaller rows that would otherwise fit; release cached blocks and retry
                # once so one over-limit request cannot degrade later requests.
                del ids, valid
                torch.cuda.empty_cache()
                ids = torch.zeros(len(jobs), width, dtype=torch.long, device=self.device)
                valid = torch.zeros(len(jobs), width, dtype=torch.bool, device=self.device)
                for row, job in enumerate(jobs):
                    ids[row, : lengths[row]] = torch.tensor(job.token_ids, device=self.device)
                    valid[row, : lengths[row]] = True
                hidden = self.text_forward(self.decoder, ids, valid=valid)
            scores = []
            for row, job in enumerate(jobs):
                readout = hidden[row, lengths[row] - 1]
                rows = self.head.index_select(0, torch.tensor(job.candidate_ids)).to(self.device)
                scores.append((readout.float() @ rows.float().T).tolist())
            return scores

    async def check_health(self) -> None:
        if not hasattr(self, "head"):
            raise RuntimeError("PyTorch model is not loaded")

    async def close(self) -> None:
        if self._pump_task is not None:
            self._pump_task.cancel()
        self.pool.shutdown(wait=True, cancel_futures=True)
