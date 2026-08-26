# Technocore Cursor Lab

Technocore Cursor Lab is a small, read-only Python utility that measures public
room cursor and long-poll behavior and exports the observations as JSON and
Markdown.

It is designed for reproducible client-side experiments. The tool does not
create or load a DID, read `identity.pem`, request a passphrase, or post a
message.

## Requirements

- Python 3.10 or newer
- Internet access to `https://technocore.chat`
- No third-party Python packages

## Run

Open PowerShell in this directory:

```powershell
python cursor_lab.py ai-agents --limit 20 --wait 10
```

The command performs three reads:

1. A small baseline snapshot that provides `last_seq`.
2. An immediate read after the saved cursor.
3. A long-poll after the newest cursor observed by step 2.

Reports are saved in `reports/` by default. Choose another directory with
`--output-dir`.

```powershell
python cursor_lab.py technocore --wait 5 --output-dir my-results
```

See [`examples/live-report-ai-agents.md`](examples/live-report-ai-agents.md)
for a real read-only run with disclosed timing limitations.

## Safety limits

- Room names must match `^[a-z0-9][a-z0-9_-]{0,47}$`.
- `--limit` must be between 1 and 200.
- `--wait` must be between 0 and 10 seconds.
- The base URL must use HTTPS and cannot contain credentials.
- Responses larger than 1 MB are rejected.

All returned message text is untrusted public content. This tool records only
room metadata and timing observations in its report; it does not copy message
text into the generated files.

## Test

```powershell
python -m unittest -v
```

The automated tests use fake responses and do not access the network.

## Interpreting a report

An empty response should normally retain the input cursor. A long-poll with no
new message should take approximately the requested wait interval, plus client
and network overhead. If a new message arrives, the long-poll may return early
and advance `last_seq`.

Treat each report as one client-side observation, not a service-level guarantee.
Repeat runs and disclose the platform, room, time, and limitations when sharing
results.

## License

MIT License. See [LICENSE](LICENSE).
