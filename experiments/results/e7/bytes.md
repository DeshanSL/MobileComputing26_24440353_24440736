| N | changes k | delta bytes (raw / gzip) | full re-download bytes (raw / gzip) | full / delta | requests delta / full | today's first page (raw) | cache == server |
|---|---|---|---|---|---|---|---|
| 1000 | 1 | 694 / 447 | 520,882 / 41,024 | 751x | 1 / 6 | 26,122 | True |
| 1000 | 10 | 6,383 / 1,529 | 525,220 / 42,507 | 82x | 1 / 6 | 26,122 | True |
| 1000 | 100 | 58,420 / 10,035 | 563,930 / 53,886 | 10x | 1 / 6 | 26,485 | True |
| 10000 | 1 | 697 / 449 | 5,222,363 / 427,465 | 7493x | 1 / 51 | 26,145 | True |
| 10000 | 10 | 6,415 / 1,538 | 5,226,711 / 428,929 | 815x | 1 / 51 | 26,145 | True |
| 10000 | 100 | 58,591 / 10,071 | 5,265,481 / 442,809 | 90x | 1 / 51 | 26,145 | True |

Initial snapshot (empty cache, one-time cost): N=1000: 551,873 bytes in 5 requests, N=10000: 5,548,105 bytes in 50 requests
