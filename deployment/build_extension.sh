#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu

work=${1:?Pass the runtime dependency directory}
source="$work/sources/causal_conv1d-1.6.2.post1.tar.gz"
digest=245e314ea21064ded7a5bf6b3b842b644aa6f92e45cecfe3e935629744c35ff4
mkdir -p "$work/built" "$work/tmp" "$work/cache"
export TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache"
export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
printf '%s  %s\n' "$digest" "$source" | sha256sum -c -
test "$(python -c 'import torch; print(torch.__version__)')" = '2.11.0+cu130'
command -v nvcc >/dev/null
command -v c++ >/dev/null

export CAUSAL_CONV1D_FORCE_BUILD=TRUE MAX_JOBS=${MAX_JOBS:-4}
export TORCH_CUDA_ARCH_LIST=${TORCH_CUDA_ARCH_LIST:-8.0;8.6;8.9;9.0+PTX}

python -m pip wheel --no-index --no-deps --no-build-isolation \
  --wheel-dir "$work/built" "$source"
