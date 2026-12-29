| case | N | variant | p50 ms | p95 ms | docs read | heap MB (max) | runs |
|---|---|---|---|---|---|---|---|
| list_first_30d | 1000 | V0 baseline | 2.3 | 3.5 | 60 | 29 | 3x100 |
| list_first_30d | 1000 | V1 indexed pages | 1.5 | 2.6 | 51 | 22 | 3x100 |
| list_first_30d | 1000 | V2 daily totals | 2.4 | 3.6 | 60 | 29 | 3x100 |
| list_first_30d | 1000 | V1+V2 | 1.4 | 2.2 | 51 | 23 | 3x100 |
| list_first_30d | 10000 | V0 baseline | 11.2 | 13.0 | 726 | 39 | 3x100 |
| list_first_30d | 10000 | V1 indexed pages | 1.3 | 1.9 | 51 | 36 | 3x100 |
| list_first_30d | 10000 | V2 daily totals | 11.0 | 14.4 | 726 | 39 | 3x100 |
| list_first_30d | 10000 | V1+V2 | 1.4 | 2.2 | 51 | 36 | 3x100 |
| list_first_30d | 100000 | V0 baseline | 100.6 | 129.7 | 7604 | 126 | 3x100 |
| list_first_30d | 100000 | V1 indexed pages | 1.6 | 2.3 | 51 | 98 | 3x100 |
| list_first_30d | 100000 | V2 daily totals | 115.4 | 149.1 | 7602 | 277 | 3x100 |
| list_first_30d | 100000 | V1+V2 | 1.7 | 2.5 | 51 | 98 | 3x100 |
| list_first_all | 1000 | V0 baseline | 3.1 | 4.8 | 1000 | 32 | 3x100 |
| list_first_all | 1000 | V1 indexed pages | 1.5 | 2.5 | 51 | 25 | 3x100 |
| list_first_all | 1000 | V2 daily totals | 3.0 | 4.2 | 1000 | 32 | 3x100 |
| list_first_all | 1000 | V1+V2 | 1.4 | 2.2 | 51 | 25 | 3x100 |
| list_first_all | 10000 | V0 baseline | 22.0 | 29.3 | 10000 | 40 | 3x100 |
| list_first_all | 10000 | V1 indexed pages | 1.3 | 2.1 | 51 | 35 | 3x100 |
| list_first_all | 10000 | V2 daily totals | 21.3 | 29.6 | 10000 | 40 | 3x100 |
| list_first_all | 10000 | V1+V2 | 1.4 | 2.3 | 51 | 35 | 3x100 |
| list_first_all | 100000 | V0 baseline | 361.8 | 426.6 | 100000 | 159 | 3x100 |
| list_first_all | 100000 | V1 indexed pages | 1.5 | 2.0 | 51 | 93 | 3x100 |
| list_first_all | 100000 | V2 daily totals | 373.2 | 452.7 | 100000 | 151 | 3x100 |
| list_first_all | 100000 | V1+V2 | 1.6 | 2.4 | 51 | 93 | 3x100 |
| list_deep_all | 1000 | V0 baseline | 3.2 | 4.5 | 1000 | 33 | 3x100 |
| list_deep_all | 1000 | V1 indexed pages | 1.4 | 2.2 | 51 | 31 | 3x100 |
| list_deep_all | 1000 | V2 daily totals | 3.1 | 4.4 | 1000 | 33 | 3x100 |
| list_deep_all | 1000 | V1+V2 | 1.6 | 2.4 | 51 | 25 | 3x100 |
| list_deep_all | 10000 | V0 baseline | 22.2 | 30.6 | 10000 | 41 | 3x100 |
| list_deep_all | 10000 | V1 indexed pages | 1.4 | 2.5 | 51 | 38 | 3x100 |
| list_deep_all | 10000 | V2 daily totals | 22.2 | 29.6 | 10000 | 41 | 3x100 |
| list_deep_all | 10000 | V1+V2 | 1.4 | 2.7 | 51 | 38 | 3x100 |
| list_deep_all | 100000 | V0 baseline | 381.1 | 449.4 | 100000 | 125 | 3x100 |
| list_deep_all | 100000 | V1 indexed pages | 1.6 | 2.1 | 51 | 98 | 3x100 |
| list_deep_all | 100000 | V2 daily totals | 387.6 | 471.5 | 100000 | 112 | 3x100 |
| list_deep_all | 100000 | V1+V2 | 1.6 | 2.2 | 51 | 98 | 3x100 |
| list_filtered_all | 1000 | V0 baseline | 3.2 | 4.7 | 1000 | 33 | 3x100 |
| list_filtered_all | 1000 | V1 indexed pages | 1.4 | 2.3 | 51 | 31 | 3x100 |
| list_filtered_all | 1000 | V2 daily totals | 3.0 | 4.2 | 1000 | 33 | 3x100 |
| list_filtered_all | 1000 | V1+V2 | 1.5 | 2.2 | 51 | 32 | 3x100 |
| list_filtered_all | 10000 | V0 baseline | 23.9 | 31.4 | 10000 | 43 | 3x100 |
| list_filtered_all | 10000 | V1 indexed pages | 1.7 | 2.9 | 51 | 39 | 3x100 |
| list_filtered_all | 10000 | V2 daily totals | 23.1 | 31.5 | 10000 | 42 | 3x100 |
| list_filtered_all | 10000 | V1+V2 | 1.4 | 2.2 | 51 | 39 | 3x100 |
| list_filtered_all | 100000 | V0 baseline | 357.3 | 440.8 | 100000 | 104 | 3x100 |
| list_filtered_all | 100000 | V1 indexed pages | 1.8 | 2.4 | 51 | 99 | 3x100 |
| list_filtered_all | 100000 | V2 daily totals | 399.9 | 469.3 | 100000 | 103 | 3x100 |
| list_filtered_all | 100000 | V1+V2 | 1.8 | 2.7 | 51 | 99 | 3x100 |
| summary_30d | 1000 | V0 baseline | 1.9 | 3.1 | 60 | 34 | 3x100 |
| summary_30d | 1000 | V1 indexed pages | 2.0 | 2.9 | 60 | 33 | 3x100 |
| summary_30d | 1000 | V2 daily totals | 1.7 | 2.3 | 22 | 23 | 3x100 |
| summary_30d | 1000 | V1+V2 | 1.5 | 2.1 | 22 | 23 | 3x100 |
| summary_30d | 10000 | V0 baseline | 12.0 | 14.3 | 726 | 42 | 3x100 |
| summary_30d | 10000 | V1 indexed pages | 11.1 | 14.5 | 726 | 42 | 3x100 |
| summary_30d | 10000 | V2 daily totals | 1.5 | 2.2 | 52 | 35 | 3x100 |
| summary_30d | 10000 | V1+V2 | 1.5 | 2.1 | 52 | 35 | 3x100 |
| summary_30d | 100000 | V0 baseline | 101.8 | 151.1 | 7604 | 119 | 3x100 |
| summary_30d | 100000 | V1 indexed pages | 114.2 | 156.0 | 7602 | 148 | 3x100 |
| summary_30d | 100000 | V2 daily totals | 1.7 | 2.8 | 265 | 90 | 3x100 |
| summary_30d | 100000 | V1+V2 | 1.6 | 2.5 | 265 | 91 | 3x100 |
| summary_all | 1000 | V0 baseline | 3.0 | 4.6 | 1000 | 35 | 3x100 |
| summary_all | 1000 | V1 indexed pages | 3.1 | 4.5 | 1000 | 35 | 3x100 |
| summary_all | 1000 | V2 daily totals | 2.0 | 2.7 | 319 | 31 | 3x100 |
| summary_all | 1000 | V1+V2 | 1.9 | 2.7 | 319 | 31 | 3x100 |
| summary_all | 10000 | V0 baseline | 25.1 | 34.3 | 10000 | 44 | 3x100 |
| summary_all | 10000 | V1 indexed pages | 23.1 | 37.9 | 10000 | 44 | 3x100 |
| summary_all | 10000 | V2 daily totals | 2.2 | 3.6 | 400 | 39 | 3x100 |
| summary_all | 10000 | V1+V2 | 2.2 | 3.5 | 400 | 39 | 3x100 |
| summary_all | 100000 | V0 baseline | 400.0 | 488.5 | 100000 | 192 | 3x100 |
| summary_all | 100000 | V1 indexed pages | 415.6 | 482.0 | 100000 | 279 | 3x100 |
| summary_all | 100000 | V2 daily totals | 2.3 | 3.8 | 400 | 93 | 3x100 |
| summary_all | 100000 | V1+V2 | 2.5 | 3.8 | 400 | 94 | 3x100 |

### Largest size (N = 100000): median p50 in ms and documents read

| case | V0 baseline | V1 indexed pages | V2 daily totals | V1+V2 |
|---|---|---|---|---|
| list_first_30d | 100.6 ms / 7604 | 1.6 ms / 51 | 115.4 ms / 7602 | 1.7 ms / 51 |
| list_first_all | 361.8 ms / 100000 | 1.5 ms / 51 | 373.2 ms / 100000 | 1.6 ms / 51 |
| list_deep_all | 381.1 ms / 100000 | 1.6 ms / 51 | 387.6 ms / 100000 | 1.6 ms / 51 |
| list_filtered_all | 357.3 ms / 100000 | 1.8 ms / 51 | 399.9 ms / 100000 | 1.8 ms / 51 |
| summary_30d | 101.8 ms / 7604 | 114.2 ms / 7602 | 1.7 ms / 265 | 1.6 ms / 265 |
| summary_all | 400.0 ms / 100000 | 415.6 ms / 100000 | 2.3 ms / 400 | 2.5 ms / 400 |
