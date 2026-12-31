"""Audit adjacent timestamps within each stream in an ordered CSV log."""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from streamtick_policy import gate, load_policy, validate


def integer(value):
    # Explicit precision bound avoids accepting rounded spreadsheet notation.
    if not re.fullmatch(r"[+-]?[0-9]{1,39}", value):
        raise ValueError("expected an integer of at most 39 digits")
    return int(value)


@dataclass
class Stream:
    record: int
    tick: int
    count: int = 1


@dataclass
class Profile:
    counts: dict = field(default_factory=lambda: dict(backward=0, duplicate=0, gap=0))
    positive: int = 0
    total: int = 0
    squares: int = 0
    deviation: int = 0
    minimum: int | None = None
    maximum: int | None = None

    def observe(self, delta, kind, expected):
        if kind:
            self.counts[kind] += 1
        if delta <= 0:
            return
        self.positive += 1
        self.total += delta
        self.squares += delta * delta
        self.minimum = delta if self.minimum is None else min(self.minimum, delta)
        self.maximum = delta if self.maximum is None else max(self.maximum, delta)
        if expected is not None:
            self.deviation += abs(delta - expected)

    def report(self, key, count, expected):
        n = self.positive
        return dict(stream=list(key), records=count, counts=self.counts,
                    positive_intervals=n,
                    min_interval=None if self.minimum is None else str(self.minimum),
                    max_interval=None if self.maximum is None else str(self.maximum),
                    mean_interval=rational(self.total, n),
                    variance_interval=rational(self.squares * n - self.total**2, n*n),
                    mean_absolute_deviation_from_expected=(
                        rational(self.deviation, n) if expected is not None else None))


def rational(num, den):
    if den == 0:
        return None
    f = Fraction(num, den)
    return dict(numerator=str(f.numerator), denominator=str(f.denominator))


def audit(source, *, timestamp="timestamp_ns", group=("topic",),
          max_gap=None, limit=50, profile=False, expected_period=None, policy=None):
    """Return a JSON-ready report. Record 1 is the CSV header."""
    if limit < 0 or (max_gap is not None and max_gap <= 0):
        raise ValueError("limit must be nonnegative and max-gap positive")
    if expected_period is not None:
        if type(expected_period) is not int or expected_period <= 0:
            raise ValueError("expected-period must be a positive integer")
        profile = True
    rules = {}
    if policy is not None:
        rules = validate(policy)
        if max_gap is not None or expected_period is not None:
            raise ValueError("policy cannot be combined with global gap or period")
        timestamp, group = policy["timestamp"], policy["group"]
        profile = True
    reader = csv.reader(source, strict=True)
    header = next(reader, [])
    if not header or any(not c.strip() for c in header) or len(set(header)) != len(header):
        raise ValueError("expected a nonempty header with unique, nonblank names")
    fields = [timestamp, *group]
    if len(set(fields)) != len(fields) or not set(fields) <= set(header):
        raise ValueError("timestamp and group columns must exist and be distinct")
    time_col, *keys = [header.index(c) for c in fields]
    streams = {}
    profiles = {}
    counts = dict(backward=0, duplicate=0, gap=0)
    findings = []
    for record, row in enumerate(reader, 2):
        if len(row) != len(header):
            raise ValueError(f"record {record}: wrong column count")
        key = tuple(row[i] for i in keys)
        if any(not k.strip() for k in key):
            raise ValueError(f"record {record}: blank stream key")
        try:
            now = integer(row[time_col])
        except ValueError as error:
            raise ValueError(f"record {record}: {error}") from error
        last = streams.get(key)
        if last is None:
            streams[key] = Stream(record, now)
            if profile:
                profiles[key] = Profile()
            continue
        rule = rules.get(key, {})
        gap = int(rule["max_gap"]) if "max_gap" in rule else max_gap
        expected = int(rule["expected_period"]) if "expected_period" in rule else expected_period
        delta = now - last.tick
        kind = None
        if delta < 0:
            kind = "backward"
        elif delta == 0:
            kind = "duplicate"
        elif gap is not None and delta > gap:
            kind = "gap"
        if profile:
            profiles[key].observe(delta, kind, expected)
        if kind:
            counts[kind] += 1
            if len(findings) < limit:
                findings.append(dict(kind=kind, stream=list(key),
                                     previous_record=last.record, record=record,
                                     previous=str(last.tick), current=str(now),
                                     delta=str(delta)))
        last.record, last.tick = record, now
        last.count += 1
    if not streams and policy is None:
        raise ValueError("no data records")
    report = dict(version=1, timestamp=timestamp, group=list(group),
                max_gap=None if max_gap is None else str(max_gap),
                records=sum(s.count for s in streams.values()),
                streams=len(streams), counts=counts, findings=findings,
                omitted=sum(counts.values()) - len(findings))
    if profile:
        report["version"] = 2
        report["expected_period"] = None if expected_period is None else str(expected_period)
        report["profiles"] = []
        for key, stream in streams.items():
            rule = rules.get(key, {})
            expected = int(rule["expected_period"]) if "expected_period" in rule else expected_period
            item = profiles[key].report(key, stream.count, expected)
            if policy is not None:
                item.update(max_gap=rule.get("max_gap"), expected_period=rule.get("expected_period"))
            report["profiles"].append(item)
        if policy is not None:
            report["policy"] = gate(policy, rules, report["profiles"])
    return report


def compare(report, baseline):
    """Join profiles by exact stream keys; rates use adjacent interval count."""
    fields = ("timestamp", "group", "max_gap", "expected_period")
    if (report["version"] != 2 or baseline["version"] != 2 or
            any(report[x] != baseline[x] for x in fields) or
            report.get("policy", {}).get("settings") != baseline.get("policy", {}).get("settings")):
        raise ValueError("comparison needs v2 reports with matching settings")
    current = {tuple(p["stream"]): p for p in report["profiles"]}
    other = {tuple(p["stream"]): p for p in baseline["profiles"]}
    comparisons = []
    for key in dict.fromkeys([*current, *other]):
        a, b = current.get(key), other.get(key)
        an, bn = (a["records"]-1 if a else 0), (b["records"]-1 if b else 0)
        ac, bc = (sum(a["counts"].values()) if a else 0), (sum(b["counts"].values()) if b else 0)
        comparisons.append(dict(stream=list(key), status="matched" if a and b else (
            "added" if a else "removed"),
            current_records=a["records"] if a else None,
            baseline_records=b["records"] if b else None,
            current_counts=a["counts"] if a else None,
            baseline_counts=b["counts"] if b else None,
            current_finding_rate=rational(ac, an),
            baseline_finding_rate=rational(bc, bn),
            finding_rate_delta=rational(ac*bn-bc*an, an*bn)))
    return {**report, "baseline": baseline, "comparison": comparisons}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    parser.add_argument("--timestamp")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--by", action="append", help="repeat for composite keys")
    selection.add_argument("--single", action="store_true", help="one stream for all rows")
    parser.add_argument("--max-gap", type=integer, help="strict upper bound in input ticks")
    parser.add_argument("--limit", type=int, default=50, help="maximum examples in report")
    parser.add_argument("--profile", action="store_true", help="include v2 per-stream interval statistics")
    parser.add_argument("--expected-period", type=integer, help="nominal positive sampling interval")
    parser.add_argument("--baseline", help="compare another CSV using the same settings")
    parser.add_argument("--report", help="write a standalone HTML report to a new file")
    parser.add_argument("--policy", help="strict per-stream JSON timing contract")
    parser.add_argument("--gate-only", action="store_true",
                        help="with --policy, exit 1 only for policy violations")
    args = parser.parse_args(argv)
    if args.policy and (args.timestamp is not None or args.single or args.by or
                        args.max_gap is not None or args.expected_period is not None):
        parser.error("--policy supplies timestamp, grouping, gap and period settings")
    if args.gate_only and not args.policy:
        parser.error("--gate-only requires --policy")
    group = [] if args.single else args.by or ["topic"]
    def load(path):
        with open(path, encoding="utf-8-sig", newline="") as source:
            return audit(source, timestamp=args.timestamp or "timestamp_ns", group=group,
                         max_gap=args.max_gap, limit=args.limit,
                         profile=args.profile or bool(args.baseline or args.report),
                         expected_period=args.expected_period, policy=policy)

    try:
        policy = load_policy(args.policy) if args.policy else None
        report = load(args.csv_file)
        if args.baseline is not None:
            report = compare(report, load(args.baseline))
        if args.report is not None:
            from streamtick_report import write_report
            write_report(report, args.report)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return int(bool(report.get("policy", {}).get("violations")) or
               (not args.gate_only and any(report["counts"].values())))


if __name__ == "__main__":
    sys.exit(main())
