# Test setup and limitations

Status: **device and laptop filled in (read from the devices); the items still marked `TODO` must be completed before the report.** Anything not filled in here
cannot be reproduced later, and the report's "Experimental setup" and "Limitations" sections
are written from this file.

## 1. Devices and environment

| Item | Value |
|---|---|
| Phone model | Samsung Galaxy `SM-S931B` (SoC `SM8750`), adb serial `RFCY809R3SK` |
| Android version / build | Android 17 (SDK 37), build `CP2A.260605.016.S931BXXSEDZL1` |
| Battery capacity and health | 3900 mAh (estimated by Android); health "good" (Android code 2); cycle count not reported |
| SIM / carrier / network type used | TODO: phone tests so far use Wi-Fi only (laptop hotspot); no cellular measurements yet (E8) |
| Wi-Fi / network | Laptop's own Windows hotspot, `192.168.137.1`, phone at `192.168.137.44`; 30-packet ping: 0% loss, average 9 ms. The home router (Wi-Fi only, no Ethernet) lost 15 to 45% of packets and is not used for measurements |
| Laptop | Windows 11 Pro, AMD Ryzen 5 PRO 7530U, 31.3 GB RAM; plugged in during phone sessions |
| Backend host | The same laptop (mock LLM on :8089, backend on :3000, Node.js, in-memory store) |
| LLM provider and model | **Mock LLM only** (ground-truth replies, assumed lognormal latency, median 900 ms). The real OpenRouter model and Firestore were not used |
| App build type used for measurements | `profile` build of the `.exp` app (`com.budgetlk.app.exp`); **never debug**. Built with Gradle 8.6 offline, JDK 17 |

## 2. What each device is used for

| Goal | Emulator | Real phone |
|---|---|---|
| Functional tests, retry and fault injection, accuracy runs | Yes (repeatable, scriptable) | Spot checks |
| Injecting many SMS quickly | Not used (no emulator runs so far) | Debug-only broadcast receiver (`DebugSmsInjector`, debug and profile builds only) feeds the same code path; the on-phone trace player replays a trace without a cable |
| Latency and RTT measurements | Relative comparisons only | Preferred for absolute numbers |
| **Battery and energy** | **Not valid** (the emulator has no real battery or radio) | **Required** |
| Radio behaviour (tail, handover Wi-Fi to cellular) | Not valid | Required |
| Doze and standby behaviour | Partly | Required for final numbers (E2 shows it: the batch flush ran about 3x later than its configured window; an idle app also drops to the "rare" standby bucket and its jobs wait until it is opened) |

Rule: results from the emulator are comparisons between conditions, never absolute device numbers
(Week 6 slide 33). Every table in the report states which device produced it.

## 3. How energy will be measured (real phone)

Battery percentage alone is too coarse. Plan, in order of preference:

1. **Model-based energy** using the Week 5 tail-energy model, with measured burst counts and
   timings from our own logs. This is repeatable and works on any device.
2. **Counters from the OS** on the real phone: wakeups, radio-active time and mobile/Wi-Fi bytes via
   `adb shell dumpsys batterystats` (reset before each run with `--reset`), analysed with
   Battery Historian or Android Studio's profiler.
3. **Battery drop over a long, controlled run** (several hours) as supporting evidence only.

Controls for any real-phone run:
- Same starting charge level, unplugged, screen off, same brightness, same location and signal.
- **Decision:** wireless debugging kept disconnecting, so adb uses USB. Battery sessions are started over USB, then the cable is **unplugged** while the app replays the trace itself (`setAlarmClock` alarms); the log is written on the phone and pulled afterwards.
- Airplane mode off, other apps closed, background sync of other apps minimised, same SIM and network.
- At least 3 repeats per condition; report mean and spread.
- Record the Doze state; force it where needed with `adb shell dumpsys deviceidle force-idle`.
- All sessions of one experiment use the same app build; no Gradle build or other heavy work on the laptop during a run; link loss checked before and after (`e2_session.py` refuses above 2%).
- Battery percentage over about 50 minutes is too coarse (an earlier pilot showed 70 to 68% in 64 min); the model and `batterystats` counters carry the comparison.

Report modelled and measured energy as separate numbers. Do not mix them in one column.

## 4. Network conditions

| Condition | How |
|---|---|
| Normal | Home Wi-Fi / mobile data |
| Offline / intermittent | Airplane mode toggles, or the mock server dropping connections |
| High latency, errors, bad JSON | Mock LLM and server fault injection (task 0.4); fully deterministic |
| Packet loss and bandwidth limits | A network degradation tool on the laptop (TODO: choose; E8 not started) |
| Wi-Fi to cellular handover | Walk out of range or toggle Wi-Fi during an upload |

Fault injection in our own server is the primary method because it is exact and repeatable.

## 5. Sample sizes and statistics (from the course)

- At least 100 requests per condition for latency (p95 needs enough samples).
- At least 3 repeats of each condition; report mean and spread.
- Change one variable at a time; keep payload, device and network fixed.
- Latency is measured from SMS arrival (or user action) to the final outcome, including every retry and wait.

## 6. Known limitations (to carry into the report)

- **Dataset realism.** The labelled dataset is partly synthetic. Templates written by us are easier
  for a regex baseline than real bank messages, and real Sri Lankan formats vary more. Results are
  reported separately for synthetic and real-anonymised messages.
- **LLM variability.** Hosted LLM output changes with model version, load and time. We record the model id,
  date and temperature settings, and repeat runs.
- **Single device and carrier.** Energy results come from one phone on one network and do not generalise
  to other hardware, OEM battery managers or operators.
- **Android only.** iOS does not allow apps to read SMS.
- **Store policy.** Google Play restricts SMS permissions, so the app is a research prototype, not a
  store-ready product.
- **Backend location.** A server on a laptop or a single VPS is a stand-in for an edge or cloud
  deployment, not a real MEC or multi-region cloud.
- **Currency conversion** in the LLM uses an unspecified rate; accuracy is evaluated on the original
  amount and currency, with a tolerance on the converted value.
- **Mock LLM and in-memory store.** All server experiments use a mock provider with an assumed latency profile and no Firestore, so results are relative comparisons between variants, not absolute production numbers. The Firestore code paths for E6 and E7 are designs or untested.
- **n = 3 repeats** per condition; min-max is indicative, not a confidence interval. p95 is unstable for faults hitting about 5% of requests (use p99 and counts).
- **Compressed workload.** The E2 trace has a 20 s mean gap (a real day is far sparser), so energy per day is not claimed, only the comparison between variants.
- **Wi-Fi only so far.** No cellular or handover measurements yet (E8).
- **Single user, single server process**; duplicate suppression by single-flight and the in-memory rate limiter do not cover several instances.
- **Hotspot link.** The phone talks to a laptop on the same hotspot, a lower-loss path than a real internet path.
- Anything else found while testing goes here (see the Limits section of each `experiments/results/<id>/README.md`).
