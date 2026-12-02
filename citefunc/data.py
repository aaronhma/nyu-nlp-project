"""Parse the team's MAE annotation files into citation records.

Each annotator's files live in ``annotations/<name>/``. A labeled copy
(``<id>_annotated_<initials>.xml``) wins over the unlabeled ``<id>_annotate.xml``,
so labels saved in place still count. Tag offsets index the ``<TEXT>`` block:
the sampler writes ``start``/``end`` attributes, MAE writes ``spans="a~b"``.
"""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LABELS = ("support", "distinguish_contrast", "criticize_reject", "background_neutral")

# A period after one of these words does not end a sentence.
ABBREVIATIONS = frozenset(
    """v vs Inc Co Corp Ltd No Nos Mr Mrs Ms Dr J JJ Cf cf Stat Supp App Cir Dist Ct Ed L Rev
    Ann Gen Const Amend Art Arts art cl ch Cong Sess Reg Fed Pub Sec Jr Sr St Ave Bros Wheat Pet
    How Wall Cranch Dall Assn Ass'n Comm'n Dept Gov Govt Atty Op Stats Laws""".split()
)
INITIALISM = re.compile(r"[A-Z]|(?:[A-Za-z]\.)+[A-Za-z]")  # "J", "U.S", "e.g"
SENTENCE_END = re.compile(r"[.?!][\"')\]]*(?:\[\d+\])?(?=\s+[\"(\[*]?[A-Z0-9§])")


def sentence_starts(text: str) -> list[int]:
    """Return sorted sentence start offsets; every newline also starts a sentence."""
    starts = {0} | {m.end() for m in re.finditer(r"\n+", text)}
    for m in SENTENCE_END.finditer(text):
        word = re.search(r"[\w.']*$", text[max(0, m.start() - 20) : m.start()]).group()
        if word not in ABBREVIATIONS and not INITIALISM.fullmatch(word):
            starts.add(m.end())
    return sorted(starts)


def tag_span(tag: ET.Element) -> tuple[int, int]:
    """Return a tag's (start, end) from start/end attributes or MAE's spans="a~b[,c~d]"."""
    if "start" in tag.attrib:
        return int(tag.get("start")), int(tag.get("end"))
    spans = [span.split("~") for span in tag.get("spans").split(",")]
    return int(spans[0][0]), int(spans[-1][1])


@dataclass(slots=True)
class Occurrence:
    """One citation. A case name and its reporter are two tags but one occurrence."""

    id: str
    start: int
    end: int
    part: str
    local_id: str | None
    sampled: bool = False


@dataclass(slots=True)
class Annotation:
    label: str
    unclear: bool
    comment: str


class Opinion:
    """An opinion's text, sentence boundaries, and citation occurrences."""

    def __init__(self, case_id: str, text: str, tags: list[ET.Element]) -> None:
        self.case_id = case_id
        self.text = text
        self._starts = sentence_starts(text)

        occurrences: dict[str, Occurrence] = {}
        for tag in tags:
            start, end = tag_span(tag)
            key = tag.get("occurrence") or f"{case_id}-tag{tag.get('id')}"
            occ = occurrences.setdefault(
                key, Occurrence(key, start, end, tag.get("opinion_part", ""), tag.get("local_id"))
            )
            occ.start, occ.end = min(occ.start, start), max(occ.end, end)
            occ.sampled |= tag.get("sampled") == "yes"
        self.occurrences = sorted(occurrences.values(), key=lambda occ: occ.start)

    def sentence(self, pos: int, shift: int = 0) -> tuple[int, int]:
        """Return the (start, end) of the sentence containing pos, moved by shift sentences."""
        i = min(max(bisect_right(self._starts, pos) - 1 + shift, 0), len(self._starts) - 1)
        end = self._starts[i + 1] if i + 1 < len(self._starts) else len(self.text)
        return self._starts[i], end

    def window(self, pos: int, k: int) -> tuple[int, int]:
        """Return the span of the sentence containing pos plus k sentences on each side."""
        return self.sentence(pos, -k)[0], self.sentence(pos, k)[1]

    def snippet(self, start: int, end: int) -> str:
        """Return text[start:end] with whitespace collapsed."""
        return " ".join(self.text[start:end].split())


@dataclass(slots=True)
class Record:
    """A sampled citation occurrence with every annotator's label."""

    opinion: Opinion
    occurrence: Occurrence
    subset: str  # "pilot" or "main"
    split: str  # "train", "dev" or "test"
    annotations: dict[str, Annotation]

    @property
    def gold(self) -> str | None:
        """The label if two or more annotators agree and none flagged it unclear, else None."""
        labels = {a.label for a in self.annotations.values()}
        unclear = any(a.unclear for a in self.annotations.values())
        if len(self.annotations) >= 2 and len(labels) == 1 and not unclear:
            return labels.pop()
        return None

    def to_json(self, window: int = 2) -> dict:
        """Return the shared record format from the proposal's collaboration plan."""
        occ, opinion = self.occurrence, self.opinion
        return {
            "occurrence_id": occ.id,
            "citing_case_id": opinion.case_id,
            "opinion_part": occ.part,
            "span": [occ.start, occ.end],
            "cited_text": opinion.snippet(occ.start, occ.end),
            "cited_local_id": occ.local_id,
            "sentence": opinion.snippet(*opinion.sentence(occ.start)),
            "context": opinion.snippet(*opinion.window(occ.start, window)),
            "annotations": {name: asdict(a) for name, a in self.annotations.items()},
            "gold": self.gold,
            "set": self.subset,
            "partition": self.split,
        }


def annotator_files(directory: Path) -> dict[str, Path]:
    """Map each opinion ID to the one file to read for this annotator."""
    files: dict[str, Path] = {}
    for path in sorted(directory.glob("*.xml")):
        case_id = path.name.split("_")[0]
        if case_id not in files or "_annotated_" in path.name:
            files[case_id] = path
    return files


def load(root: Path = REPO) -> list[Record]:
    """Return one record per sampled occurrence, with labels from every annotator."""
    with open(root / "data" / "assignments.csv", newline="") as f:
        assignments = {row["opinion_id"]: row for row in csv.DictReader(f)}

    opinions: dict[str, Opinion] = {}
    annotations: dict[str, dict[str, Annotation]] = defaultdict(dict)
    for directory in sorted(p for p in (root / "annotations").iterdir() if p.is_dir()):
        for case_id, path in annotator_files(directory).items():
            xml = ET.parse(path).getroot()
            tags = list(xml.find("TAGS"))
            if case_id not in opinions:
                opinions[case_id] = Opinion(case_id, xml.find("TEXT").text, tags)
            for tag in tags:
                if tag.get("sampled") == "yes" and tag.get("function") in LABELS:
                    annotations[tag.get("occurrence")][directory.name] = Annotation(
                        tag.get("function"), tag.get("unclear") == "yes", tag.get("comment", "")
                    )

    return [
        Record(
            opinion,
            occ,
            subset=assignments.get(case_id, {}).get("set", "?"),
            split=assignments.get(case_id, {}).get("split", "?"),
            annotations=annotations.get(occ.id, {}),
        )
        for case_id, opinion in sorted(opinions.items())
        for occ in opinion.occurrences
        if occ.sampled
    ]
