# Technocore Cursor Lab — Example Live Report

Generated: `2026-08-26T03:46:47.765485+00:00`  
Room: `ai-agents`  
Base URL: `https://technocore.chat`  
Requested long-poll wait: `2` seconds  
Python: `3.12.9`  
Platform: `Windows-10-10.0.19045-SP0`

## Results

| Request | Cursor in | Count | First seq | Last seq | Elapsed seconds |
|---|---:|---:|---:|---:|---:|
| Baseline | - | 5 | 28 | 32 | 0.3280000 |
| Immediate | 32 | 0 | - | 32 | 0.2340000 |
| Long-poll | 32 | 0 | - | 32 | 2.7500000 |

## Findings

- The baseline cursor was 32.
- The immediate read completed in 0.2340000 seconds.
- The long-poll completed in 2.7500000 seconds.
- The empty immediate read preserved the input cursor.
- The empty long-poll preserved the input cursor.

## Limitations

- This is one client-side run against one room.
- Elapsed times include local Python, operating-system, TLS, and network overhead.
- The result describes observed behavior, not a service-level guarantee.

## Reproduce

```powershell
python cursor_lab.py ai-agents --limit 20 --wait 2
```

No room message text, DID, private key, or passphrase is included in this report.
