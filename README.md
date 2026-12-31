# StreamTick

English · [简体中文](README.zh-CN.md)

**Catch timing faults before replaying robot logs.** A camera and an IMU can write to the same CSV on different clocks. Sorting hides reversals; comparing every row to the one above invents them. StreamTick keeps file order and compares each event only to the previous event in its own stream.

## Try it

Python 3.10+, standard library only. Optionally install with `python -m pip install .` to use the `streamtick` command directly. Run the examples from the repository root. Both example audits intentionally return **1**.

```sh
python3 streamtick.py example.csv --max-gap 10000000
python3 streamtick.py example.csv --by robot --by topic --max-gap 10000000
python3 -m unittest -v
```

[Six synthetic observations](example.csv) give three findings. Record 1 is the header; quoted newlines do not increment the record number.

| Stream | Records | Delta | Finding |
|---|---|---:|---|
| camera | 3 → 5 | 0 | Adjacent repeat |
| imu | 4 → 6 | −1 ns | Backward step |
| imu | 6 → 7 | +40 ms | Gap above 10 ms |


## Timing profiles and regression comparison

```sh
python3 streamtick.py example.csv --profile --expected-period 5000000 --max-gap 10000000
python3 streamtick.py example.csv --baseline baseline.csv --max-gap 10000000 --report timing.html
```

Open the new `timing.html` locally for interactive inspection and comparison.
These synthetic examples intentionally exit 1. The options `--profile`,
`--expected-period`, `--baseline` and `--report` select JSON format v2.
The default invocation retains v1 unchanged. Never overwrite an existing HTML report.
Profiles track each stream's record and defect counts, minimum/maximum positive
adjacent interval, mean interval and population variance. Statistics use positive
intervals only, including gaps; repeats and backward jumps still count as findings,
but are excluded from the statistics. No positive intervals gives null metrics.
Variance is in ticks squared. Rational results use exact decimal numerator and
denominator strings, not binary floating-point approximations. The optional
positive nominal period adds mean absolute deviation from that supplied period
(in ticks); it is not inferred synchronization, jitter at the receiver, or a
guaranteed sampling-rate diagnostic. Apply it only to streams with a shared nominal
period. All statistics retain only constant state per stream; findings retain
the configured limit.

Baseline comparison uses exactly the same settings and exact stream key tuples,
not a wall-clock alignment. Added/removed streams are labeled. Finding rates use
all adjacent pairs (record count minus one); fewer than two records means null.
Rate differences are current minus baseline. The process exit code reflects
findings in the current log, not baseline changes.

## Use your own data

- UTF-8 CSV, unique nonblank headers, at least one data row. Default columns: `topic,timestamp_ns`. Choose a time column with `--timestamp tick`. Use signed decimal integers (1–39 digits), not floats or dates.
- Repeat `--by` to isolate runs, robots or sensors. Nonblank keys are compared literally: `007` ≠ `7`. Use `--single` for one stream.
- `--max-gap` is an optional positive threshold in input ticks, exclusive. Without it only repeats and reversals are checked. Split streams with different tolerances into separate invocations.
- JSON on stdout: exact timestamps and deltas as strings, full counts, first 50 findings by default. `--limit 0` keeps counts only. One pass, one state per stream plus retained examples.
- Exit **0**: no findings. **1**: findings. **2**: invalid input or usage, diagnostic on stderr and no partial report.

A gap does not prove packet loss. Clock resets and batching can produce findings. No synchronization, interpolation, device access or network calls. Review stream IDs before sharing reports.

MIT · Developed with AI assistance.
