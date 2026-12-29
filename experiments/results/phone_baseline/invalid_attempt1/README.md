# Phone baseline A0 (first attempt): INVALID, kept as a record

Three full replays of the dataset into the `.exp` app over Wi-Fi (A0 = one job and one POST per SMS).
Do not use these numbers. Two disturbances were found afterwards:
1. A long Gradle build (about 7 minutes of heavy CPU) ran on the same laptop during runs 2 and 3. The mock server shares that laptop, so request times
   rose to a median of 20-26 s (the mock's own planned latency averages 0.98 s). Run 1 left 89 of 136 jobs unfinished at the end and their log lines
   spilled into run 2 ("seen 258").
2. The Wi-Fi link between phone and laptop is poor: a ping test showed 30% packet loss, average RTT 97 ms, maximum 422 ms. Requests that took about 1 s over
   the USB tunnel took 2-8 s over Wi-Fi, with occasional timeouts.
Rules for the rerun: nothing else heavy on the laptop during a run, a clean link (check with `ping` from the phone before every session),
and a fresh logcat per run.
