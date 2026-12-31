"""Audit adjacent timestamps within each stream in an ordered CSV log."""
import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass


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


def audit(source, *, timestamp="timestamp_ns", group=("topic",),
          max_gap=None, limit=50):
    """Return a JSON-ready report. Record 1 is the CSV header."""
    if limit < 0 or (max_gap is not None and max_gap <= 0):
        raise ValueError("limit must be nonnegative and max-gap positive")
    reader = csv.reader(source, strict=True)
    header = next(reader, [])
    if not header or any(not c.strip() for c in header) or len(set(header)) != len(header):
        raise ValueError("expected a nonempty header with unique, nonblank names")
    fields = [timestamp, *group]
    if len(set(fields)) != len(fields) or not set(fields) <= set(header):
        raise ValueError("timestamp and group columns must exist and be distinct")
    time_col, *keys = [header.index(c) for c in fields]
    streams = {}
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
            continue
        delta = now - last.tick
        kind = None
        if delta < 0:
            kind = "backward"
        elif delta == 0:
            kind = "duplicate"
        elif max_gap is not None and delta > max_gap:
            kind = "gap"
        if kind:
            counts[kind] += 1
            if len(findings) < limit:
                findings.append(dict(kind=kind, stream=list(key),
                                     previous_record=last.record, record=record,
                                     previous=str(last.tick), current=str(now),
                                     delta=str(delta)))
        last.record, last.tick = record, now
        last.count += 1
    if not streams:
        raise ValueError("no data records")
    return dict(version=1, timestamp=timestamp, group=list(group),
                max_gap=None if max_gap is None else str(max_gap),
                records=sum(s.count for s in streams.values()),
                streams=len(streams), counts=counts, findings=findings,
                omitted=sum(counts.values()) - len(findings))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    parser.add_argument("--timestamp", default="timestamp_ns")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--by", action="append", help="repeat for composite keys")
    selection.add_argument("--single", action="store_true", help="one stream for all rows")
    parser.add_argument("--max-gap", type=integer, help="strict upper bound in input ticks")
    parser.add_argument("--limit", type=int, default=50, help="maximum examples in report")
    args = parser.parse_args(argv)
    group = [] if args.single else args.by or ["topic"]
    try:
        with open(args.csv_file, encoding="utf-8-sig", newline="") as source:
            report = audit(source, timestamp=args.timestamp, group=group,
                           max_gap=args.max_gap, limit=args.limit)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return int(any(report["counts"].values()))


if __name__ == "__main__":
    sys.exit(main())
