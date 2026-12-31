"""Strict frame alignment settings and deterministic full-count gates."""
import json
import re


MAX_CONFIG_BYTES = 1024 * 1024
MAX_PAIRS = 256


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate alignment configuration field")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("non-JSON numeric constant")


def _text(value):
    return (isinstance(value, str) and bool(value) and value == value.strip()
            and not any(ord(c) < 32 or 127 <= ord(c) <= 159
                        or 0xd800 <= ord(c) <= 0xdfff for c in value))


def validate(config):
    """Return a fresh normalized version-1 configuration, preserving exact keys."""
    if type(config) is not dict or set(config) != {"version", "timestamp", "group", "frame", "pairs"}:
        raise ValueError("invalid alignment configuration fields")
    if type(config["version"]) is not int or config["version"] != 1:
        raise ValueError("alignment configuration version must be 1")
    group = config["group"]
    if not isinstance(group, list) or not 1 <= len(group) <= 16:
        raise ValueError("alignment group must contain 1 to 16 columns")
    columns = [config["timestamp"], *group, config["frame"]]
    if not all(_text(x) for x in columns) or len(set(columns)) != len(columns):
        raise ValueError("alignment timestamp, frame and group columns must be distinct nonblank labels")
    if not isinstance(config["pairs"], list) or not 1 <= len(config["pairs"]) <= MAX_PAIRS:
        raise ValueError("alignment requires 1 to 256 pairs")
    pairs, seen = [], set()
    for pair in config["pairs"]:
        if type(pair) is not dict or not {"reference", "target"} <= set(pair) or (
                set(pair) - {"reference", "target", "min_matches", "max_abs_skew"}):
            raise ValueError("invalid alignment pair fields")
        reference, target = pair["reference"], pair["target"]
        for key in (reference, target):
            if not isinstance(key, list) or len(key) != len(group) or not all(_text(x) for x in key):
                raise ValueError("alignment stream keys must match the group columns")
        identity = (tuple(reference), tuple(target))
        if identity[0] == identity[1] or identity in seen:
            raise ValueError("self-pair or duplicate ordered alignment pair")
        seen.add(identity)
        matches = pair.get("min_matches", 1)
        if type(matches) is not int or not 1 <= matches <= 10**9:
            raise ValueError("min_matches must be an integer from 1 to 1000000000")
        normalized = dict(reference=list(reference), target=list(target), min_matches=matches)
        if "max_abs_skew" in pair:
            skew = pair["max_abs_skew"]
            if not isinstance(skew, str) or not re.fullmatch(r"[0-9]{1,39}", skew):
                raise ValueError("max_abs_skew requires a nonnegative decimal string of 1–39 digits")
            normalized["max_abs_skew"] = str(int(skew))
        pairs.append(normalized)
    return dict(version=1, timestamp=config["timestamp"], group=list(group),
                frame=config["frame"], pairs=pairs)


def load_config(path):
    with open(path, "rb") as source:
        raw = source.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ValueError("alignment configuration exceeds 1 MiB")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid alignment configuration") from exc
    return validate(obj)


def evaluate(report):
    """Evaluate aggregate pair counts, independently of retained finding examples.

    All pairs require enough unambiguous shared frame IDs, no unmatched or
    ambiguous frames, and zero over-threshold matches if a skew bound is set.
    Clock trend is informational, not a gate on physical synchronization.
    """
    settings = validate(report["settings"])
    rows = report["pairs"]
    if len(rows) != len(settings["pairs"]):
        raise ValueError("alignment report/config pair count differs")
    checks = []
    for rule, row in zip(settings["pairs"], rows):
        reference, target = rule["reference"], rule["target"]
        if row["reference"] != reference or row["target"] != target:
            raise ValueError("alignment report/config pair identity differs")
        metrics = [("min_matches", "matched", rule["min_matches"], True),
                   ("reference_only", "reference_only", 0, False),
                   ("target_only", "target_only", 0, False),
                   ("ambiguous", "ambiguous", 0, False)]
        if "max_abs_skew" in rule:
            metrics.append(("over_skew", "over_skew", 0, False))
        for code, metric, limit, lower in metrics:
            value = row[metric]
            if type(value) is not int or value < 0:
                raise ValueError("invalid alignment summary count")
            checks.append(dict(reference=list(reference), target=list(target),
                               code=code, observed=value, limit=limit,
                               passed=value >= limit if lower else value <= limit))
    return dict(passed=all(c["passed"] for c in checks), checks=checks)
