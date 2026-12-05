"""Baselines, MaxEnt runs, grouped cross-validation and scores.

Only records with a label (gold or single, see Record.label) take part. Only `citefunc test`
passes the test split to these functions, once, after every setting is frozen.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from itertools import product

from .data import LABELS, Record
from .features import features, signal
from .maxent import MaxEnt

SYSTEMS = ("majority", "signal_only", "maxent")
FEATURE_GROUPS = ("signal", "cue", "ctxcue", "w", "neg", "part", "string", "quote", "alone")
ABLATIONS = (  # one row each in the ablation table, as in the paper
    ("signal",),
    ("cue", "ctxcue"),
    ("w",),
    ("neg",),
    ("part",),
    ("string",),
    ("quote", "alone"),
)
# Signal-only baseline: the "typical signals" column of the proposal's label table, which
# follows Bluebook rule 1.2. Signals the table leaves out go with their rule 1.2 group: E.g.
# and See, e.g., are supportive; quoting and citing are not signals, so they count as none.
# Provisional until Paul fixes the mapping (it must not be changed after looking at dev).
SIGNAL_RULE = {
    "none": "support",
    "see": "support",
    "see_eg": "support",
    "eg": "support",
    "see_also": "support",
    "accord": "support",
    "cf": "support",
    "quoting": "support",
    "citing": "support",
    "compare": "distinguish_contrast",
    "but_see": "criticize_reject",
    "but_cf": "criticize_reject",
    "contra": "criticize_reject",
    "see_generally": "background_neutral",
}
TUNING_GRID = {
    "sigma": (0.3, 1.0, 3.0, 10.0),
    "cutoff": (1, 2, 3),
    "class_weight": ("none", "balanced"),
    "window": (1, 2, 3),
}


@dataclass(frozen=True)
class Config:
    sigma: float = 1.0
    cutoff: int = 1
    class_weight: str = "none"
    window: int = 2
    drop: tuple[str, ...] = ()

    def describe(self) -> str:
        dropped = f", drop={'+'.join(self.drop)}" if self.drop else ""
        return (
            f"sigma={self.sigma:g}, cutoff={self.cutoff}, class_weight={self.class_weight}, "
            f"window={self.window}{dropped}"
        )


_FEATURES: dict[tuple[str, int], list[str]] = {}


def feature_rows(records: list[Record], config: Config) -> list[list[str]]:
    """Each record's features, without the groups config drops (cached per window)."""
    rows = []
    for record in records:
        key = (record.occurrence.id, config.window)
        if key not in _FEATURES:
            _FEATURES[key] = features(record, config.window)
        rows.append([f for f in _FEATURES[key] if f.split("=", 1)[0] not in config.drop])
    return rows


def train_and_predict(
    train: list[Record], test: list[Record], config: Config
) -> tuple[dict[str, list[str]], MaxEnt]:
    """Fit every system on train and return its predictions for test, plus the MaxEnt model."""
    labels = [r.label for r in train]
    majority = Counter(labels).most_common(1)[0][0]
    model = MaxEnt(config.sigma, config.cutoff, config.class_weight)
    model.fit(feature_rows(train, config), labels)
    predictions = {
        "majority": [majority] * len(test),
        "signal_only": [SIGNAL_RULE[signal(r)] for r in test],
        "maxent": model.predict(feature_rows(test, config)),
    }
    return predictions, model


def folds(records: list[Record], k: int = 5) -> dict[str, int]:
    """Assign each opinion to one of k folds: largest opinions first, each to the fold with
    the fewest records so far, so the folds are about the same size."""
    sizes = Counter(r.opinion.case_id for r in records)
    totals, fold_of = [0] * k, {}
    for case_id, size in sorted(sizes.items(), key=lambda item: (-item[1], item[0])):
        fold_of[case_id] = totals.index(min(totals))
        totals[fold_of[case_id]] += size
    return fold_of


EXTRA = "additional"  # the assignments.csv set of extra opinions that only ever train


def split_extra(records: list[Record]) -> tuple[list[Record], list[Record]]:
    """Return (records cross-validation scores, extra records that only train)."""
    return [r for r in records if r.subset != EXTRA], [r for r in records if r.subset == EXTRA]


def cross_validate(
    records: list[Record], config: Config, k: int = 5, extra: list[Record] = ()
) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Out-of-fold predictions of every system for every record, grouped by opinion. The extra
    records join the training side of every fold and are never scored (proposal: added
    examples go to training only)."""
    fold_of = folds(records, k)
    predictions: dict[str, list[str]] = {name: [""] * len(records) for name in SYSTEMS}
    for fold in range(k):
        held_out = [i for i, r in enumerate(records) if fold_of[r.opinion.case_id] == fold]
        train = [r for r in records if fold_of[r.opinion.case_id] != fold] + list(extra)
        fold_predictions, _ = train_and_predict(train, [records[i] for i in held_out], config)
        for name, labels in fold_predictions.items():
            for i, label in zip(held_out, labels, strict=True):
                predictions[name][i] = label
    return predictions, fold_of


@dataclass(frozen=True)
class Scores:
    accuracy: float
    macro_f1: float
    per_label: dict[str, tuple[float, float, float, int, int]]  # P, R, F1, gold n, predicted n


def score(gold: list[str], predicted: list[str]) -> Scores:
    """Per-label precision, recall and F1, and their macro average over the labels that occur
    in gold or predicted (as scikit-learn does). CV scores pool every fold's predictions."""
    per_label = {}
    for label in LABELS:
        hits = sum(g == p == label for g, p in zip(gold, predicted, strict=True))
        n_gold, n_predicted = gold.count(label), predicted.count(label)
        precision = hits / n_predicted if n_predicted else 0.0
        recall = hits / n_gold if n_gold else 0.0
        f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
        per_label[label] = (precision, recall, f1, n_gold, n_predicted)
    present = [v[2] for v in per_label.values() if v[3] or v[4]]
    accuracy = sum(g == p for g, p in zip(gold, predicted, strict=True)) / len(gold)
    return Scores(accuracy, sum(present) / len(present), per_label)


def confusion(gold: list[str], predicted: list[str]) -> list[list[int]]:
    """Rows are gold labels, columns predicted labels, both in LABELS order."""
    counts = Counter(zip(gold, predicted, strict=True))
    return [[counts[g, p] for p in LABELS] for g in LABELS]


def macro_f1_cv(records: list[Record], config: Config) -> Scores:
    scored, extra = split_extra(records)
    predictions, _ = cross_validate(scored, config, extra=extra)
    return score([r.label for r in scored], predictions["maxent"])


def ablation(records: list[Record], config: Config) -> list[tuple[str, Scores]]:
    """CV scores with all groups, then with each ABLATIONS entry dropped in turn."""
    rows = [("all", macro_f1_cv(records, config))]
    for groups in ABLATIONS:
        dropped = replace(config, drop=tuple(sorted({*config.drop, *groups})))
        rows.append(("- " + ", ".join(groups), macro_f1_cv(records, dropped)))
    return rows


def tune(records: list[Record], config: Config) -> list[tuple[Config, Scores]]:
    """CV scores for every TUNING_GRID setting (keeping config.drop), best macro F1 first."""
    results = [
        (candidate, macro_f1_cv(records, candidate))
        for values in product(*TUNING_GRID.values())
        for candidate in [replace(config, **dict(zip(TUNING_GRID, values, strict=True)))]
    ]
    return sorted(results, key=lambda item: (-item[1].macro_f1, -item[1].accuracy))
