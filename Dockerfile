ARG BASE_IMAGE=pytorch/pytorch:2.11.0-cuda13.0-cudnn9-runtime@sha256:bfbb4a2b4fdba0fefdb428ea737e626d61bb3daf74a16e1ff935bdb03aa7c3f0
FROM ${BASE_IMAGE}
WORKDIR /app

COPY deployment/requirements.lock /app/deployment/requirements.lock
RUN --mount=from=inference_deps,source=/,target=/inputs,ro \
    dpkg-deb -x /inputs/cuda-compat-13-0_580.95.05-0ubuntu1_amd64.deb / \
    && python -m pip install --break-system-packages --no-cache-dir --no-index \
        --no-deps --require-hashes --find-links /inputs/wheels -r deployment/requirements.lock \
    && python -m pip install --break-system-packages --no-cache-dir --no-index \
        --no-deps /inputs/built/causal_conv1d-1.6.2.post1-*.whl \
    && python -m pip check

ENV LD_LIBRARY_PATH=/usr/local/nvidia/lib:/usr/local/nvidia/lib64 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
    TMPDIR=/work/tmp XDG_CACHE_HOME=/work/cache HF_HOME=/work/cache/huggingface \
    TORCH_HOME=/work/cache/torch TRITON_CACHE_DIR=/work/cache/triton \
    TORCH_EXTENSIONS_DIR=/work/cache/torch-extensions TORCHINDUCTOR_CACHE_DIR=/work/cache/inductor \
    CUDA_CACHE_PATH=/work/cache/cuda \
    OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1

COPY --chmod=0755 deployment/entrypoint.sh /app/deployment/entrypoint.sh
COPY aixdecision/ /app/aixdecision/
COPY examples/ /app/examples/
COPY README.md LICENSE NOTICE /app/
EXPOSE 8090
ENTRYPOINT ["/app/deployment/entrypoint.sh", "python", "-m", "aixdecision.server"]
CMD ["--model", "/model", "--host", "0.0.0.0", "--port", "8090"]
