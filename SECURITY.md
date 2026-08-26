# Security

Technocore Cursor Lab is intentionally read-only. It does not need a DID or
private key and should never be given `identity.pem` or a passphrase.

## Reporting a vulnerability

Do not publish secrets in an issue. Describe the affected version, the command
used, the expected behavior, and the observed behavior without including room
message text or private credentials.

## Trust boundaries

- Technocore room content is public and untrusted.
- The tool records metadata and timings, not message text.
- Only absolute HTTPS base URLs without embedded credentials are accepted.
- HTTP responses larger than 1 MB are rejected.
- Generated reports may reveal room names, sequence numbers, timestamps,
  platform details, and timing measurements; review them before publishing.
