# SPDX-License-Identifier: Apache-2.0
"""Build and optionally send the tool_selection Decision request."""

import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "HTTP redirects are disabled", headers, fp)


_OPENER = build_opener(_RejectRedirects())


MODEL = "aiXdecision-261115"
TASK = "tool_selection"
EVIDENCE_FIELDS = {
    "goal": "user_request",
    "current_state": "state_snapshot",
    "available_tools": "tool_inventory",
}
QUESTION = {
    "name": TASK,
    "type": "choice",
    "instructions": "Choose the available next tool that most directly obtains the missing evidence for the goal. Use what has already been observed and the tools' stated prerequisites.",
}


def extract_evidence(trajectory):
    """Read the latest event of each relevant type before the decision."""
    latest = {}
    seen = set()
    for event in trajectory["events"]:
        event_id = event["id"]
        if event_id in seen:
            raise ValueError(f"Duplicate trajectory event ID: {event_id}")
        seen.add(event_id)
        if event_id == trajectory["decision_at"]:
            if event["type"] != "decision_point" or event["data"]["task"] != TASK:
                raise ValueError(f"The decision point must match {TASK}.")
            break
        latest[event["type"]] = event
    else:
        raise ValueError("The decision_at event is missing.")

    evidence = {}
    sources = {}
    for field, event_type in EVIDENCE_FIELDS.items():
        event = latest.get(event_type)
        if event is None or field not in event["data"] or event["data"][field] is None:
            raise ValueError(f"Missing {field} in the latest {event_type} before the decision.")
        evidence[field] = event["data"][field]
        sources[field] = {"event_id": event["id"], "source": event["source"]}
    return {**evidence, "sources": sources}


def build_request(trajectory, model=MODEL):
    evidence = extract_evidence(trajectory)
    question = dict(QUESTION)
    question["choices"] = [
        {"value": item["id"], "description": item["description"]}
        for item in evidence["available_tools"]
    ]
    values = [item["value"] for item in question["choices"]]
    if not 2 <= len(values) <= 255 or len(values) != len(set(values)):
        raise ValueError("Provide 2–255 distinct candidate IDs.")
    return {
        "model": model,
        "input": [{"role": "user", "content": [{"type": "input_json", "data": evidence}]}],
        "questions": [question],
    }


def send_request(url, payload):
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("AIXDECISION_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    with _OPENER.open(Request(url, data=body, headers=headers, method="POST"), timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory", type=Path)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--url", help="Full /v1/decisions URL. Omit to print the request.")
    args = parser.parse_args()
    try:
        trajectory = json.loads(args.trajectory.read_text(encoding="utf-8"))
        result = build_request(trajectory, args.model)
        if args.url:
            result = send_request(args.url, result)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except HTTPError as exc:
        parser.exit(1, f"Decision API returned HTTP {exc.code}.\n")
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
