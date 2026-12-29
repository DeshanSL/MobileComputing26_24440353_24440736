# Security probes: before

4 of 22 probes behaved securely.

| ID | Area | Probe | Secure behaviour | Result | Observed |
|---|---|---|---|---|---|
| AU1 | auth | no token | 401 | PASS | HTTP 401 |
| AU2 | auth | garbage bearer token | 401 | PASS | HTTP 401 in 0.8s |
| IV1 | input | malformed JSON | 400 | FAIL | HTTP 500 |
| IV2 | input | 1 MB request body | 413 | FAIL | HTTP 500 |
| IV3 | input | sender of wrong type | 400 | PASS | HTTP 400 |
| IV4 | input | SMS body of 50,000 characters (an SMS is at most about 1,600) | 400 or 413 | FAIL | HTTP 422 |
| IV5 | input | received_at is not a date | 400 (and never 500) | FAIL | HTTP 422 |
| IV6 | input | sender of 5,000 characters | 400 | FAIL | HTTP 422 |
| IV7 | input | query type confusion (arrays / objects in filters) | no 5xx | FAIL | HTTP 500 |
| IV8 | input | category of 10,000 characters | 400 | FAIL | HTTP 404 |
| IV9 | input | batch of 101 messages (limit 100) | 400 | PASS | HTTP 400 |
| IL1 | headers | X-Powered-By header | absent | FAIL | x-powered-by=Express |
| IL2 | headers | X-Content-Type-Options | nosniff | FAIL | None |
| IL3 | headers | Cache-Control on /transactions | no-store | FAIL | None |
| IL5 | privacy | SMS body text in the server log | absent | FAIL | canary found in log (15279 chars read) |
| LO1 | llm-output | model returns an absurd amount (1e15) that is not in the SMS | not stored (4xx/422) | FAIL | HTTP 201 |
| LO2 | llm-output | model returns a 5,800-character category | category replaced or rejected | FAIL | HTTP 201; long categories stored: 1 |
| LO3 | llm-output | model returns a 20,000-character merchant | truncated or rejected | FAIL | HTTP 201; long merchants stored: 1 |
| LO4 | llm-output | model returns an invalid received_at | no 5xx; SMS time used | FAIL | HTTP 500 |
| LO5 | llm-output | non-transaction SMS makes the (manipulated) model invent a transaction | not stored | FAIL | HTTP 201; forged rows stored: 1 |
| RL1 | abuse | 300 authenticated reads in a burst from one client | some 429 (rate limited) | FAIL | 0 of 300 answered 429 in 0.6s |
| RL2 | abuse | 300 distinct SMS in a burst from one client (each costs an LLM call) | LLM calls capped (429s) | FAIL | 0 of 300 answered 429; 300 LLM calls made |
