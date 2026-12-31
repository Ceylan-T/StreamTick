"""Offline exact-frame pairing for explicitly selected streams."""
import csv
from dataclasses import dataclass, field

from streamtick import integer, rational

MAX_KEYS = 100_000


@dataclass
class Observation:
    record: int
    tick: int
    ambiguous: bool = False


@dataclass
class Lane:
    frames: dict = field(default_factory=dict)
    previous: int | None = None
    monotonic: bool = True

    def observe(self, frame, record, tick):
        if self.previous is not None and tick <= self.previous:
            self.monotonic = False
        self.previous = tick
        if frame in self.frames:
            self.frames[frame].ambiguous = True
        else:
            self.frames[frame] = Observation(record, tick)


def _pair(rule, lanes, limit):
    reference = lanes[tuple(rule["reference"])]
    target = lanes[tuple(rule["target"])]
    maximum = int(rule["max_abs_skew"]) if "max_abs_skew" in rule else None
    # Keep original reference-frame arrival order; append target-only frames.
    frames = dict.fromkeys((*reference.frames, *target.frames))
    counts = dict(matched=0, reference_only=0, target_only=0, ambiguous=0, over_skew=0)
    findings = []
    total = 0
    minimum = maximum_skew = max_abs = None
    first = last = None
    for frame in frames:
        a, b = reference.frames.get(frame), target.frames.get(frame)
        skew = None
        if (a and a.ambiguous) or (b and b.ambiguous):
            kind = "ambiguous"
        elif b is None:
            kind = "reference_only"
        elif a is None:
            kind = "target_only"
        else:
            counts["matched"] += 1
            skew = b.tick - a.tick
            total += skew
            minimum = skew if minimum is None else min(minimum, skew)
            maximum_skew = skew if maximum_skew is None else max(maximum_skew, skew)
            max_abs = abs(skew) if max_abs is None else max(max_abs, abs(skew))
            if first is None:
                first = (a.tick, skew)
            last = (a.tick, skew)
            if maximum is None or abs(skew) <= maximum:
                continue
            kind = "over_skew"
        counts[kind] += 1
        if len(findings) < limit:
            # Never choose a timestamp or source record for an ambiguous side.
            a = a if a and not a.ambiguous else None
            b = b if b and not b.ambiguous else None
            findings.append(dict(kind=kind, frame=frame,
                                 reference_record=a.record if a else None,
                                 target_record=b.record if b else None,
                                 reference_tick=str(a.tick) if a else None,
                                 target_tick=str(b.tick) if b else None,
                                 skew=str(skew) if skew is not None else None))

    trend = None
    if not reference.monotonic or not target.monotonic:
        trend_status = "nonmonotonic"
    elif counts["matched"] < 2 or last[0] <= first[0]:
        trend_status = "insufficient"
    else:
        trend = rational(last[1] - first[1], last[0] - first[0])
        trend_status = "available"
    return dict(reference=rule["reference"], target=rule["target"], **counts,
                coverage=rational(counts["matched"], len(frames)),
                min_skew=None if minimum is None else str(minimum),
                max_skew=None if maximum_skew is None else str(maximum_skew),
                mean_skew=rational(total, counts["matched"]),
                max_absolute_skew=None if max_abs is None else str(max_abs),
                skew_change_per_reference_tick=trend, trend_status=trend_status,
                findings=findings, omitted=sum(counts.values())-counts["matched"]-len(findings))


def align(source, config, limit=50):
    """Return pairing evidence for a prevalidated alignment config.

    Collect exact string IDs only, never infer proximity matches; timestamps
    are signed integer ticks presumed comparable only by caller declaration.
    """
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    reader = csv.reader(source, strict=True)
    header = next(reader, [])
    fields = [config["timestamp"], config["frame"], *config["group"]]
    if (not header or any(not value.strip() for value in header) or
            len(set(header)) != len(header) or len(set(fields)) != len(fields) or
            not set(fields) <= set(header)):
        raise ValueError("alignment requires unique nonblank headers and distinct existing columns")
    tick_col, frame_col, *key_cols = [header.index(field) for field in fields]
    lanes = {tuple(pair[side]): Lane() for pair in config["pairs"]
             for side in ("reference", "target")}
    size = records = 0
    for record, row in enumerate(reader, 2):
        records += 1
        if len(row) != len(header):
            raise ValueError(f"record {record}: wrong column count")
        key = tuple(row[index] for index in key_cols)
        if any(not value.strip() for value in key):
            raise ValueError(f"record {record}: blank stream key")
        try:
            tick = integer(row[tick_col])
        except ValueError as error:
            raise ValueError(f"record {record}: {error}") from error
        if key not in lanes:
            continue
        frame = row[frame_col]
        if not frame.strip():
            raise ValueError(f"record {record}: selected stream frame ID is blank")
        lane = lanes[key]
        if frame not in lane.frames:
            if size >= MAX_KEYS:
                raise ValueError("alignment exceeds 100000 distinct selected stream/frame keys")
            size += 1
        lane.observe(frame, record, tick)
    return dict(version=1, settings=config, records=records,
                pairs=[_pair(rule, lanes, limit) for rule in config["pairs"]])
