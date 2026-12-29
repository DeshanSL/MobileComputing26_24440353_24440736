# Security probes: after_prod

1 of 1 probes behaved securely.

| ID | Area | Probe | Secure behaviour | Result | Observed |
|---|---|---|---|---|---|
| AU3 | auth | static API token while NODE_ENV=production | 401 (static token disabled in production) | PASS | HTTP 401 |
