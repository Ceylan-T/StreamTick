# StreamTick

English · [简体中文](README.zh-CN.md)

**Catch timing faults before replaying robot logs.** A camera and an IMU can write to the same CSV on different clocks. Sorting hides reversals; comparing every row to the one above invents them. StreamTick keeps file order and compares each event only to the previous event in its own stream.

## Try it

Python 3.10+, standard library only. Run from the repository root. Both example audits intentionally return **1**.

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

## Use your own data

- UTF-8 CSV, unique nonblank headers, at least one data row. Default columns: `topic,timestamp_ns`. Choose a time column with `--timestamp tick`. Use signed decimal integers (1–39 digits), not floats or dates.
- Repeat `--by` to isolate runs, robots or sensors. Nonblank keys are compared literally: `007` ≠ `7`. Use `--single` for one stream.
- `--max-gap` is an optional positive threshold in input ticks, exclusive. Without it only repeats and reversals are checked. Split streams with different tolerances into separate invocations.
- JSON on stdout: exact timestamps and deltas as strings, full counts, first 50 findings by default. `--limit 0` keeps counts only. One pass, one state per stream plus retained examples.
- Exit **0**: no findings. **1**: findings. **2**: invalid input or usage, diagnostic on stderr and no partial report.

A gap does not prove packet loss. Clock resets and batching can produce findings. No synchronization, interpolation, device access or network calls. Review stream IDs before sharing reports.

MIT · Developed with AI assistance.
