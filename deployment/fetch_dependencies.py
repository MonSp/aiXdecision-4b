# SPDX-License-Identifier: Apache-2.0
"""Populate a build directory with the pinned dependencies from upstream."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import urllib.request

MANIFEST = Path(__file__).with_name('runtime-inputs.json')


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def materialize(entry, output, cache_roots, offline):
    relative = PurePosixPath(entry['path'])
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError(f'Invalid dependency path: {relative}')
    target = output.joinpath(*relative.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and sha(target) == entry['sha256']:
        return
    partial = target.with_suffix(target.suffix + '.partial')
    cached = next((root / relative for root in cache_roots if (root / relative).is_file()), None)
    try:
        if cached:
            shutil.copyfile(cached, partial)
        else:
            if offline:
                raise FileNotFoundError(f'Dependency missing from the cache: {relative}')
            if not entry['url'].startswith('https://'):
                raise ValueError(f'Expected an HTTPS source: {relative}')
            with urllib.request.urlopen(entry['url'], timeout=180) as response, partial.open('wb') as stream:
                shutil.copyfileobj(response, stream, 8 << 20)
        if sha(partial) != entry['sha256']:
            raise ValueError(f'Dependency SHA256 differs: {relative}')
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    print(f'verified {relative}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=MANIFEST)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, action='append', default=[])
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    assets = [manifest[key] for key in ('source', 'cuda_compat') if key in manifest]
    for entry in [*manifest['wheels'], *assets]:
        materialize(entry, args.output, args.cache, args.offline)


if __name__ == '__main__':
    main()
