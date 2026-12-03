"""Parse the team's MAE annotation files into citation records.

Each annotator's files live in ``annotations/<name>/``. A labeled copy
(``<id>_annotated_<initials>.xml``) wins over the unlabeled ``<id>_annotate.xml``,
so labels saved in place still count. Tag offsets index the ``<TEXT>`` block:
the sampler writes ``start``/``end`` attributes, MAE writes ``spans="a~b"``.

Cleanup done here: a case name and the reporter right after it ("Roe v. Wade, 410 U.S.
113") count as one citation even when the sampler split them; a period inside a citation
("41 Wash. 2d 22") doesn't end a sentence; snippets drop star paging ("*465"), footnote
marks ("[1]") and soft hyphens; a name tag that starts inside the citation before it
("...); Roe v. Wade") is cut at the semicolon. Each record gets a status (``Record.status``).

Adjudication rulings live in ``annotation/adjudication.csv`` (occurrence_id, ruling, note): a
label settles the record, ``extraction_error`` confirms a flag, ``valid`` overrules one (a real
case citation whose span is off), and ``duplicate`` merges it into another occurrence.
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
# Gap between a case name and its reporter: ", " or the rest of a cut-off name (" on Character, ")
SAME_CITATION = re.compile(r"(?:[^;.()\[\]\n]{0,25},)?[^\S\n]*")
NOISE = re.compile(r"\*\d+|\[\d+\]|\u00ad\s*")  # star paging, footnote marks, soft hyphens
STATUSES = (
    "gold",
    "adjudicated",
    "single",
    "disagree",
    "unclear",
    "extraction_error",
    "duplicate",
    "unlabeled",
)
RULINGS = (*LABELS, "extraction_error", "valid", "duplicate")


def clean(text: str) -> str:
    """Return text without star paging, footnote marks or soft hyphens, whitespace collapsed."""
    return " ".join(NOISE.sub("", text).split())


def sentence_starts(text: str, citations: list[tuple[int, int]] = ()) -> list[int]:
    """Return sorted sentence start offsets. Every newline starts a sentence; a period inside
    one of the citation spans does not end one."""
    inside = {pos for start, end in citations for pos in range(start + 1, end)}
    starts = {0} | {m.end() for m in re.finditer(r"\n+", text)}
    for m in SENTENCE_END.finditer(text):
        word = re.search(r"[\w.']*$", text[max(0, m.start() - 20) : m.start()]).group()
        if word not in ABBREVIATIONS and not INITIALISM.fullmatch(word) and m.end() not in inside:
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
    duplicate_of: str | None = None  # an earlier sampled occurrence of the same citation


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

        occurrences: dict[str, Occurrence] = {}
        for tag in tags:
            start, end = tag_span(tag)
            # Web of Law sometimes starts a name tag in the citation before it: "...); Roe v. Wade"
            if 0 < (cut := text.rfind(";", start, end) + 1) < end:
                start = cut + len(text[cut:end]) - len(text[cut:end].lstrip())
            key = tag.get("occurrence") or f"{case_id}-tag{tag.get('id')}"
            occ = occurrences.setdefault(
                key, Occurrence(key, start, end, tag.get("opinion_part", ""), tag.get("local_id"))
            )
            occ.start, occ.end = min(occ.start, start), max(occ.end, end)
            occ.sampled |= tag.get("sampled") == "yes"
        self.occurrences = sorted(occurrences.values(), key=lambda occ: occ.start)
        self._merge_split_citations()
        self._starts = sentence_starts(text, [(occ.start, occ.end) for occ in self.occurrences])

    def _merge_split_citations(self) -> None:
        """Give a case name and the reporter(s) right after it one span. If the sampler
        sampled both halves, the later one becomes a duplicate of the earlier one."""
        unit: list[Occurrence] = []
        for occ in self.occurrences:
            prev = unit[-1] if unit else None
            if (
                prev
                and prev.end <= occ.start
                and SAME_CITATION.fullmatch(self.text[prev.end : occ.start])
                and self.text[occ.start].isdigit()
            ):
                unit.append(occ)
            else:
                unit = [occ]
            for member in unit:
                member.start, member.end = unit[0].start, occ.end
            first_sampled = next(member for member in unit if member.sampled or member is occ)
            if occ.sampled and first_sampled is not occ:
                occ.duplicate_of = first_sampled.id

    def sentence(self, pos: int, shift: int = 0) -> tuple[int, int]:
        """Return the (start, end) of the sentence containing pos, moved by shift sentences."""
        i = min(max(bisect_right(self._starts, pos) - 1 + shift, 0), len(self._starts) - 1)
        end = self._starts[i + 1] if i + 1 < len(self._starts) else len(self.text)
        return self._starts[i], end

    def window(self, pos: int, k: int) -> tuple[int, int]:
        """Return the span of the sentence containing pos plus k sentences on each side."""
        return self.sentence(pos, -k)[0], self.sentence(pos, k)[1]

    def snippet(self, start: int, end: int) -> str:
        """Return text[start:end], cleaned."""
        return clean(self.text[start:end])


@dataclass(slots=True)
class Record:
    """A sampled citation occurrence with every annotator's label."""

    opinion: Opinion
    occurrence: Occurrence
    subset: str  # "pilot" or "main"
    split: str  # "train", "dev" or "test"
    annotations: dict[str, Annotation]
    ruling: str | None = None  # from annotation/adjudication.csv

    @property
    def status(self) -> str:
        """Where the record stands, checked in this order:

        duplicate         another sampled occurrence is the same citation
        unlabeled         nobody has labeled it yet
        extraction_error  flagged unclear with "extraction error" in the comment (unless
                          adjudicated valid), or ruled not a case citation
        adjudicated       the adjudicator ruled a label
        unclear           flagged unclear for another reason
        disagree          annotators chose different labels
        gold              two or more annotators chose the same label
        single            one annotator labeled it (provisional until a second does)
        """
        notes = list(self.annotations.values())
        if self.occurrence.duplicate_of or self.ruling == "duplicate":
            return "duplicate"
        if not notes:
            return "unlabeled"
        if self.ruling == "extraction_error":
            return "extraction_error"
        if self.ruling in LABELS:
            return "adjudicated"
        if self.ruling != "valid":
            if any(a.unclear and "extraction error" in a.comment.lower() for a in notes):
                return "extraction_error"
            if any(a.unclear for a in notes):
                return "unclear"
        if len({a.label for a in notes}) > 1:
            return "disagree"
        return "gold" if len(notes) >= 2 else "single"

    @property
    def label(self) -> str | None:
        """The label of a gold, adjudicated or single record (what the model trains on)."""
        if self.status == "adjudicated":
            return self.ruling
        if self.status in ("gold", "single"):
            return next(iter(self.annotations.values())).label
        return None

    @property
    def gold(self) -> str | None:
        """The label if two or more annotators agree, or the adjudicator ruled it, else None."""
        return self.label if self.status in ("gold", "adjudicated") else None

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
            "status": self.status,
            "duplicate_of": occ.duplicate_of,
            "ruling": self.ruling,
            "gold": self.gold,
            "label": self.label,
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


def read_rulings(path: Path) -> dict[str, str]:
    """Map occurrence ID to the adjudicator's ruling (empty if there is no rulings file)."""
    if not path.exists():
        return {}
    with open(path, newline="") as f:
        rulings = {row["occurrence_id"]: row["ruling"] for row in csv.DictReader(f)}
    if bad := {r for r in rulings.values() if r not in RULINGS}:
        raise ValueError(f"{path.name}: unknown rulings {sorted(bad)}")
    return rulings


def load(root: Path = REPO) -> list[Record]:
    """Return one record per sampled occurrence, with labels from every annotator."""
    with open(root / "data" / "assignments.csv", newline="") as f:
        assignments = {row["opinion_id"]: row for row in csv.DictReader(f)}
    rulings = read_rulings(root / "annotation" / "adjudication.csv")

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

    records = [
        Record(
            opinion,
            occ,
            subset=assignments.get(case_id, {}).get("set", "?"),
            split=assignments.get(case_id, {}).get("split", "?"),
            annotations=annotations.get(occ.id, {}),
            ruling=rulings.get(occ.id),
        )
        for case_id, opinion in sorted(opinions.items())
        for occ in opinion.occurrences
        if occ.sampled
    ]
    if unknown := set(rulings) - {r.occurrence.id for r in records}:
        raise ValueError(f"adjudication.csv: not sampled occurrences {sorted(unknown)}")
    return records
