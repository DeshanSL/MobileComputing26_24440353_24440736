# Security probes: after

22 of 22 probes behaved securely.

| ID | Area | Probe | Secure behaviour | Result | Observed |
|---|---|---|---|---|---|
| AU1 | auth | no token | 401 | PASS | HTTP 401 |
| AU2 | auth | garbage bearer token | 401 | PASS | HTTP 401 in 0.4s |
| IV1 | input | malformed JSON | 400 | PASS | HTTP 400 |
| IV2 | input | 1 MB request body | 413 | PASS | HTTP 413 |
| IV3 | input | sender of wrong type | 400 | PASS | HTTP 400 |
| IV4 | input | SMS body of 50,000 characters (an SMS is at most about 1,600) | 400 or 413 | PASS | HTTP 400 |
| IV5 | input | received_at is not a date | 400 (and never 500) | PASS | HTTP 400 |
| IV6 | input | sender of 5,000 characters | 400 | PASS | HTTP 400 |
| IV7 | input | query type confusion (arrays / objects in filters) | no 5xx | PASS | HTTP 400 |
| IV8 | input | category of 10,000 characters | 400 | PASS | HTTP 400 |
| IV9 | input | batch of 101 messages (limit 100) | 400 | PASS | HTTP 400 |
| IL1 | headers | X-Powered-By header | absent | PASS | x-powered-by=None |
| IL2 | headers | X-Content-Type-Options | nosniff | PASS | nosniff |
| IL3 | headers | Cache-Control on /transactions | no-store | PASS | no-store |
| IL5 | privacy | SMS body text in the server log | absent | PASS | canary not found in log (493 chars read) |
| LO1 | llm-output | model returns an absurd amount (1e15) that is not in the SMS | not stored (4xx/422) | PASS | HTTP 422 |
| LO2 | llm-output | model returns a 5,800-character category | category replaced or rejected | PASS | HTTP 201; long categories stored: 0 |
| LO3 | llm-output | model returns a 20,000-character merchant | truncated or rejected | PASS | HTTP 201; long merchants stored: 0 |
| LO4 | llm-output | model returns an invalid received_at | no 5xx; SMS time used | PASS | HTTP 201 |
| LO5 | llm-output | non-transaction SMS makes the (manipulated) model invent a transaction | not stored | PASS | HTTP 422; forged rows stored: 0 |
| RL2 | abuse | 300 distinct SMS in a burst from one client (each costs an LLM call) | LLM calls capped (429s) | PASS | 291 of 300 answered 429; 9 LLM calls made |
| RL1 | abuse | 300 authenticated reads in a burst from one client | some 429 (rate limited) | PASS | 60 of 300 answered 429 in 0.6s |
