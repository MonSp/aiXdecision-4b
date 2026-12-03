# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 StartLux Labs
# Modifications Copyright 2026 aiXcoder
# Adapted from StartLux-Decision for the aiXdecision vLLM 0.31 V1 runner. See NOTICE.
"""Full-prompt bidirectional attention for the vLLM 0.31 V1 FLASH_ATTN runner.

This version always reads the whole prompt and serves one-token readouts.
"""

import importlib.abc
import inspect
import json
import logging
import sys
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path


LOG = logging.getLogger(__name__)
LEAN_ROWS = 16384
LINEAR_METADATA = {"gdn_attn", "mamba_attn", "mamba1_attn", "mamba2_attn", "short_conv_attn", "linear_attn"}
HOOKS = {}
FIXUPS = 0


@dataclass
class WholePrompt:
    spans: list[tuple[int, int]]
    indices: object
    offsets: object
    max_length: int
    scheduled: int
    rows: int
    split_offsets: list | None = None


def _plan(runner, request_count, scheduled_tokens):
    import numpy as np
    import torch

    batch = runner.input_batch
    req_ids = batch.req_ids[:request_count]
    if len(req_ids) != request_count:
        raise RuntimeError("vLLM input batch does not match the scheduled request count")
    computed = batch.num_computed_tokens_cpu[:request_count]
    lengths = batch.num_prompt_tokens[:request_count]
    prefill = np.flatnonzero(computed < lengths)
    if prefill.size == 0:
        return None
    scheduled = [int(scheduled_tokens[request_id]) for request_id in req_ids]
    starts = np.cumsum([0, *scheduled], dtype=np.int64)
    spans = []
    rows = []
    offsets = [0]
    for index in prefill.tolist():
        length = int(lengths[index])
        if length <= 1:
            continue
        if computed[index] != 0 or scheduled[index] < length:
            raise RuntimeError("A bidirectional prompt was split across scheduler steps")
        start = int(starts[index])
        spans.append((start, length))
        rows.append(np.arange(start, start + length, dtype=np.int64))
        offsets.append(offsets[-1] + length)
    if not spans:
        return None
    return WholePrompt(
        spans, torch.from_numpy(np.concatenate(rows)).to(runner.device, non_blocking=True),
        torch.tensor(offsets, dtype=torch.int32).to(runner.device, non_blocking=True),
        max(length for _, length in spans), int(starts[-1]), offsets[-1],
    )


def _attach(metadata, plan):
    if not isinstance(metadata, dict):
        raise RuntimeError("Unexpected vLLM attention metadata")
    full_attention = 0
    for layer in {id(value): value for value in metadata.values()}.values():
        module = type(layer).__module__.rsplit(".", 1)[-1]
        if module in LINEAR_METADATA:
            continue
        if type(layer).__name__ != "FlashAttentionMetadata":
            raise RuntimeError(f"Unexpected full attention backend metadata from {module}")
        if (layer.num_actual_tokens < plan.scheduled or layer.causal is not True
                or layer.use_cascade or getattr(layer, "mm_prefix_query_range_tensor", None) is not None
                or getattr(layer, "rswa_prefix_lens", None) is not None):
            raise RuntimeError("Expected plain FLASH_ATTN metadata for a whole-prompt readout")
        layer.aixdecision_prefill = plan
        full_attention += 1
    if not full_attention:
        raise RuntimeError("No full attention layers were found for the scheduled prompts")


def _patch_runner(module):
    from vllm.v1.kv_cache_interface import AttentionSpec

    runner = module.GPUModelRunner
    init = runner.__init__
    initialize_backends = runner.initialize_attn_backend
    build_metadata = runner._build_attention_metadata
    signature = inspect.signature(build_metadata)

    def init_patched(self, *args, **kwargs):
        init(self, *args, **kwargs)
        scheduler, cache, parallel = self.scheduler_config, self.cache_config, self.parallel_config
        config = self.model_config
        model_file = Path(config.model) / "config.json"
        if json.loads(model_file.read_text()).get("jev_prompt_attention") != "bidirectional":
            raise RuntimeError("The vLLM adapter needs a bidirectional model configuration")
        if (scheduler.enable_chunked_prefill or getattr(scheduler, "long_prefill_token_threshold", 0)
                or scheduler.max_num_batched_tokens < config.max_model_len or cache.enable_prefix_caching
                or getattr(cache, "kv_sharing_fast_prefill", False)
                or str(cache.cache_dtype) not in ("auto", "bfloat16", "float16")
                or self.speculative_config is not None or getattr(parallel, "decode_context_parallel_size", 1) != 1
                or getattr(parallel, "prefill_context_parallel_size", 1) != 1 or getattr(parallel, "use_ubatching", False)
                or config.is_encoder_decoder or not config.enforce_eager):
            raise RuntimeError("The vLLM adapter requires eager whole-prompt prefill and a BF16/FP16 cache")
        self.aixdecision_bidirectional = True

    def backends_patched(self, *args, **kwargs):
        initialize_backends(self, *args, **kwargs)
        names = {group.backend.get_name() for groups in self.attn_groups for group in groups
                 if isinstance(group.kv_cache_spec, AttentionSpec)}
        if names != {"FLASH_ATTN"}:
            raise RuntimeError(f"Expected FLASH_ATTN on all full attention layers, found {sorted(names)}")
        LOG.info("aiXdecision whole-prompt bidirectional attention is active")

    def metadata_patched(self, *args, **kwargs):
        result = build_metadata(self, *args, **kwargs)
        bound = signature.bind(self, *args, **kwargs)
        bound.apply_defaults()
        fields = bound.arguments
        if (getattr(self, "aixdecision_warming_up", False) or fields["for_cudagraph_capture"]
                or fields["num_scheduled_tokens"] is None or fields["max_query_len"] <= 1):
            return result
        plan = _plan(self, fields["num_reqs"], fields["num_scheduled_tokens"])
        if plan is not None:
            _attach(result[0], plan)
        return result

    runner.__init__ = init_patched
    runner.initialize_attn_backend = backends_patched
    runner._build_attention_metadata = metadata_patched


def _replace_prompt_attention(impl, plan, query, key, value, output):
    from vllm.v1.attention.backends.fa_utils import flash_attn_varlen_func

    if (key is None or value is None or impl.alibi_slopes is not None or impl.sinks is not None
            or impl.kv_cache_dtype.startswith("fp8") or impl.dcp_world_size > 1):
        raise RuntimeError("Unsupported FLASH_ATTN configuration for whole-prompt readout")
    kw = dict(softmax_scale=impl.scale, causal=False, window_size=list(impl.sliding_window),
              softcap=impl.logits_soft_cap, fa_version=impl.vllm_flash_attn_version,
              num_splits=1 if impl.batch_invariant_enabled else 0)
    if plan.rows >= LEAN_ROWS and output.dtype == query.dtype:
        import torch

        if plan.split_offsets is None:
            plan.split_offsets = [torch.tensor([0, length], dtype=torch.int32, device=query.device)
                                  for _, length in plan.spans]
        for (start, length), offsets in zip(plan.spans, plan.split_offsets, strict=True):
            span = slice(start, start + length)
            flash_attn_varlen_func(q=query[span], k=key[span], v=value[span], max_seqlen_q=length,
                                   cu_seqlens_q=offsets, max_seqlen_k=length, cu_seqlens_k=offsets,
                                   out=output[span], **kw)
        return
    q, k, v = (tensor.index_select(0, plan.indices) for tensor in (query, key, value))
    updated = flash_attn_varlen_func(q=q, k=k, v=v, max_seqlen_q=plan.max_length, cu_seqlens_q=plan.offsets,
                                    max_seqlen_k=plan.max_length, cu_seqlens_k=plan.offsets, **kw)
    output.index_copy_(0, plan.indices, updated.to(output.dtype))


def _patch_flash(module):
    from vllm.v1.attention.backend import AttentionType

    impl = module.FlashAttentionImpl
    original = impl.forward

    def forward(self, layer, query, key, value, kv_cache, attn_metadata, output=None, output_scale=None,
                output_block_scale=None):
        global FIXUPS
        result = original(self, layer, query, key, value, kv_cache, attn_metadata, output=output,
                          output_scale=output_scale, output_block_scale=output_block_scale)
        plan = getattr(attn_metadata, "aixdecision_prefill", None)
        if plan is not None and self.attn_type == AttentionType.DECODER:
            _replace_prompt_attention(self, plan, query, key, value, output)
            FIXUPS += 1
        return result

    impl.forward = forward


def _patch_worker(module):
    worker = module.Worker
    original_init = worker.init_device
    original_warmup = module.warmup_kernels

    def init_device(self):
        original_init(self)
        if not getattr(self.model_runner, "aixdecision_bidirectional", False):
            raise RuntimeError("The vLLM worker did not load the aiXdecision V1 attention adapter")

    def attention_status(self):
        return {"active": self.model_runner.aixdecision_bidirectional, "fixup_calls": FIXUPS, "runner": "V1"}

    def warmup(runner, *args, **kwargs):
        runner.aixdecision_warming_up = True
        try:
            return original_warmup(runner, *args, **kwargs)
        finally:
            runner.aixdecision_warming_up = False

    worker.init_device = init_device
    worker.aixdecision_attention_status = attention_status
    module.warmup_kernels = warmup


class _PatchedLoader(importlib.abc.Loader):
    def __init__(self, loader, patch):
        self.loader = loader
        self.patch = patch

    def create_module(self, spec):
        return self.loader.create_module(spec)

    def exec_module(self, module):
        self.loader.exec_module(module)
        self.patch(module)


class _AttentionImports(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name not in HOOKS:
            return None
        for finder in sys.meta_path:
            if finder is self or not hasattr(finder, "find_spec"):
                continue
            spec = finder.find_spec(name, path, target)
            if spec is not None:
                spec.loader = _PatchedLoader(spec.loader, HOOKS[name])
                return spec
        return None


def plugin() -> None:
    if HOOKS:
        return
    if version("vllm") != "0.31.0":
        raise RuntimeError("The aiXdecision attention adapter requires vLLM 0.31.0")
    HOOKS.update({
        "vllm.v1.worker.gpu_model_runner": _patch_runner,
        "vllm.v1.attention.backends.flash_attn": _patch_flash,
        "vllm.v1.worker.gpu_worker": _patch_worker,
    })
    sys.meta_path.insert(0, _AttentionImports())
    for name, patch in HOOKS.items():
        if name in sys.modules:
            patch(sys.modules[name])
