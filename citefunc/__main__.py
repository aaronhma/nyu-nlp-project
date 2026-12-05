"""
uv run citefunc stats      labels per annotator, pairwise kappa, record status and labels per split
uv run citefunc export     data/records/records.jsonl, one line per sampled citation
uv run citefunc features   data/features/<split>.feature for the MaxEnt trainer (HW5 format)
uv run citefunc dev        train on train, score majority / signal / MaxEnt on dev
uv run citefunc cv         5-fold CV over train+dev opinions (--ablate, --tune)
uv run citefunc parts      sampled citations whose opinion part differs from the MAE file
uv run citefunc test       the one final run: train on train+dev, score on test (runs once)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

from .data import LABELS, REPO, STATUSES, Record, load
from .experiment import (
    FEATURE_GROUPS,
    SYSTEMS,
    Config,
    Scores,
    ablation,
    confusion,
    cross_validate,
    score,
    split_extra,
    train_and_predict,
    tune,
)
from .features import features, signal
from .maxent import MaxEnt

RECORDS_PATH = REPO / "data" / "records" / "records.jsonl"
FEATURES_DIR = REPO / "data" / "features"
PREDICTIONS_DIR = REPO / "data" / "predictions"
TEST_DIR = REPO / "data" / "test"  # results of the one test run (committed, unlike predictions)
TEST_LOCK = TEST_DIR / "lock.json"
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
        "Labels for modeling (gold + adjudicated + single) per split": label_table(records),
        "Signal by label, gold + adjudicated + single (train only)": signal_table(records),
    }
    print("\n\n".join(f"## {title}\n\n{body}" for title, body in sections.items()))


def parts(args: argparse.Namespace) -> None:
    """List sampled citations whose recomputed part differs from the MAE file's opinion_part,
    which annotators saw. Labeled ones need a second look under the perspective rule."""
    changed = [
        r
        for r in load()
        if r.status != "duplicate" and r.occurrence.part != (r.occurrence.sampler_part or "main")
    ]
    rows = [
        [
            r.occurrence.id,
            r.split,
            r.status,
            ", ".join(f"{name} {SHORT_LABELS[a.label]}" for name, a in r.annotations.items()),
            r.occurrence.sampler_part,
            r.occurrence.part,
        ]
        for r in changed
    ]
    labeled = sum(r.status != "unlabeled" for r in changed)
    title = f"{len(changed)} sampled citations changed part ({labeled} labeled, to recheck)"
    header = ["occurrence", "split", "status", "labels", "MAE part", "part"]
    print_sections({title: markdown_table(header, rows)})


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
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in SPLITS if args.test else SPLITS[:2]:
        chosen = usable(records, args.gold_only, (split,))
        lines = ["\t".join([*features(r, args.window), r.label]) for r in chosen]
        (FEATURES_DIR / f"{split}.feature").write_text("".join(line + "\n" for line in lines))
        (FEATURES_DIR / f"{split}.ids").write_text("".join(r.occurrence.id + "\n" for r in chosen))
        distinct = {feature for line in lines for feature in line.split("\t")[:-1]}
        rows.append([split, len(chosen), len(distinct)])
    print(markdown_table(["split", "records", "distinct features"], rows))
    print(f"\n-> {FEATURES_DIR.relative_to(REPO)}/<split>.feature and <split>.ids")


def usable(records: list[Record], gold_only: bool, splits: tuple[str, ...]) -> list[Record]:
    """Records in splits with a label (only agreed labels with gold_only)."""
    statuses = ("gold", "adjudicated") if gold_only else ("gold", "adjudicated", "single")
    return [r for r in records if r.split in splits and r.status in statuses]


def config_from(args: argparse.Namespace) -> Config:
    return Config(args.sigma, args.cutoff, args.class_weight, args.window, tuple(sorted(args.drop)))


def f1_columns(scores: Scores) -> list[float]:
    return [scores.accuracy, scores.macro_f1, *(scores.per_label[label][2] for label in LABELS)]


F1_HEADER = ["accuracy", "macro F1", *(f"F1 {short}" for short in SHORT_LABELS.values())]


def systems_table(gold: list[str], predictions: dict[str, list[str]]) -> str:
    rows = [[name, *f1_columns(score(gold, predictions[name]))] for name in SYSTEMS]
    return markdown_table(["system", *F1_HEADER], rows)


def per_label_table(gold: list[str], predicted: list[str]) -> str:
    rows = [
        [SHORT_LABELS[label], n_gold, n_predicted, precision, recall, f1]
        for label, (precision, recall, f1, n_gold, n_predicted) in score(
            gold, predicted
        ).per_label.items()
    ]
    return markdown_table(["label", "gold", "predicted", "precision", "recall", "F1"], rows)


def confusion_table(gold: list[str], predicted: list[str]) -> str:
    rows = [
        [f"gold {SHORT_LABELS[label]}", *row]
        for label, row in zip(LABELS, confusion(gold, predicted), strict=True)
    ]
    return markdown_table(["", *(f"pred {short}" for short in SHORT_LABELS.values())], rows)


def top_features_table(model: MaxEnt) -> str:
    rows = [
        [SHORT_LABELS[label], ", ".join(f"{f} {w:+.2f}" for f, w in model.top_features(label))]
        for label in model.labels
    ]
    return markdown_table(["label", "largest weights"], rows)


def write_predictions(
    name: str,
    records: list[Record],
    predictions: dict[str, list[str]],
    fold_of: dict[str, int] | None = None,
    directory: Path = PREDICTIONS_DIR,
) -> None:
    """Write <directory>/<name>.tsv: one row per record with every system's label."""
    header = ["occurrence_id", "opinion", "split", "fold", "status", "signal", "label", *SYSTEMS]
    lines = ["\t".join(header)]
    for i, r in enumerate(records):
        fold = str(fold_of[r.opinion.case_id]) if fold_of else "-"
        row = [r.occurrence.id, r.opinion.case_id, r.split, fold, r.status, signal(r), r.label]
        lines.append("\t".join(row + [predictions[system][i] for system in SYSTEMS]))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.tsv").write_text("\n".join(lines) + "\n")
    print(f"\n-> {directory.relative_to(REPO)}/{name}.tsv")


def print_sections(sections: dict[str, str]) -> None:
    print("\n\n".join(f"## {title}\n\n{body}" for title, body in sections.items()))


def dev(args: argparse.Namespace) -> None:
    config = config_from(args)
    records = usable(load(), args.gold_only, ("train", "dev"))
    train = [r for r in records if r.split == "train"]
    held_out = [r for r in records if r.split == "dev"]
    predictions, model = train_and_predict(train, held_out, config)
    gold = [r.label for r in held_out]
    print_sections(
        {
            f"Train ({len(train)}) -> dev ({len(held_out)}), {config.describe()}": systems_table(
                gold, predictions
            ),
            "MaxEnt per label (dev)": per_label_table(gold, predictions["maxent"]),
            "MaxEnt confusion (dev)": confusion_table(gold, predictions["maxent"]),
            "MaxEnt largest weights (trained on train)": top_features_table(model),
        }
    )
    write_predictions("dev", held_out, predictions)


def cv(args: argparse.Namespace) -> None:
    config = config_from(args)
    everything = usable(load(), args.gold_only, ("train", "dev"))
    records, extra = split_extra(everything)
    opinions = len({r.opinion.case_id for r in records})
    head = f"5-fold CV over {opinions} train+dev opinions ({len(records)} records)"
    if extra:
        head += f", plus {len(extra)} training-only records"
    if args.tune:
        results = tune(everything, config)
        rows = [
            [f"{c.sigma:g}", c.cutoff, c.class_weight, c.window, *f1_columns(s)]
            for c, s in results[: args.top]
        ]
        header = ["sigma", "cutoff", "class weight", "window", *F1_HEADER]
        print_sections(
            {f"{head}: best {len(rows)} of {len(results)}": markdown_table(header, rows)}
        )
        return
    if args.ablate:
        rows = [[name, *f1_columns(s)] for name, s in ablation(everything, config)]
        print_sections(
            {f"{head}: ablation, {config.describe()}": markdown_table(["groups", *F1_HEADER], rows)}
        )
        return
    predictions, fold_of = cross_validate(records, config, extra=extra)
    gold = [r.label for r in records]
    sizes = Counter(fold_of[r.opinion.case_id] for r in records)
    print_sections(
        {
            f"{head}, {config.describe()}": systems_table(gold, predictions),
            "MaxEnt per label (CV)": per_label_table(gold, predictions["maxent"]),
            "MaxEnt confusion (CV)": confusion_table(gold, predictions["maxent"]),
            "Records per fold": markdown_table(
                [f"fold {i}" for i in sorted(sizes)], [[sizes[i] for i in sorted(sizes)]]
            ),
        }
    )
    write_predictions("cv", records, predictions, fold_of)


def labels_digest(records: list[Record]) -> str:
    """SHA-256 of the records' occurrence IDs and labels, to tell later whether they changed."""
    lines = sorted(f"{r.occurrence.id}\t{r.label}\n" for r in records)
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def git_commit() -> str:
    """HEAD's short commit, plus "+changes" if tracked files differ from it."""

    def git(*command: str) -> str:
        return subprocess.run(
            ["git", *command], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        head, changes = git("rev-parse", "--short", "HEAD"), git("status", "--porcelain", "-uno")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head + ("+changes" if changes else "")


def test(args: argparse.Namespace) -> None:
    """The one final evaluation: train every system on train+dev with the frozen settings and
    score it on the test split. It writes data/test/lock.json, and a second run stops there."""
    records = load()
    held_out = usable(records, False, ("test",))
    results_path = (TEST_DIR / "results.md").relative_to(REPO)
    if TEST_LOCK.exists():
        lock = json.loads(TEST_LOCK.read_text())
        changed = lock["test_labels_sha256"] != labels_digest(held_out)
        raise SystemExit(
            f"The test split was already scored on {lock['date']} (commit {lock['commit']}), "
            f"and it is scored only once. The results are in {results_path}."
            + ("\nThe test labels have changed since then." if changed else "")
        )
    config = Config()  # frozen: the defaults, fixed before anyone scored the test split
    fit_on = usable(records, False, ("train", "dev"))
    predictions, model = train_and_predict(fit_on, held_out, config)
    gold = [r.label for r in held_out]
    statuses = Counter(r.status for r in records if r.split == "test")
    sampled = ", ".join(f"{statuses[s]} {s}" for s in STATUSES if statuses[s])
    lock = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": git_commit(),
        "config": asdict(config),
        "train_records": len(fit_on),
        "test_records": len(held_out),
        "test_sampled": dict(statuses),
        "test_labels_sha256": labels_digest(held_out),
        "scores": {
            name: {"accuracy": s.accuracy, "macro_f1": s.macro_f1}
            for name in SYSTEMS
            for s in [score(gold, predictions[name])]
        },
    }
    head = f"Train+dev ({len(fit_on)}) -> test ({len(held_out)}), {config.describe()}"
    sections = {
        head: systems_table(gold, predictions),
        f"Test citations sampled ({sum(statuses.values())})": sampled,
        "MaxEnt per label (test)": per_label_table(gold, predictions["maxent"]),
        "MaxEnt confusion (test)": confusion_table(gold, predictions["maxent"]),
        "MaxEnt largest weights (trained on train+dev)": top_features_table(model),
    }
    body = "\n\n".join(f"## {title}\n\n{text}" for title, text in sections.items())
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    (TEST_DIR / "results.md").write_text(
        f"# Test run, {lock['date']}, commit {lock['commit']}\n\n{body}\n"
    )
    write_predictions("predictions", held_out, predictions, directory=TEST_DIR)
    TEST_LOCK.write_text(json.dumps(lock, indent=2) + "\n")
    print(f"-> {results_path}, {TEST_LOCK.relative_to(REPO)}\n\n{body}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="citefunc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("stats", help="label counts and agreement").set_defaults(func=stats)

    commands.add_parser("parts", help="citations whose opinion part changed").set_defaults(
        func=parts
    )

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

    dev_parser = commands.add_parser("dev", help="train on train, score on dev")
    dev_parser.set_defaults(func=dev)
    cv_parser = commands.add_parser("cv", help="grouped 5-fold CV over train+dev")
    cv_parser.add_argument("--ablate", action="store_true", help="drop one group at a time")
    cv_parser.add_argument("--tune", action="store_true", help="grid over sigma/cutoff/weights")
    cv_parser.add_argument("--top", type=int, default=10, help="settings to show with --tune")
    cv_parser.set_defaults(func=cv)

    commands.add_parser(
        "test", help="the one final run: train on train+dev, score on test (runs once)"
    ).set_defaults(func=test)

    for subparser in (dev_parser, cv_parser):
        subparser.add_argument("--sigma", type=float, default=1.0, help="Gaussian prior width")
        subparser.add_argument("--cutoff", type=int, default=1, help="min. records per feature")
        subparser.add_argument("--class-weight", choices=("none", "balanced"), default="none")
        subparser.add_argument(
            "--drop",
            nargs="+",
            choices=FEATURE_GROUPS,
            default=[],
            help="feature groups to leave out",
        )
        subparser.add_argument(
            "--gold-only", action="store_true", help="leave out single-annotator labels"
        )
    for subparser in (export_parser, features_parser, dev_parser, cv_parser):
        subparser.add_argument(
            "--window", type=int, default=2, help="context sentences on each side (default: 2)"
        )

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
