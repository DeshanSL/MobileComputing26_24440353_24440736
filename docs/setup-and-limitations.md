# Test setup and limitations

Status: **draft. Fill every `TODO` before the first experiment.** Anything not filled in here
cannot be reproduced later, and the report's "Experimental setup" and "Limitations" sections
are written from this file.

## 1. Devices and environment

| Item | Value |
|---|---|
| Phone model | TODO |
| Android version / build | TODO |
| Battery capacity (mAh) and health | TODO |
| SIM / carrier / network type used (4G, 5G) | TODO |
| Wi-Fi router / bandwidth | TODO |
| Laptop (OS, CPU, RAM) | TODO |
| Backend host (laptop, VPS, region) | TODO |
| LLM provider and model (OpenRouter model id and date) | TODO |
| App build type used for measurements | release (or profileable); **never debug** |

## 2. What each device is used for

| Goal | Emulator | Real phone |
|---|---|---|
| Functional tests, retry and fault injection, accuracy runs | Yes (repeatable, scriptable) | Spot checks |
| Injecting many SMS quickly | `adb emu sms send <sender> "<body>"` | Not possible for the SMS broadcast without root. Use a debug-only entry point (planned in 0.5) that feeds the same code path |
| Latency and RTT measurements | Relative comparisons only | Preferred for absolute numbers |
| **Battery and energy** | **Not valid** (the emulator has no real battery or radio) | **Required** |
| Radio behaviour (tail, handover Wi-Fi to cellular) | Not valid | Required |
| Doze and standby behaviour | Partly | Required for final numbers |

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
- Connect `adb` over Wi-Fi (wireless debugging) so USB does not charge the phone during runs.
- Airplane mode off, other apps closed, background sync of other apps minimised, same SIM and network.
- At least 3 repeats per condition; report mean and spread.
- Record the Doze state; force it where needed with `adb shell dumpsys deviceidle force-idle`.

Report modelled and measured energy as separate numbers. Do not mix them in one column.

## 4. Network conditions

| Condition | How |
|---|---|
| Normal | Home Wi-Fi / mobile data |
| Offline / intermittent | Airplane mode toggles, or the mock server dropping connections |
| High latency, errors, bad JSON | Mock LLM and server fault injection (task 0.4); fully deterministic |
| Packet loss and bandwidth limits | A network degradation tool on the laptop or router (TODO: choose) |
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
- TODO: add anything we discover while testing.
