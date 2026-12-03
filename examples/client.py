# SPDX-License-Identifier: Apache-2.0
"""Send a Luna Decisions example with the Python standard library."""
import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "HTTP redirects are disabled", headers, fp)


_OPENER = build_opener(_RejectRedirects())


def decide(url, payload, timeout=120, api_key=None):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(url, data=json.dumps(payload, ensure_ascii=False).encode(), headers=headers, method="POST")
    with _OPENER.open(request, timeout=timeout) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--url", default="http://127.0.0.1:8090/v1/decisions")
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    payload = json.loads(args.request.read_text(encoding="utf-8"))
    try:
        result = decide(args.url, payload, args.timeout, os.environ.get("AIXDECISION_API_KEY"))
    except HTTPError as error:
        raise SystemExit(f"HTTP {error.code}: {error.read().decode(errors='replace')}") from None
    except URLError as error:
        raise SystemExit(f"Connection failed: {error.reason}") from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
