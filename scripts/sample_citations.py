#!/usr/bin/env python3
"""delineate the citation sample for the citation-function annotation.

reads web of law's preprocessed SCOs and writes:
  data/pool_report.csv                      every opinion: kept or excluded, and why
  data/pilot.txt                            opinion IDs that all annotators label
  data/assignments.txt                      opinion -> set, split, annotators, counts
  data/records/citations.jsonl              one record per citation occurrence
  annotations/<name>/<id>_annotate.xml      MAE files, only with --write-mae

every opinion and every citation gets a fixed pseudo-random rank from --seed,
and the sample takes the lowest ranks. raising --per-opinion later keeps every
citation already sampled and adds the next ones in rank order.
"""
import argparse
import csv
import hashlib
import html
import json
import re
from itertools import combinations
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WOL_DIR = REPO / "external/Web-of-Law/Web_of_Law_manual_rule_IE_and_citation_graph_scripts/test/fixed_files"
ANNOTATORS = ["alexander", "aaron", "eric", "paul"]

MIN_VOL = 339
MIN_TERM = 1950
MIN_CHARS = 2000
MIN_ALIGNED = 0.9
MERGE_GAP = 4

BODY_MARKER = re.compile(r"delivered the opinion|announced the judgment|PER CURIAM|Per Curiam"
                         r"|(?:Memorandum|Statement) of (?:Mr\. )?Justice|(?i:respecting the denial)")
PART_HEADER = re.compile(
    r"^\s*(?:MR\. |Mr\. )?(?:Chief )?(?:JUSTICE|Justice) [A-Z][A-Za-z'\-]+[^\n]{0,200}?,\s*(dissenting|concurring)",
    re.M)
ATTR = re.compile(r'([A-Za-z_0-9]+)="([^"]*)"')

def stable_rank(seed, key):
    """psuedo-random number for `key`; it depends only on seed and key, so adding
    opinions to the pool never reshuffles the ones already there"""
    return int(hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()[:12], 16)

def era_check(text):
    """is 1950 or later, evidence; many files lack '(YYYY)' but all carry a volume"""
    head = text[:600]
    term = re.search(r"OCTOBER TERM, (\d{4})", head)
    if term:
        return int(term.group(1)) >= MIN_TERM, f"term {term.group(1)}"
    vol = re.search(r"\b(\d{1,3}) U\.\s?\S\.", head)
    if vol:
        return int(vol.group(1)) >= MIN_VOL, f"vol {vol.group(1)}"
    return False, "no volume found"

def body_start(text):
    """offset of the first signed writing, or None (order lists have none)"""
    hits = [m.start() for m in (BODY_MARKER.search(text), PART_HEADER.search(text)) if m]
    return min(hits) if hits else None

def screen(text):
    """return why a file is excluded, or None to keep it"""
    modern, evidence = era_check(text)
    if not modern:
        return f"before 1950 ({evidence})"
    if len(text) < MIN_CHARS:
        return f"stub ({len(text)} chars)"
    if body_start(text) is None:
        return "no signed writing (order list)"
    return None

def load_tags(oid, wol_dir):
    """citation tags from .NYU_IE1, which carries the global case IDs"""
    ie = (wol_dir / f"{oid}.NYU_IE1").read_text(errors="replace")
    tags = []
    for m in re.finditer(r"<CITATION ([^>]*)>(.*?)</CITATION>", ie, re.S):
        a = dict(ATTR.findall(m.group(1)))
        if a.get("entry_type") == "docket":
            continue
        tags.append({"start": int(a["start"]), "end": int(a["end"]), "text": m.group(2),
                     "global_id": a.get("citation_global_level_id"), "id1": a.get("id1", "")})
    return sorted(tags, key=lambda t: t["start"])

def merge_occurrences(tags):
    """join the name tag and reporter tag of one citation into a single occurrence"""
    occs = []
    for t in tags:
        prev = occs[-1] if occs else None
        if prev and t["global_id"] and t["global_id"] == prev["global_id"] and t["start"] - prev["end"] <= MERGE_GAP:
            prev["end"] = t["end"]
            prev["spans"].append((t["start"], t["end"]))
        else:
            occs.append({"start": t["start"], "end": t["end"], "global_id": t["global_id"],
                         "id1": t["id1"], "spans": [(t["start"], t["end"])]})
    return occs

def opinion_parts(text, body_start):
    """[(offset, label)]: the main opinion, then each concurrence or dissent"""
    parts = [(body_start, "main")]
    parts += [(m.start(), m.group(1)) for m in PART_HEADER.finditer(text, body_start)]
    return parts

def aligned_share(text, tags):
    """share of tags whose start/end offsets actually cover the tag's text"""
    if not tags:
        return 1.0
    hits = sum(text[t["start"]:t["end"]].split() == html.unescape(t["text"]).split() for t in tags)
    return hits / len(tags)

def process(oid, wol_dir, seed):
    text = (wol_dir / f"{oid}.txt").read_text(errors="replace")
    tags = load_tags(oid, wol_dir)
    start = body_start(text)
    start = len(text) if start is None else start
    parts = opinion_parts(text, start)
    occs = []
    for o in merge_occurrences(tags):
        if o["start"] < start or o["id1"] == oid:
            continue
        idx = max(i for i, (s, _) in enumerate(parts) if s <= o["start"])
        line_start = text.rfind("\n", 0, o["start"]) + 1
        line_end = text.find("\n", o["end"])
        occs.append({**o, "part": parts[idx][1], "opinion_id": f"{oid}-{idx}",
                     "rank": stable_rank(seed, f"{oid}:{o['start']}"),
                     "paragraph": text[line_start:line_end if line_end != -1 else None]})
    for n, o in enumerate(occs):
        o["occurrence_id"] = f"{oid}-{n:03d}"
    after = text[start:]
    excluded = screen(text)
    if not excluded and aligned_share(text, tags) < MIN_ALIGNED:
        excluded = f"source offsets misaligned ({aligned_share(text, tags):.0%} of tags line up)"
    return {"id": oid, "excluded": excluded, "era": era_check(text)[1], "chars": len(text),
            "occs": occs, "n_parts": len(parts),
            "id_refs": len(re.findall(r"\bId\.", after)), "supra_refs": len(re.findall(r"\bsupra\b", after))}

def write_mae(op, annotator, wol_dir, out_root):
    """copy of the MAE file holding only citation tags, with our atts added"""
    dest = out_root / "annotations" / annotator / f"{op['id']}_annotate.xml"
    if dest.exists():
        return False
    src = (wol_dir / f"{op['id']}_annotate.xml").read_text(errors="replace")
    text_block = re.search(r"<TEXT><!\[CDATA\[.*?\]\]></TEXT>", src, re.S).group(0)
    by_span = {}
    for o in op["occs"]:
        for i, span in enumerate(o["spans"]):
            by_span[span] = (o["occurrence_id"], "yes" if o["sampled"] and i == 0 else "no", o["part"])
    lines = []
    for raw in re.findall(r"<citation [^>]*/>", src):
        a = dict(ATTR.findall(raw))
        occ_id, sampled, part = by_span.get((int(a["start"]), int(a["end"])), ("", "no", ""))
        extra = f' occurrence="{occ_id}" sampled="{sampled}" opinion_part="{part}" function="unlabeled" unclear="no"'
        lines.append(raw[:-2].rstrip() + extra + "/>")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text('<?xml version="1.0" encoding="UTF-8" ?>\n<CitationFunctionTask>\n'
                    + text_block + "\n<TAGS>\n" + "\n".join(lines) + "\n</TAGS>\n</CitationFunctionTask>\n")
    return True

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", default="2026")
    ap.add_argument("--per-opinion", type=int, default=10, help="citations sampled per opinion")
    ap.add_argument("--min-citations", type=int, default=5, help="skip opinions with fewer")
    ap.add_argument("--pilot-opinions", type=int, default=5)
    ap.add_argument("--max-opinions", type=int, default=None, help="ceiling on main-set opinions")
    ap.add_argument("--dev", type=float, default=0.2)
    ap.add_argument("--test", type=float, default=0.2)
    ap.add_argument("--write-mae", action="store_true", help="also write MAE files per annotator")
    ap.add_argument("--wol-dir", type=Path, default=WOL_DIR)
    ap.add_argument("--out-root", type=Path, default=REPO)
    args = ap.parse_args()

    ids = sorted(p.name[:-len(".NYU_IE1")] for p in args.wol_dir.glob("*.NYU_IE1"))
    ops = [process(i, args.wol_dir, args.seed) for i in ids]
    for op in ops:
        if not op["excluded"] and len(op["occs"]) < args.min_citations:
            op["excluded"] = f"only {len(op['occs'])} citations"
    pool = sorted((op for op in ops if not op["excluded"]), key=lambda op: stable_rank(args.seed, op["id"]))
    pilot, main_set = pool[:args.pilot_opinions], pool[args.pilot_opinions:]
    main_set = main_set[:args.max_opinions] if args.max_opinions else main_set

    n_test, n_dev = round(len(main_set) * args.test), round(len(main_set) * args.dev)
    pairs = list(combinations(ANNOTATORS, 2))
    for op in pilot:
        op.update(set="pilot", split="train", annotators=ANNOTATORS)
    for i, op in enumerate(main_set):
        split = "test" if i < n_test else "dev" if i < n_test + n_dev else "train"
        op.update(set="main", split=split, annotators=list(pairs[i % len(pairs)]))
    for op in pilot + main_set:
        for r, o in enumerate(sorted(op["occs"], key=lambda o: o["rank"])):
            o["sample_rank"], o["sampled"] = r, r < args.per_opinion
    
    data = args.out_root / "data"
    (data / "records").mkdir(parents=True, exist_ok=True)
    with open(data / "pool_report.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["opinion_id", "decision", "reason", "era", "chars", "citations", "id_refs", "supra_refs"])
        for op in ops:
            w.writerow([op["id"], "excluded" if op["excluded"] else "kept", op["excluded"] or "", op["era"],
                        op["chars"], len(op["occs"]), op["id_refs"], op["supra_refs"]])
    (data / "pilot.txt").write_text("".join(op["id"] + "\n" for op in pilot))
    with open(data / "assignments.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["opinion_id", "set", "split", "annotators", "citations_total", "citations_sampled", "separate_opinions"])
        for op in pilot + main_set:
            w.writerow([op["id"], op["set"], op["split"], ";".join(op["annotators"]), len(op["occs"]),
                        sum(o["sampled"] for o in op["occs"]), op["n_parts"] - 1])
    with open(data / "records" / "citations.jsonl", "w") as f:
        for op in pilot + main_set:
            for o in op["occs"]:
                f.write(json.dumps({
                    "occurrence_id": o["occurrence_id"], "citing_case_id": op["id"], "opinion_id": o["opinion_id"],
                    "opinion_part": o["part"], "span": [o["start"], o["end"]],
                    "target_case_id": (o["global_id"] or "").split(".")[0] or None,
                    "target_in_corpus": not o["id1"].startswith("Dummy_File"), "context": o["paragraph"],
                    "set": op["set"], "partition": op["split"], "sampled": o["sampled"], "sample_rank": o["sample_rank"],
                    "annotations": {}, "unclear": {}, "adjudicated_label": None}) + "\n")
    
    written = 0
    if args.write_mae:
        for op in pilot + main_set:
            written += sum(write_mae(op, a, args.wol_dir, args.out_root) for a in op["annotators"])
    
    kept = pilot + main_set
    print(f"files read {len(ops)}, kept {len(pool)}, pilot {len(pilot)}, main {len(main_set)}")
    print(f"sampled citations: pilot {sum(o['sampled'] for op in pilot for o in op['occs'])}, "
          f"main {sum(o['sampled'] for op in main_set for o in op['occs'])}")
    print(f"excluded Id. refs {sum(op['id_refs'] for op in kept)}, supra refs {sum(op['supra_refs'] for op in kept)} (in kept opinions)")
    if args.write_mae:
        print(f"MAE files written {written} (existing files left untouched)")
    

if __name__ == "__main__":
    main()