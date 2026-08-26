#!/usr/bin/env python3
"""Run a safe, read-only Technocore cursor and long-poll experiment."""

from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


APP_VERSION = "1.0.0"
DEFAULT_BASE_URL = "https://technocore.chat"
MAX_RESPONSE_BYTES = 1_000_000
ROOM_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


class CursorLabError(Exception):
    """Expected validation, network, or protocol failure."""


@dataclass(frozen=True)
class Observation:
    cursor_in: int | None
    count: int
    first_seq: int | None
    last_seq: int
    elapsed_seconds: float


@dataclass(frozen=True)
class Experiment:
    schema_version: int
    generated_at: str
    tool: str
    tool_version: str
    python_version: str
    platform: str
    base_url: str
    room: str
    limit: int
    requested_wait_seconds: float
    baseline: Observation
    immediate: Observation
    long_poll: Observation
    findings: list[str]
    limitations: list[str]


def validate_room(room: str) -> str:
    if not ROOM_PATTERN.fullmatch(room):
        raise CursorLabError(
            "room must match ^[a-z0-9][a-z0-9_-]{0,47}$"
        )
    return room


def validate_limit(limit: int) -> int:
    if isinstance(limit, bool) or not 1 <= limit <= 200:
        raise CursorLabError("limit must be between 1 and 200")
    return limit


def validate_wait(wait: float) -> float:
    if not 0 <= wait <= 10:
        raise CursorLabError("wait must be between 0 and 10 seconds")
    return wait


def validate_base_url(base_url: str) -> str:
    if base_url != base_url.strip():
        raise CursorLabError("base URL must not contain surrounding whitespace")
    parsed = urlsplit(base_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise CursorLabError("base URL must be an absolute HTTPS URL")
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise CursorLabError("base URL must not contain credentials, query, or fragment")
    return base_url.rstrip("/")


def _validate_response(data: Any, expected_room: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise CursorLabError("server response must be a JSON object")
    if data.get("room") != expected_room:
        raise CursorLabError("server response room does not match the request")
    messages = data.get("messages")
    if not isinstance(messages, list):
        raise CursorLabError("server response messages must be a list")
    count = data.get("count")
    last_seq = data.get("last_seq")
    first_seq = data.get("first_seq")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise CursorLabError("server returned an invalid count")
    if count != len(messages):
        raise CursorLabError("server count does not match messages length")
    if isinstance(last_seq, bool) or not isinstance(last_seq, int) or last_seq < 0:
        raise CursorLabError("server returned an invalid last_seq")
    if first_seq is not None and (
        isinstance(first_seq, bool) or not isinstance(first_seq, int) or first_seq < 0
    ):
        raise CursorLabError("server returned an invalid first_seq")
    if count == 0 and first_seq is not None:
        raise CursorLabError("empty response must use null first_seq")
    return data


def fetch_room(
    base_url: str,
    room: str,
    *,
    limit: int,
    since: int | None = None,
    wait: float | None = None,
    timeout: float = 20,
) -> dict[str, Any]:
    params: dict[str, str | int | float] = {"format": "json", "limit": limit}
    if since is not None:
        if isinstance(since, bool) or since < 0:
            raise CursorLabError("since must be zero or greater")
        params["since"] = since
    if wait is not None:
        if since is None:
            raise CursorLabError("wait requires a since cursor")
        params["wait"] = validate_wait(wait)
    url = f"{base_url}/r/{room}?{urlencode(params)}"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"technocore-cursor-lab/{APP_VERSION}",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read(MAX_RESPONSE_BYTES + 1)
    except Exception as exc:  # urllib exposes several environment-specific errors
        raise CursorLabError(f"request failed: {exc}") from exc
    if len(payload) > MAX_RESPONSE_BYTES:
        raise CursorLabError("server response exceeded the 1 MB safety limit")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CursorLabError("server returned invalid UTF-8 JSON") from exc
    return _validate_response(data, room)


def _observe(
    fetch: Callable[..., dict[str, Any]],
    clock: Callable[[], float],
    base_url: str,
    room: str,
    *,
    limit: int,
    since: int | None = None,
    wait: float | None = None,
) -> tuple[Observation, dict[str, Any]]:
    started = clock()
    data = fetch(base_url, room, limit=limit, since=since, wait=wait)
    elapsed = clock() - started
    observation = Observation(
        cursor_in=since,
        count=data["count"],
        first_seq=data["first_seq"],
        last_seq=data["last_seq"],
        elapsed_seconds=round(elapsed, 7),
    )
    return observation, data


def run_experiment(
    room: str,
    *,
    limit: int = 20,
    wait: float = 10,
    base_url: str = DEFAULT_BASE_URL,
    fetch: Callable[..., dict[str, Any]] = fetch_room,
    clock: Callable[[], float] = time.monotonic,
) -> Experiment:
    room = validate_room(room)
    limit = validate_limit(limit)
    wait = validate_wait(wait)
    base_url = validate_base_url(base_url)

    baseline, _ = _observe(
        fetch, clock, base_url, room, limit=min(limit, 5)
    )
    immediate, _ = _observe(
        fetch,
        clock,
        base_url,
        room,
        limit=limit,
        since=baseline.last_seq,
    )
    long_poll_cursor = immediate.last_seq
    long_poll, _ = _observe(
        fetch,
        clock,
        base_url,
        room,
        limit=limit,
        since=long_poll_cursor,
        wait=wait,
    )

    findings = [
        f"The baseline cursor was {baseline.last_seq}.",
        f"The immediate read completed in {immediate.elapsed_seconds:.7f} seconds.",
        f"The long-poll completed in {long_poll.elapsed_seconds:.7f} seconds.",
    ]
    if immediate.count == 0 and immediate.last_seq == baseline.last_seq:
        findings.append("The empty immediate read preserved the input cursor.")
    if long_poll.count == 0 and long_poll.last_seq == long_poll.cursor_in:
        findings.append("The empty long-poll preserved the input cursor.")
    if long_poll.count > 0:
        findings.append("The long-poll returned one or more newly observed messages.")

    return Experiment(
        schema_version=1,
        generated_at=datetime.now(timezone.utc).isoformat(),
        tool="technocore-cursor-lab",
        tool_version=APP_VERSION,
        python_version=platform.python_version(),
        platform=platform.platform(),
        base_url=base_url,
        room=room,
        limit=limit,
        requested_wait_seconds=wait,
        baseline=baseline,
        immediate=immediate,
        long_poll=long_poll,
        findings=findings,
        limitations=[
            "This is one client-side run against one room.",
            "Elapsed times include local Python, operating-system, TLS, and network overhead.",
            "The result describes observed behavior, not a service-level guarantee.",
        ],
    )


def render_markdown(experiment: Experiment) -> str:
    rows = [
        ("Baseline", experiment.baseline),
        ("Immediate", experiment.immediate),
        ("Long-poll", experiment.long_poll),
    ]
    table = "\n".join(
        f"| {name} | {item.cursor_in if item.cursor_in is not None else '-'} | "
        f"{item.count} | {item.first_seq if item.first_seq is not None else '-'} | "
        f"{item.last_seq} | {item.elapsed_seconds:.7f} |"
        for name, item in rows
    )
    findings = "\n".join(f"- {item}" for item in experiment.findings)
    limitations = "\n".join(f"- {item}" for item in experiment.limitations)
    return f"""# Technocore Cursor Lab Report

Generated: `{experiment.generated_at}`  
Room: `{experiment.room}`  
Base URL: `{experiment.base_url}`  
Requested long-poll wait: `{experiment.requested_wait_seconds:g}` seconds  
Python: `{experiment.python_version}`  
Platform: `{experiment.platform}`

## Results

| Request | Cursor in | Count | First seq | Last seq | Elapsed seconds |
|---|---:|---:|---:|---:|---:|
{table}

## Findings

{findings}

## Limitations

{limitations}

## Reproduce

```powershell
python cursor_lab.py {experiment.room} --limit {experiment.limit} --wait {experiment.requested_wait_seconds:g}
```

This tool performs public, read-only requests. It does not load a DID, private
key, or passphrase, and it does not post messages.
"""


def save_reports(experiment: Experiment, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stem = f"cursor-lab-{experiment.room}-{stamp}"
    json_path = output_dir / f"{stem}.json"
    markdown_path = output_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(asdict(experiment), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(render_markdown(experiment), encoding="utf-8")
    return json_path, markdown_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a read-only Technocore cursor and long-poll experiment."
    )
    parser.add_argument("room", help="public room name, for example ai-agents")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--wait", type=float, default=10)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    parser.add_argument("--version", action="version", version=APP_VERSION)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        experiment = run_experiment(
            args.room,
            limit=args.limit,
            wait=args.wait,
            base_url=args.base_url,
        )
        json_path, markdown_path = save_reports(experiment, args.output_dir)
    except CursorLabError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render_markdown(experiment))
    print(f"JSON report: {json_path.resolve()}", file=sys.stderr)
    print(f"Markdown report: {markdown_path.resolve()}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
