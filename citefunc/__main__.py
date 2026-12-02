"""
uv run citefunc stats    labels per annotator, pairwise kappa, gold labels per split
uv run citefunc export   data/records/records.jsonl, one line per sampled citation
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import combinations

from .data import LABELS, REPO, Record, load

RECORDS_PATH = REPO / "data" / "records" / "records.jsonl"
SPLITS = ("train", "dev", "test")
SHORT_LABELS = {
    "support": "SUP",
    "distinguish_contrast": "DIS",
    "criticize_reject": "CRI",
    "background_neutral": "BKG",
}


def cohen_kappa(a: list[str], b: list[str]) -> tuple[float, float]:
    """Return (kappa, raw agreement) for two annotators' labels on the same items."""
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    counts_a, counts_b = Counter(a), Counter(b)
    expected = sum(counts_a[label] * counts_b[label] for label in counts_a) / n**2
    kappa = (observed - expected) / (1 - expected) if expected < 1 else float("nan")
    return kappa, observed


def markdown_table(header: list[str], rows: list[list]) -> str:
    def cell(value: object) -> str:
        return f"{value:.3f}" if isinstance(value, float) else str(value)

    lines = [header, ["---"] * len(header), *([cell(v) for v in row] for row in rows)]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def annotators(records: list[Record]) -> list[str]:
    return sorted({name for record in records for name in record.annotations})


def annotator_table(records: list[Record]) -> str:
    rows = []
    for name in annotators(records):
        labels = [r.annotations[name] for r in records if name in r.annotations]
        counts = Counter(a.label for a in labels)
        unclear = sum(a.unclear for a in labels)
        rows.append([name, len(labels), *(counts[label] for label in LABELS), unclear])
    return markdown_table(["annotator", "labeled", *SHORT_LABELS.values(), "unclear"], rows)


def agreement_table(records: list[Record]) -> str:
    rows = []
    for a, b in combinations(annotators(records), 2):
        shared = [r for r in records if a in r.annotations and b in r.annotations]
        if shared:
            kappa, observed = cohen_kappa(
                [r.annotations[a].label for r in shared], [r.annotations[b].label for r in shared]
            )
            rows.append([f"{a} / {b}", len(shared), observed, kappa])
    return markdown_table(["pair", "shared", "raw agreement", "kappa"], rows)


def split_table(records: list[Record]) -> str:
    rows = []
    for split in SPLITS:
        in_split = [r for r in records if r.split == split]
        gold = Counter(r.gold for r in in_split)
        pending = sum(r.gold is None and len(r.annotations) >= 2 for r in in_split)
        unlabeled = sum(not r.annotations for r in in_split)
        opinions = len({r.opinion.case_id for r in in_split})
        rows.append(
            [split, opinions, len(in_split), *(gold[label] for label in LABELS), pending, unlabeled]
        )
    header = ["split", "opinions", "sampled", *SHORT_LABELS.values(), "to adjudicate", "unlabeled"]
    return markdown_table(header, rows)


def stats(args: argparse.Namespace) -> None:
    records = load()
    sections = {
        "Labels per annotator": annotator_table(records),
        "Agreement before adjudication": agreement_table(records),
        "Gold labels (unanimous, no unclear flag) per split": split_table(records),
    }
    print("\n\n".join(f"## {title}\n\n{body}" for title, body in sections.items()))


def export(args: argparse.Namespace) -> None:
    records = load()
    RECORDS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RECORDS_PATH.open("w") as f:
        f.writelines(json.dumps(record.to_json(args.window)) + "\n" for record in records)
    opinions = len({r.opinion.case_id for r in records})
    print(f"{len(records)} records from {opinions} opinions -> {RECORDS_PATH.relative_to(REPO)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="citefunc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("stats", help="label counts and agreement").set_defaults(func=stats)

    export_parser = commands.add_parser("export", help="write data/records/records.jsonl")
    export_parser.add_argument(
        "--window", type=int, default=2, help="context sentences on each side (default: 2)"
    )
    export_parser.set_defaults(func=export)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
