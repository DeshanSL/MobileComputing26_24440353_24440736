# E2 sessions (unplugged, on-device trace)
`A0_partial_logcat_wrapped/` = PILOT only: first A0 session with the old 30-message / 40 s trace. Its logcat buffer wrapped, so only repeat 3 is complete. Not used in comparisons.
Real sessions use the 40-message trace (mean gap 20 s) and the on-device log file `blk_pipe.log`.

## Results (sessions run 2026-12-30, one app build, hotspot 0% loss, phone unplugged, screen off)
Same trace in all three: 40 SMS x 3 repeats (737.5 s each). Build: profile APK of 2026-12-27 10:19. The app was opened once before each session (see "Controls").

| Session | Requests per repeat | Radio bursts per repeat | Modelled energy per repeat (J) | Staleness p50 (s) | Staleness p95 (s) | Staleness max (s) | Unanswered | Charge counter drop (whole session) |
|---|---|---|---|---|---|---|---|---|
| A0 (one POST per SMS) | 42 / 40 / 42 | 21 / 23 / 20 | 293.7 / 323.7 / 318.0 | 1.3 to 1.4 | 2.1 to 22.1 | 6 to 62 | 0 | 28.1 mAh |
| A1, window 120 s | 4 / 4 / 5 | 2 / 2 / 4 | 21.0 / 21.0 / 41.2 | about 200 | 365 / 366 / 756 | 372 / 371 / 772 | 0 | 16.1 mAh |
| A1, window 300 s | 3 / 4 / 5 | 2 / 2 / 4 | 20.7 / 21.0 / 41.2 | 200 / 378 / 346 | 349 / 655 / 605 | 1018 / 683 / 621 | 0 | 8.0 mAh |

Means: A0 311.8 J, A1 120 s 27.7 J, A1 300 s 27.6 J per repeat (modelled, about 91% lower). Charge counter start/end (uAh): A0 1,702,360 to 1,674,255; A1_w120 1,678,270 to 1,662,210; A1_w300 1,666,225 to 1,658,195.

Reading the results:
- Batching cut requests from about 41 to about 4 per repeat and bursts from about 21 to 2 to 4. Nothing was lost (0 unanswered in 360 messages).
- **The window is not a guaranteed delay.** Median staleness was about 200 s for a 120 s window and up to 378 s for a 300 s window; the worst message waited 1,018 s. The flush is a WorkManager job; the raw battery history shows the app's jobs running about every 9 to 10 minutes while the device was in light/deep idle. This is consistent with Doze and standby-quota deferral (not proven; the history does not show every job event). A0 does not show it because each SMS is sent inside the trace alarm's temporary exemption.
- **Measured energy follows the model's direction, not its size.** The model says about 91% less; the charge counter says 43% less (120 s) and 71% less (300 s). The model counts only radio energy, while the device floor (CPU wake-ups for every injected SMS, screen-off idle) is the same in all sessions. The counter moves in steps of about 4 mAh (7, 4 and 2 steps), and each condition has one reading for the whole session, so the 120 s versus 300 s difference (2 steps) is within noise and the model (equal energy for the two) is the better guide there.
- Injection lateness (planned versus actual) was p50 1.2 to 1.4 s, p95 6.9 to 7.2 s in all sessions, so the trace player is not a confound between conditions.

## Controls and limits
- All three sessions used the same build and started from the active standby bucket (the app was launched once beforehand). **Without that, the app sat in the "rare" bucket and WorkManager jobs did not run** (found on 2026-12-29; `am get-standby-bucket` returned 40).
- Start levels were 42, 41 and 41% (charge counter values above); n = 1 session per condition.
- `batterystats.txt` is kept locally but not committed: it lists every app installed on the phone. The numbers used are in this table and in `analyze_e2.py` output.

