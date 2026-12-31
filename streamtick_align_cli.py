"""CLI for offline exact frame-identity stream alignment."""
import argparse
import csv
import json
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", help="UTF-8 CSV telemetry log")
    parser.add_argument("--config", required=True, help="JSON alignment contract")
    parser.add_argument("--format", choices=("json", "html"), default="json",
                        help="report format written to stdout")
    parser.add_argument("--limit", type=int, default=50,
                        help="maximum retained examples per stream pair")
    args = parser.parse_args(argv)
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    from streamtick_alignment_config import evaluate, load_config
    from streamtick_align import align
    try:
        config = load_config(args.config)
        with open(args.csv_file, encoding="utf-8-sig", newline="") as source:
            report = align(source, config, limit=args.limit)
        report["gate"] = evaluate(report)
        if args.format == "html":
            from streamtick_alignment_report import render_html
            output = render_html(report)
        else:
            output = json.dumps(report, ensure_ascii=True, indent=2)
    except (OSError, ValueError, csv.Error, RecursionError) as exc:
        parser.error(str(exc))
    print(output)
    return int(not report["gate"]["passed"])


if __name__ == "__main__":
    sys.exit(main())
