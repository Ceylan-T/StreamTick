"""Strict, exact-key timing contracts for offline quality gates."""
import re
import json
from fractions import Fraction


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate policy key: {key}")
        result[key] = value
    return result


def text(value):
    return isinstance(value, str) and bool(value.strip())


def tick(value, *, positive):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,39}", value):
        raise ValueError("policy ticks require decimal strings of 1–39 digits")
    if positive and int(value) == 0:
        raise ValueError("policy periods and gaps must be positive")


COUNT_LIMITS = ("min_records", "max_backward", "max_duplicate", "max_gap_count")
TICK_LIMITS = ("max_gap", "expected_period", "max_mean_absolute_deviation")


def validate(policy):
    if not isinstance(policy, dict) or set(policy) != {
        "version", "timestamp", "group", "unexpected", "streams"
    }:
        raise ValueError("invalid top-level policy fields")
    if type(policy["version"]) is not int or policy["version"] != 1:
        raise ValueError("policy version must be 1")
    if not text(policy["timestamp"]):
        raise ValueError("invalid policy timestamp")
    group = policy["group"]
    if (not isinstance(group, list) or not all(text(x) for x in group)
            or len(set(group)) != len(group) or policy["timestamp"] in group):
        raise ValueError("invalid or overlapping policy group columns")
    if policy["unexpected"] not in ("report", "allow"):
        raise ValueError("unexpected must be report or allow")
    if not isinstance(policy["streams"], list) or not policy["streams"]:
        raise ValueError("policy must specify at least one stream")
    rules = {}
    for rule in policy["streams"]:
        if not isinstance(rule, dict) or not {"stream", "required"} <= set(rule) or (
            set(rule) - {"stream", "required", *COUNT_LIMITS, *TICK_LIMITS}
        ):
            raise ValueError("invalid policy rule fields")
        key = rule["stream"]
        if not isinstance(key, list) or len(key) != len(group) or not all(text(x) for x in key):
            raise ValueError("invalid stream identity in policy")
        key = tuple(key)
        if key in rules or type(rule["required"]) is not bool:
            raise ValueError("duplicate stream or invalid required boolean")
        for name in COUNT_LIMITS:
            if name in rule and (type(rule[name]) is not int or not 0 <= rule[name] <= 2**53-1):
                raise ValueError(f"{name} must be a nonnegative safe integer")
        for name in TICK_LIMITS:
            if name in rule:
                tick(rule[name], positive=name != "max_mean_absolute_deviation")
        if "max_gap_count" in rule and "max_gap" not in rule:
            raise ValueError("max_gap_count requires max_gap")
        if "max_mean_absolute_deviation" in rule and "expected_period" not in rule:
            raise ValueError("max_mean_absolute_deviation requires expected_period")
        rules[key] = rule
    return rules


def load_policy(path):
    with open(path, encoding="utf-8") as source:
        raw = source.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("policy exceeds 1 MiB of text")
    value = json.loads(raw, object_pairs_hook=unique)
    validate(value)
    return value


def gate(policy, rules, profiles):
    actual = {tuple(p["stream"]): p for p in profiles}
    evaluations = []
    def check(key, name, status, observed, limit):
        evaluations.append(dict(stream=list(key), check=name, status=status,
                                observed=observed, limit=limit))
    for key, rule in rules.items():
        p = actual.get(key)
        if p is None:
            check(key, "presence", "fail" if rule["required"] else "skip",
                  "missing", "required" if rule["required"] else "optional")
            continue
        check(key, "presence", "pass", "present", "required" if rule["required"] else "optional")
        counts = p["counts"]
        for name, metric in (("min_records", p["records"]), ("max_backward", counts["backward"]),
                             ("max_duplicate", counts["duplicate"]), ("max_gap_count", counts["gap"])):
            if name in rule:
                limit = rule[name]
                passed = metric >= limit if name == "min_records" else metric <= limit
                check(key, name, "pass" if passed else "fail", metric, limit)
        if "max_mean_absolute_deviation" in rule:
            metric = p["mean_absolute_deviation_from_expected"]
            limit = rule["max_mean_absolute_deviation"]
            status = "not_evaluable" if metric is None else (
                "pass" if Fraction(int(metric["numerator"]), int(metric["denominator"])) <= int(limit)
                else "fail"
            )
            check(key, "max_mean_absolute_deviation", status, metric, limit)
    for key in actual.keys() - rules.keys():
        check(key, "unexpected_stream", "fail" if policy["unexpected"] == "report" else "skip",
              "present", policy["unexpected"])
    # Unexpected stream ordering must be deterministic (CSV arrival order).
    by_stream = {tuple(k): i for i, k in enumerate([*rules, *actual])}
    evaluations.sort(key=lambda x: by_stream[tuple(x["stream"])])
    violations = sum(e["status"] in ("fail", "not_evaluable") for e in evaluations)
    return dict(settings=policy, checks=evaluations, violations=violations, passed=not violations)
