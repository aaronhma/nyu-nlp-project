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

Opinion parts are recomputed from the text (``opinion_parts``) instead of taken from the
sampler's ``opinion_part`` attribute, which missed some separate writings and gave footnotes
printed after a separate writing to that writing. ``Occurrence.sampler_part`` keeps the old
value, so ``citefunc parts`` can list the records whose part changed.

Adjudication rulings live in ``annotations/adjudication.csv`` (occurrence_id, ruling, note): a
label settles the record, ``extraction_error`` confirms a flag, ``valid`` overrules one (a real
case citation whose span is off), and ``duplicate`` merges it into another occurrence.

Extra labeled files go in ``annotations/additional_annotations/`` as
``<id>_annotated_<initials>_add.xml``; the initials name the annotator (``read_additional``).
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
# A separate writing's header: "MR. CHIEF JUSTICE WARREN, with whom ... joins, dissenting". It
# starts a line (after star paging, if any), follows "It is so ordered." on the same line, or
# follows the date in the slip-opinion layout ("[June 29, 2015]   JUSTICE SCALIA, ...").
PART_HEADER = re.compile(
    r"(?:^|\[[A-Z][a-z]+ \d{1,2}, \d{4}\]|It is so ordered\.)[^\S\n]*(?:\*\d+[A-Z]?[^\S\n]*)?"
    r"(?:(?:MR\.|Mr\.)\s+)?(?:THE\s+)?(?:CHIEF\s+|Chief\s+)?(?:JUSTICE|Justice)"
    r"(?:\s+[A-Z][A-Za-z'\u2019\-]+)?"
    r"(?:,?\s+(?:with\s+)?whom\s+[^\n]{0,200}?\s+(?:joins?|concurs?)[^,\n]{0,80})?"
    r",\s*(concurring|dissenting)",
    re.M,
)
NOTES = re.compile(r"^NOTES[^\S\n]*$", re.M)  # every writing's footnotes, printed at the end
FOOTNOTE = re.compile(r"^\[(\d+|\*)\]", re.M)  # one footnote in the NOTES block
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
ADDITIONAL = "additional_annotations"
INITIALS = {"am": "aaron", "af": "alexander", "ek": "eric", "pk": "paul"}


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


def opinion_parts(text: str) -> list[tuple[int, str]]:
    """Return [(offset, part)] in text order: "main" from the start, then "concurring" or
    "dissenting" at each separate writing's header.

    Many opinions print every writing's footnotes together after the last writing, under
    "NOTES". Each writing's footnotes restart at [1], and a "[*]" note stands alone, so the
    block splits into runs; each run goes to the next writing whose text has the run's first
    marker ("[1]" or "[*]"). A run with no such writing keeps the part before it.
    """
    notes = NOTES.search(text)
    end = notes.start() if notes else len(text)
    writings = [(0, "main")]
    writings += [(m.start(), m.group(1)) for m in PART_HEADER.finditer(text, 0, end)]
    bounds = [start for start, _ in writings] + [end]

    def marked(i: int, key: str) -> bool:
        """Does writing i's text (not a footnote line) carry the marker [key]?"""
        return bool(re.search(rf"(?<!\n)\[{re.escape(key)}\]", text[bounds[i] : bounds[i + 1]]))

    parts, next_writing, starred, previous = list(writings), 0, set(), None
    for m in FOOTNOTE.finditer(text, end) if notes else ():
        key = m.group(1)
        number = 0 if key == "*" else int(key)
        if key == "*" or previous is None or number <= previous:  # a new run
            candidates = range(next_writing, len(writings))
            if key == "*":
                owner = next((i for i in candidates if i not in starred and marked(i, key)), None)
            else:
                owner = next((i for i in candidates if marked(i, key)), None)
            if owner is not None:
                parts.append((m.start(), writings[owner][1]))
                if key == "*":
                    starred.add(owner)
                    next_writing = owner
                else:
                    next_writing = owner + 1
        previous = None if key == "*" else number
    return parts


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
    part: str  # main, concurring or dissenting (from opinion_parts)
    local_id: str | None
    sampled: bool = False
    duplicate_of: str | None = None  # an earlier sampled occurrence of the same citation
    sampler_part: str = ""  # the MAE file's opinion_part, which annotators saw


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
        self.tag_keys: dict[str, str] = {}  # tag id -> occurrence key
        for tag in tags:
            start, end = tag_span(tag)
            # Web of Law sometimes starts a name tag in the citation before it: "...); Roe v. Wade"
            if 0 < (cut := text.rfind(";", start, end) + 1) < end:
                start = cut + len(text[cut:end]) - len(text[cut:end].lstrip())
            key = tag.get("occurrence") or f"{case_id}-tag{tag.get('id')}"
            self.tag_keys[tag.get("id")] = key
            part = tag.get("opinion_part", "")
            occ = occurrences.setdefault(
                key, Occurrence(key, start, end, "", tag.get("local_id"), sampler_part=part)
            )
            occ.start, occ.end = min(occ.start, start), max(occ.end, end)
            occ.sampled |= tag.get("sampled") == "yes"
        self.by_key = occurrences
        self.occurrences = sorted(occurrences.values(), key=lambda occ: occ.start)
        self._merge_split_citations()
        parts = opinion_parts(text)
        part_starts = [start for start, _ in parts]
        for occ in self.occurrences:
            occ.part = parts[bisect_right(part_starts, occ.start) - 1][1]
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
    ruling: str | None = None  # from annotations/adjudication.csv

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
            "sampler_part": occ.sampler_part,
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


def read_additional(
    path: Path, opinions: dict[str, Opinion], annotations: dict[str, dict[str, Annotation]]
) -> None:
    """Read one extra labeled file. A new opinion is read as it is. For an opinion already in the
    sample, the file's own sampling may differ, so each label goes to the citation with the same
    tag id (adding it to the sample if it was not sampled) and never to a reused occurrence ID."""
    case_id = path.name.split("_")[0]
    initials = path.stem.split("_annotated_")[1].split("_")[0]
    name = INITIALS.get(initials, initials)
    xml = ET.parse(path).getroot()
    tags, text = list(xml.find("TAGS")), xml.find("TEXT").text
    known = case_id in opinions
    if not known:
        opinions[case_id] = Opinion(case_id, text, tags)
    elif opinions[case_id].text != text:
        raise ValueError(f"{path.name}: text differs from the sampled opinion {case_id}")
    opinion = opinions[case_id]
    for tag in tags:
        if tag.get("sampled") != "yes" or tag.get("function") not in LABELS:
            continue
        occ = opinion.by_key[opinion.tag_keys[tag.get("id")] if known else tag.get("occurrence")]
        # the same citation (a name and its reporter) may already be sampled under another key
        span = (occ.start, occ.end)
        occ = next((o for o in opinion.occurrences if o.sampled and (o.start, o.end) == span), occ)
        occ.sampled = True
        annotations[occ.id][name] = Annotation(
            tag.get("function"), tag.get("unclear") == "yes", tag.get("comment", "")
        )


def load(root: Path = REPO) -> list[Record]:
    """Return one record per sampled occurrence, with labels from every annotator."""
    with open(root / "data" / "assignments.csv", newline="") as f:
        assignments = {row["opinion_id"]: row for row in csv.DictReader(f)}
    rulings = read_rulings(root / "annotation" / "adjudication.csv")

    opinions: dict[str, Opinion] = {}
    annotations: dict[str, dict[str, Annotation]] = defaultdict(dict)
    directories = (p for p in (root / "annotations").iterdir() if p.is_dir())
    for directory in sorted(d for d in directories if d.name != ADDITIONAL):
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
    for path in sorted((root / "annotations" / ADDITIONAL).glob("*_annotated_*.xml")):
        read_additional(path, opinions, annotations)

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
