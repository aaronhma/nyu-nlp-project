"""
uv run citefunc stats      labels per annotator, pairwise kappa, record status and labels per split
uv run citefunc export     data/records/records.jsonl, one line per sampled citation
uv run citefunc features   data/features/<split>.feature for the MaxEnt trainer (HW5 format)
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import combinations

from .data import LABELS, REPO, STATUSES, Record, load
from .features import features, signal

RECORDS_PATH = REPO / "data" / "records" / "records.jsonl"
FEATURES_DIR = REPO / "data" / "features"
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


def status_table(records: list[Record]) -> str:
    rows = []
    for split in SPLITS:
        in_split = [r for r in records if r.split == split]
        statuses = Counter(r.status for r in in_split)
        opinions = len({r.opinion.case_id for r in in_split})
        rows.append([split, opinions, len(in_split), *(statuses[status] for status in STATUSES)])
    return markdown_table(["split", "opinions", "sampled", *STATUSES], rows)


def label_table(records: list[Record]) -> str:
    rows = []
    for split in SPLITS:
        labels = Counter(r.label for r in records if r.split == split and r.label)
        rows.append([split, *(labels[label] for label in LABELS), sum(labels.values())])
    return markdown_table(["split", *SHORT_LABELS.values(), "total"], rows)


def signal_table(records: list[Record]) -> str:
    """Signal by label on train only, so the signal baseline is fixed before anyone sees dev."""
    counts = Counter((signal(r), r.label) for r in records if r.split == "train" and r.label)
    by_signal = Counter(name for name, _ in counts.elements())
    rows = [
        [name, total, *(counts[name, label] for label in LABELS)]
        for name, total in by_signal.most_common()
    ]
    return markdown_table(["signal", "total", *SHORT_LABELS.values()], rows)


def stats(args: argparse.Namespace) -> None:
    records = load()
    distinct = [r for r in records if r.status != "duplicate"]
    sections = {
        "Labels per annotator (duplicates left out)": annotator_table(distinct),
        "Agreement before adjudication (duplicates left out)": agreement_table(distinct),
        "Sampled citations by status per split": status_table(records),
        "Labels for modeling (gold + single) per split": label_table(records),
        "Signal by label, gold + single (train only)": signal_table(records),
    }
    print("\n\n".join(f"## {title}\n\n{body}" for title, body in sections.items()))


def export(args: argparse.Namespace) -> None:
    records = load()
    RECORDS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RECORDS_PATH.open("w") as f:
        for record in records:
            extra = {"signal": signal(record), "features": features(record, args.window)}
            f.write(json.dumps(record.to_json(args.window) | extra) + "\n")
    opinions = len({r.opinion.case_id for r in records})
    print(f"{len(records)} records from {opinions} opinions -> {RECORDS_PATH.relative_to(REPO)}")


def write_features(args: argparse.Namespace) -> None:
    """Write <split>.feature (tab-separated features, label last) and <split>.ids (one
    occurrence ID per line, same order) for each split."""
    records = load()
    statuses = ("gold",) if args.gold_only else ("gold", "single")
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in SPLITS if args.test else SPLITS[:2]:
        chosen = [r for r in records if r.split == split and r.status in statuses]
        lines = ["\t".join([*features(r, args.window), r.label]) for r in chosen]
        (FEATURES_DIR / f"{split}.feature").write_text("".join(line + "\n" for line in lines))
        (FEATURES_DIR / f"{split}.ids").write_text("".join(r.occurrence.id + "\n" for r in chosen))
        distinct = {feature for line in lines for feature in line.split("\t")[:-1]}
        rows.append([split, len(chosen), len(distinct)])
    print(markdown_table(["split", "records", "distinct features"], rows))
    print(f"\n-> {FEATURES_DIR.relative_to(REPO)}/<split>.feature and <split>.ids")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="citefunc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("stats", help="label counts and agreement").set_defaults(func=stats)

    export_parser = commands.add_parser("export", help="write data/records/records.jsonl")
    export_parser.set_defaults(func=export)

    features_parser = commands.add_parser("features", help="write data/features/<split>.feature")
    features_parser.add_argument(
        "--gold-only", action="store_true", help="leave out single-annotator labels"
    )
    features_parser.add_argument(
        "--test", action="store_true", help="also write the test split (final evaluation only)"
    )
    features_parser.set_defaults(func=write_features)

    for subparser in (export_parser, features_parser):
        subparser.add_argument(
            "--window", type=int, default=2, help="context sentences on each side (default: 2)"
        )

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
