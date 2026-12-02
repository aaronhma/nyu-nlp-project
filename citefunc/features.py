"""MaxEnt features for one citation record, as "group=value" strings.

The groups follow the proposal's feature list, so an ablation can drop one group at a time:

  signal  Bluebook signal of the citation, or none (see clause_signal)
  cue     a label's cue phrase in the proposition sentence (see below); ctxcue: anywhere in
          the context window
  w       words of the proposition sentence, citations taken out
  neg     negation in the proposition sentence
  part    main, concurring or dissenting
  string  alone, first, middle or last in a string citation
  quote   the citation is inside quotation marks
  alone   the citation is a sentence by itself

The proposition sentence is the citing sentence, plus the sentence before it when the
citation stands alone ("See Smith v. Jones, 400 U.S. 1." supports the previous sentence).
"""

from __future__ import annotations

import re
from functools import cache
from itertools import pairwise

from .data import Occurrence, Opinion, Record, clean

SIGNAL_PATTERNS = {  # longer signals first, so "see also" wins over "see"
    "see_eg": r"see,?\s+e\.\s?g\.",
    "see_also": r"see\s+also",
    "see_generally": r"see\s+generally",
    "but_see": r"but\s+see",
    "but_cf": r"but\s+cf\.",
    "cf": r"cf\.",
    "see": r"see",
    "eg": r"e\.\s?g\.",
    "compare": r"compare",
    "contra": r"contra",
    "accord": r"accord",
    "quoting": r"quoting",
    "citing": r"citing",
}
SIGNAL_NAMES = "|".join(f"(?P<{name}>{pattern})" for name, pattern in SIGNAL_PATTERNS.items())
SIGNAL = rf"(?:{SIGNAL_NAMES})(?:,?\s+e\.\s?g\.)?(?![a-z])"  # "Compare, e.g.," is compare
SIGNAL_IN_CLAUSE = re.compile(rf"(?:^|[,(]\s*){SIGNAL}", re.I)  # "See Smith", "..., see Smith"

CUE_PATTERNS = {  # label -> cue phrases (word prefixes), from the proposal's label table
    "support": r"as we (?:have )?held|we (?:have )?held|reli(?:ed|es|ance) (?:up)?on"
    r"|rely(?:ing)? (?:up)?on|reaffirm|consistent with|in accordance with|controls\b"
    r"|controlling|governs|dispositive",
    "distinguish_contrast": r"distinguish|unlike|inapposite|in contrast|by contrast|differ"
    r"|does not control|not controlling|inapplicable|not applicable|whereas",
    "criticize_reject": r"overrul|decline to follow|wrongly decided|erroneous|erred|mistake"
    r"|misplaced|disapprov|repudiat|abandon|cannot be reconciled|no longer|reject|disagree|flawed",
    "background_neutral": r"for a discussion|discussion of|histor|for example|noted|described"
    r"|discussed|reviewed|background",
}
CUES = {label: re.compile(rf"\b(?:{p})") for label, p in CUE_PATTERNS.items()}
NEGATION = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|cannot|without)\b|n't")
WORD = re.compile(r"[a-z][a-z'-]*[a-z]")
PARENTHETICAL = re.compile(r"\([^()]*\)")
# Words a citation sentence has besides the citations themselves.
CITATION_WORDS = frozenset(
    """see also generally but cf compare contra accord with and or at id ibid ante supra
    post infra quoting citing dissenting concurring opinion curiam plurality slip op passim
    note""".split()
)
STRING_POSITION = {
    (False, False): "alone",
    (False, True): "first",
    (True, True): "middle",
    (True, False): "last",
}


def masked(opinion: Opinion, start: int, end: int) -> str:
    """Return opinion.text[start:end] with every citation in it taken out, cleaned."""
    pieces, pos = [], start
    for occ in opinion.occurrences:
        if occ.end > start and occ.start < end:
            pieces.append(opinion.text[pos : max(pos, occ.start)])
            pos = max(pos, occ.end)
    pieces.append(opinion.text[pos:end])
    return clean(" ".join(pieces))


def clause_signal(opinion: Opinion, occ: Occurrence) -> str:
    """Return the last signal before occ in its clause ("..., see Smith"), else in the
    nearest earlier clause that has one ("See A; B; C" gives C "see"), else none. Clauses
    split the citing sentence at semicolons. Closed parentheticals don't count; inside an
    open one, only it counts ("(citing Smith")."""
    text = opinion.text[opinion.sentence(occ.start)[0] : occ.start]
    while (shorter := PARENTHETICAL.sub(" ", text)) != text:
        text = shorter
    for clause in reversed(text[text.rfind("(") + 1 :].split(";")):
        if found := list(SIGNAL_IN_CLAUSE.finditer(clean(clause))):
            return found[-1].lastgroup
    return "none"


def chained(opinion: Opinion, a: Occurrence, b: Occurrence) -> bool:
    """Whether b follows a in a string citation: same sentence, a semicolon between them,
    and nothing but a signal after the semicolon."""
    gap = opinion.text[a.end : b.start]
    return (
        opinion.sentence(a.start) == opinion.sentence(b.start)
        and ";" in gap
        and len(gap.rsplit(";", 1)[1].strip()) <= 20
    )


@cache
def layout(opinion: Opinion) -> dict[tuple[int, int], tuple[str, str]]:
    """Map each citation span in the opinion to its (signal, string position)."""
    units: list[Occurrence] = []
    for occ in opinion.occurrences:  # a name and its reporter share one span; keep one
        if not units or (occ.start, occ.end) != (units[-1].start, units[-1].end):
            units.append(occ)
    links = [False, *(chained(opinion, a, b) for a, b in pairwise(units)), False]
    positions = [STRING_POSITION[pair] for pair in pairwise(links)]
    return {
        (unit.start, unit.end): (clause_signal(opinion, unit), position)
        for unit, position in zip(units, positions, strict=True)
    }


def signal(record: Record) -> str:
    """Return the Bluebook signal of a record's citation, or "none"."""
    return layout(record.opinion)[record.occurrence.start, record.occurrence.end][0]


def in_quotation(opinion: Opinion, occ: Occurrence) -> bool:
    """Whether an odd number of quotation marks opens before occ in its paragraph."""
    before = opinion.text[opinion.text.rfind("\n", 0, occ.start) + 1 : occ.start]
    return before.count('"') % 2 == 1 or before.count("“") > before.count("”")


def stands_alone(opinion: Opinion, start: int, end: int) -> bool:
    """Whether a sentence is only citations, signals and parentheticals."""
    text = PARENTHETICAL.sub(" ", PARENTHETICAL.sub(" ", masked(opinion, start, end).lower()))
    return sum(word not in CITATION_WORDS for word in WORD.findall(text)) <= 2


def features(record: Record, window: int = 2) -> list[str]:
    """Return the feature strings of one record (HW5 MaxEnt format: no tabs or spaces)."""
    opinion, occ = record.opinion, record.occurrence
    signal_name, position = layout(opinion)[occ.start, occ.end]
    start, end = opinion.sentence(occ.start)
    alone = stands_alone(opinion, start, end)
    if alone:
        start = opinion.sentence(occ.start, -1)[0]
    proposition = masked(opinion, start, end).lower()
    context = masked(opinion, *opinion.window(occ.start, window)).lower()

    def yes_no(value: object) -> str:
        return "yes" if value else "no"

    return [
        f"signal={signal_name}",
        f"part={occ.part or 'main'}",
        f"string={position}",
        f"quote={yes_no(in_quotation(opinion, occ))}",
        f"alone={yes_no(alone)}",
        f"neg={yes_no(NEGATION.search(proposition))}",
        *(f"cue={label}" for label, cue in CUES.items() if cue.search(proposition)),
        *(f"ctxcue={label}" for label, cue in CUES.items() if cue.search(context)),
        *sorted({f"w={word}" for word in WORD.findall(proposition)}),
    ]
