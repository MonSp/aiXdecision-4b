#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu

if [ -d /work ] && [ -w /work ]; then
  mkdir -p /work/cache /work/tmp
fi

compat_dir=""
for candidate in /usr/local/cuda-13.0/compat /usr/local/cuda/compat; do
  if [ -d "$candidate" ]; then
    compat_dir="$candidate"
    break
  fi
done

if [ -n "$compat_dir" ]; then
  compat_ver=""
  for f in "$compat_dir"/libcuda.so.*.*; do
    [ -e "$f" ] && compat_ver="${f##*libcuda.so.}" && break
  done
  host_ver=""
  for f in /usr/local/nvidia/lib64/libcuda.so.*.* /usr/local/nvidia/lib/libcuda.so.*.* /usr/lib/x86_64-linux-gnu/libcuda.so.*.*; do
    [ -e "$f" ] && host_ver="${f##*libcuda.so.}" && break
  done
  if [ -n "$compat_ver" ] && [ -n "$host_ver" ] && command -v dpkg >/dev/null 2>&1 \
     && dpkg --compare-versions "$host_ver" lt "$compat_ver"; then
    case ":${LD_LIBRARY_PATH:-}:" in
      *":$compat_dir:"*) ;;
      *) export LD_LIBRARY_PATH="${compat_dir}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ;;
    esac
  fi
fi

exec "$@"
